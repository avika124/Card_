"""Single sign-on with OpenID Connect.

An organisation connects its identity provider (Okta, Microsoft Entra ID, Google Workspace
or any other OpenID Connect provider) by giving its issuer address and a client id and
secret. Its people then sign in there; this service never sees their password.

The flow is the authorization-code flow with PKCE:

  start()   the browser is sent to the provider with a one-time state, nonce and challenge
  finish()  the provider sends the browser back with a code; the code is exchanged for an
            ID token, whose signature, issuer, audience, expiry and nonce are all verified
  exchange() the web app swaps a one-time code for a normal session

Nothing the browser carries is trusted on its own: the state, nonce and PKCE verifier live
in the database, each sign-in can be completed once, and within ten minutes.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import threading
import time
from datetime import timedelta
from typing import Optional
from urllib.parse import urlencode, urlsplit

import jwt
import requests
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, func, insert, select, update

from backend.app.identity import repo
from backend.app.platform import http, tenancy
from backend.app.platform.config import get_settings
from backend.app.platform.db import now, one_row, tx
from backend.app.platform.schema import sso_connections, sso_logins, users

log = logging.getLogger("complyline.sso")

LOGIN_MINUTES = 10              # how long a person has to finish signing in at the provider
EXCHANGE_SECONDS = 60           # how long the web app has to collect its session
STARTS_PER_FIVE_MINUTES = 300   # per organisation
STARTS_PER_ADDRESS = 20         # per caller address in the same five minutes, so one caller cannot use up the above
# Signatures made with a shared secret ("HS…") or with none are never accepted.
ALGORITHMS = ("RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512")
ROLES_FOR_NEW_PEOPLE = ("submitter", "compliance", "legal")     # never administrator
_DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
# Addresses anyone can register cannot identify an organisation.
_PUBLIC_MAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "icloud.com",
                "aol.com", "proton.me", "protonmail.com", "gmx.com", "mail.com", "msn.com", "me.com"}
_GOOGLE = "https://accounts.google.com"

_cache: dict = {}
_cache_lock = threading.Lock()
_CACHE_SECONDS = 3600


class SSOError(Exception):
    """Sign-in or set-up could not go ahead. The message is fit to show; `reason` goes in the audit log."""

    def __init__(self, message: str, reason: str = "", status: int = 400):
        super().__init__(message)
        self.message, self.reason, self.status = message, reason or message, status
        self.org_id: Optional[str] = None       # set once we know whose sign-in failed, for their audit log


# ── The client secret, encrypted at rest ────────────────────────────────────

def _cipher() -> Fernet:
    key = hashlib.sha256(b"complyline:sso-client-secret:" + get_settings().secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(secret: str) -> str:
    return _cipher().encrypt(secret.encode()).decode()


def decrypt(stored: str) -> Optional[str]:
    """The secret, or None when it cannot be read (SECRET_KEY changed since it was saved)."""
    if not stored:
        return None
    try:
        return _cipher().decrypt(stored.encode()).decode()
    except (InvalidToken, ValueError):
        return None


# ── An organisation's connection ────────────────────────────────────────────

def redirect_uri() -> str:
    """Where the provider sends the browser back. It must be registered at the provider."""
    return f"{get_settings().public_api_url}/api/auth/sso/callback"


def get_connection(org_id: str) -> Optional[dict]:
    with tx() as conn:
        return one_row(conn.execute(select(sso_connections).where(sso_connections.c.org_id == org_id)))


def public_view(connection: Optional[dict]) -> dict:
    """What an administrator may see: everything but the secret."""
    if not connection:
        return {"configured": False, "redirect_uri": redirect_uri(), "roles": list(ROLES_FOR_NEW_PEOPLE)}
    return {
        "configured": True, "issuer": connection["issuer"], "client_id": connection["client_id"],
        "has_secret": bool(connection["client_secret_enc"]),
        "secret_readable": decrypt(connection["client_secret_enc"]) is not None,
        "domains": connection["domains"], "default_role": connection["default_role"],
        "enabled": bool(connection["enabled"]), "required": bool(connection["required"]),
        "updated_at": connection["updated_at"], "redirect_uri": redirect_uri(), "roles": list(ROLES_FOR_NEW_PEOPLE),
    }


def _clean_domains(raw) -> list:
    if isinstance(raw, str):
        raw = re.split(r"[\s,;]+", raw)
    out = []
    for item in raw or []:
        domain = str(item).strip().lower().lstrip("@").rstrip(".")
        if not domain:
            continue
        if not _DOMAIN.match(domain):
            raise SSOError(f"“{domain}” is not an email domain. Enter domains such as yourbank.com.")
        if domain in _PUBLIC_MAIL:
            raise SSOError(f"{domain} is a public mail service. Enter a domain that only your organisation uses.")
        if domain not in out:
            out.append(domain)
    if not out:
        raise SSOError("Enter at least one email domain whose people sign in through this provider.")
    if len(out) > 20:
        raise SSOError("At most 20 email domains can be listed.")
    return out


def _clean_issuer(raw: str) -> str:
    issuer = (raw or "").strip()
    parts = urlsplit(issuer)
    insecure = get_settings().sso_allow_insecure_issuer and parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")
    if not issuer or len(issuer) > 500 or not parts.hostname or (parts.scheme != "https" and not insecure):
        raise SSOError("Enter the provider's issuer address, starting with https://.")
    if parts.query or parts.fragment:
        raise SSOError("The issuer address must not contain “?” or “#”.")
    return issuer


def save_connection(org_id: str, *, issuer: str, client_id: str, client_secret: Optional[str], domains,
                    default_role: str, enabled: bool, required: bool, by: str) -> dict:
    """Create or replace the organisation's connection. An empty secret keeps the stored one."""
    issuer, domains = _clean_issuer(issuer), _clean_domains(domains)
    client_id = (client_id or "").strip()
    if not client_id or len(client_id) > 300:
        raise SSOError("Enter the client ID the provider gave this application.")
    if default_role not in ROLES_FOR_NEW_PEOPLE:
        raise SSOError("New people can start as a submitter, compliance reviewer or legal reviewer. "
                       "An administrator has to be made one by another administrator.")
    current = get_connection(org_id)
    secret = (client_secret or "").strip()
    if not secret and not (current and decrypt(current["client_secret_enc"])):
        raise SSOError("Enter the client secret the provider gave this application.")
    if len(secret) > 2000:
        raise SSOError("That client secret is too long to be one.")

    # A domain belongs to one organisation. This has to look across organisations, so it runs in the system scope.
    with tenancy.scoped(None), tx() as conn:
        for row in conn.execute(select(sso_connections.c.org_id, sso_connections.c.domains).where(
                sso_connections.c.org_id != org_id)):
            taken = set(row.domains or []) & set(domains)
            if taken:
                raise SSOError(f"{sorted(taken)[0]} is already connected by another organisation.")
        for domain in domains:
            elsewhere = conn.execute(select(func.count()).select_from(users).where(
                users.c.org_id != org_id, users.c.is_active.is_(True), users.c.email.like(f"%@{domain}"))).scalar()
            if elsewhere:
                raise SSOError(f"People with {domain} addresses already belong to another organisation here, "
                               "so that domain cannot be connected.")

    values = dict(issuer=issuer, client_id=client_id, domains=domains, default_role=default_role,
                  enabled=bool(enabled), required=bool(required) and bool(enabled), updated_by=by, updated_at=now())
    if secret:
        values["client_secret_enc"] = encrypt(secret)
    with tx() as conn:
        if current:
            conn.execute(update(sso_connections).where(sso_connections.c.org_id == org_id).values(**values))
            if current["issuer"] != issuer:
                # Another provider knows people by other identities: the old links would never match again,
                # and would stop everyone being recognised by email at the new one.
                conn.execute(update(users).where(users.c.org_id == org_id, users.c.sso_subject != "")
                             .values(sso_subject=""))
        else:
            conn.execute(insert(sso_connections).values(org_id=org_id, **values))
    _forget(issuer)
    return get_connection(org_id)


def delete_connection(org_id: str) -> bool:
    with tx() as conn:
        conn.execute(delete(sso_logins).where(sso_logins.c.org_id == org_id))
        return conn.execute(delete(sso_connections).where(sso_connections.c.org_id == org_id)).rowcount > 0


def password_sign_in_refused(user: dict) -> bool:
    """True when this person's organisation requires its identity provider. Administrators
    keep their password, so a broken provider set-up cannot lock the organisation out."""
    if user["role"] == "admin":
        return False
    connection = get_connection(user["org_id"])
    return bool(connection and connection["enabled"] and connection["required"])


def connection_for_email(email: str) -> Optional[dict]:
    domain = email.rsplit("@", 1)[-1].strip().lower() if "@" in email else ""
    if not domain:
        return None
    with tenancy.scoped(None), tx() as conn:
        for row in conn.execute(select(sso_connections).where(sso_connections.c.enabled.is_(True))):
            if domain in (row.domains or []):
                return dict(row._mapping)
    return None


# ── The provider's published details ────────────────────────────────────────

def _forget(issuer: str) -> None:
    with _cache_lock:
        for key in [key for key in _cache if key[1] == issuer]:
            del _cache[key]


def _cached(kind: str, issuer: str, load, refresh: bool = False):
    key = (kind, issuer)
    with _cache_lock:
        held = _cache.get(key)
        if held and not refresh and time.monotonic() - held[0] < _CACHE_SECONDS:
            return held[1]
    value = load()
    with _cache_lock:
        _cache[key] = (time.monotonic(), value)
    return value


def _local(url: str) -> bool:
    parts = urlsplit(url)
    return (get_settings().sso_allow_insecure_issuer and parts.scheme == "http"
            and parts.hostname in ("localhost", "127.0.0.1"))


def _get_json(url: str, what: str) -> dict:
    try:
        if _local(url):         # development only: a provider running on this machine
            reply = requests.get(url, timeout=10)
            status, body = reply.status_code, reply.content
            if status >= 400:
                raise http.FetchError("http", f"HTTP {status}", status)
        else:
            body = http.fetch(url, timeout=10, max_bytes=1024 * 1024, retries=1).body
        data = json.loads(body)
    except http.FetchError as error:
        raise SSOError(f"The provider's {what} could not be read ({error.message}).", f"{what}: {error.message}", 502) from None
    except (ValueError, requests.exceptions.RequestException):
        raise SSOError(f"The provider's {what} could not be read.", f"{what}: not readable", 502) from None
    if not isinstance(data, dict):
        raise SSOError(f"The provider's {what} is not in the expected form.", f"{what}: not an object", 502)
    return data


def _endpoint(metadata: dict, name: str) -> str:
    url = metadata.get(name)
    if not isinstance(url, str) or not (url.startswith("https://") or _local(url)):
        raise SSOError("The provider's sign-in details are incomplete.", f"discovery: no usable {name}", 502)
    return url


def discover(issuer: str, refresh: bool = False) -> dict:
    """The provider's own description of itself, from its well-known address."""
    def load():
        metadata = _get_json(issuer.rstrip("/") + "/.well-known/openid-configuration", "sign-in details")
        if str(metadata.get("issuer", "")).rstrip("/") != issuer.rstrip("/"):
            raise SSOError("The address answers for a different issuer than the one entered. "
                           "Copy the issuer exactly as the provider shows it.", "discovery: issuer mismatch", 502)
        for name in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
            _endpoint(metadata, name)
        return metadata
    return _cached("metadata", issuer, load, refresh)


def _signing_key(issuer: str, metadata: dict, kid: Optional[str]):
    def load():
        keys = _get_json(_endpoint(metadata, "jwks_uri"), "signing keys").get("keys")
        if not isinstance(keys, list) or not keys:
            raise SSOError("The provider published no signing keys.", "jwks: empty", 502)
        return keys
    for refresh in (False, True):       # providers rotate keys: look again once before giving up
        keys = [key for key in _cached("keys", issuer, load, refresh) if isinstance(key, dict)
                and key.get("use", "sig") == "sig"]
        matching = [key for key in keys if key.get("kid") == kid] if kid else (keys if len(keys) == 1 else [])
        if matching:
            try:
                return jwt.PyJWK.from_dict(matching[0]).key
            except jwt.PyJWTError:
                break
    raise SSOError("The sign-in could not be verified.", "id token: no matching signing key", 401)


def check(issuer: str) -> dict:
    """For the “Test connection” button: can the provider be reached, and does it look right?"""
    try:
        issuer = _clean_issuer(issuer)
        metadata = discover(issuer, refresh=True)
        _get_json(_endpoint(metadata, "jwks_uri"), "signing keys")
    except SSOError as error:
        return {"ok": False, "detail": error.message}
    algorithms = metadata.get("id_token_signing_alg_values_supported") or []
    if algorithms and not set(algorithms) & set(ALGORITHMS):
        return {"ok": False, "detail": "The provider does not sign with any of the accepted methods (RS256 or ES256)."}
    return {"ok": True, "detail": "The provider answers and publishes its signing keys. Register the return address "
                                  "below at the provider, then try signing in from a private browser window."}


# ── Signing in ──────────────────────────────────────────────────────────────

def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


_starts_by_address: dict = {}
_starts_lock = threading.Lock()


def _count_start(ip: str) -> None:
    """Refuse an address that keeps starting sign-ins. Held in memory: the API runs as one process."""
    if not ip:
        return
    cutoff = time.monotonic() - 300
    with _starts_lock:
        if len(_starts_by_address) > 20_000:                     # never grows without bound
            for key in [k for k, times in _starts_by_address.items() if not times or times[-1] < cutoff]:
                del _starts_by_address[key]
        times = [at for at in _starts_by_address.get(ip, ()) if at > cutoff]
        if len(times) >= STARTS_PER_ADDRESS:
            _starts_by_address[ip] = times
            raise SSOError("Too many sign-ins were started. Try again in a few minutes.", "start: address rate limited", 429)
        times.append(time.monotonic())
        _starts_by_address[ip] = times


def start(email: str, browser_hash: str, ip: str = "") -> str:
    """The provider address to send this person's browser to."""
    email = (email or "").strip().lower()
    _count_start(ip)
    connection = connection_for_email(email)
    if not connection:
        raise SSOError("No company sign-in is set up for that email address. Sign in with your password, "
                       "or ask your administrator.", "start: no connection for the address", 404)
    metadata = discover(connection["issuer"])
    state, nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    with tenancy.scoped(None), tx() as conn:
        conn.execute(delete(sso_logins).where(sso_logins.c.created_at < now() - timedelta(days=1)))
        recent = conn.execute(select(func.count()).select_from(sso_logins).where(
            sso_logins.c.org_id == connection["org_id"],
            sso_logins.c.created_at > now() - timedelta(minutes=5))).scalar()
        if recent >= STARTS_PER_FIVE_MINUTES:
            raise SSOError("Too many sign-ins were started. Try again in a few minutes.", "start: rate limited", 429)
        conn.execute(insert(sso_logins).values(id=state, org_id=connection["org_id"], nonce=nonce,
                                               code_verifier=verifier, created_at=now(), browser_hash=browser_hash))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = urlencode({
        "response_type": "code", "client_id": connection["client_id"], "redirect_uri": redirect_uri(),
        "scope": "openid email profile", "state": state, "nonce": nonce,
        "code_challenge": challenge, "code_challenge_method": "S256", "login_hint": email,
    })
    endpoint = _endpoint(metadata, "authorization_endpoint")
    return f"{endpoint}{'&' if '?' in endpoint else '?'}{query}"


def _claim_login(state: str) -> dict:
    """Take the pending sign-in for this state. It can be taken once, and only while it is fresh."""
    with tenancy.scoped(None), tx() as conn:
        row = one_row(conn.execute(select(sso_logins).where(sso_logins.c.id == state)))
        fresh = now() - timedelta(minutes=LOGIN_MINUTES)
        if not row or row["used_at"] is not None:
            raise SSOError("That sign-in was already used or never started. Start again.", "callback: unknown or used state")
        taken = conn.execute(update(sso_logins).where(sso_logins.c.id == state, sso_logins.c.used_at.is_(None))
                             .values(used_at=now())).rowcount
        if not taken:
            raise SSOError("That sign-in was already used. Start again.", "callback: state used twice")
        if conn.execute(select(sso_logins.c.created_at).where(sso_logins.c.id == state)).scalar() < fresh:
            raise SSOError("That sign-in took too long. Start again.", "callback: state expired")
    return row


def _id_token(connection: dict, metadata: dict, code: str, verifier: str) -> str:
    secret = decrypt(connection["client_secret_enc"])
    if not secret:
        raise SSOError("Company sign-in needs its client secret entered again by an administrator.",
                       "token: stored client secret cannot be read", 503)
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri(), "code_verifier": verifier}
    methods = metadata.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]
    auth = None
    if "client_secret_post" in methods:
        form.update(client_id=connection["client_id"], client_secret=secret)
    else:
        auth = (connection["client_id"], secret)
    endpoint = _endpoint(metadata, "token_endpoint")
    try:
        if _local(endpoint):
            reply = requests.post(endpoint, data=form, auth=auth, timeout=10)
            status, body = reply.status_code, reply.content
        else:
            page = http.post_form(endpoint, form, auth=auth)
            status, body = page.status, page.body
        answer = json.loads(body)
    except (http.FetchError, ValueError, requests.exceptions.RequestException):
        raise SSOError("The provider did not complete the sign-in.", "token: no usable reply", 502) from None
    if status != 200 or not isinstance(answer, dict) or not isinstance(answer.get("id_token"), str):
        problem = answer.get("error") if isinstance(answer, dict) else None
        raise SSOError("The provider did not complete the sign-in.", f"token: refused ({problem or status})", 502)
    return answer["id_token"]


def _verified_claims(connection: dict, metadata: dict, token: str, nonce: str) -> dict:
    try:
        header = jwt.get_unverified_header(token)
        algorithm = header.get("alg")
        if algorithm not in ALGORITHMS:
            raise SSOError("The sign-in could not be verified.", f"id token: signing method {algorithm!r} not accepted", 401)
        key = _signing_key(connection["issuer"], metadata, header.get("kid"))
        claims = jwt.decode(token, key=key, algorithms=[algorithm], audience=connection["client_id"],
                            issuer=metadata["issuer"], leeway=60,
                            options={"require": ["exp", "iat", "iss", "aud", "sub"]})
    except jwt.PyJWTError as error:
        raise SSOError("The sign-in could not be verified.", f"id token: {type(error).__name__}", 401) from None
    audience = claims.get("aud")
    if isinstance(audience, list) and len(audience) > 1 and claims.get("azp") != connection["client_id"]:
        raise SSOError("The sign-in could not be verified.", "id token: issued to another application", 401)
    if not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
        raise SSOError("The sign-in could not be verified.", "id token: nonce does not match", 401)
    return claims


def _email_of(connection: dict, claims: dict) -> str:
    email = claims.get("email") or claims.get("preferred_username") or claims.get("upn") or ""
    email = str(email).strip().lower()
    if "@" not in email or len(email) > 320:
        raise SSOError("The provider did not say which email address signed in. Ask your administrator to "
                       "include the email claim.", "claims: no email", 401)
    if claims.get("email_verified") is False:
        raise SSOError("The provider has not verified that email address.", "claims: email not verified", 401)
    domain = email.rsplit("@", 1)[1]
    if domain not in connection["domains"]:
        raise SSOError(f"{domain} addresses do not sign in through this provider.", f"claims: domain {domain} not listed", 403)
    # A Google account can carry any address its owner once confirmed. Only an account
    # managed by the organisation's own Google Workspace carries the organisation's "hd".
    if metadata_issuer(connection) == _GOOGLE and str(claims.get("hd", "")).lower() not in connection["domains"]:
        raise SSOError("That Google account is not managed by your organisation.", "claims: Google hd not listed", 403)
    return email


def metadata_issuer(connection: dict) -> str:
    return connection["issuer"].rstrip("/")


def _person(connection: dict, claims: dict) -> tuple:
    """The account for these verified claims, created at first sign-in. Returns (user, created)."""
    org_id, subject = connection["org_id"], str(claims["sub"])[:255]
    email = _email_of(connection, claims)
    with tenancy.scoped(None):
        user = repo.get_user_by_sso_subject(org_id, subject) or repo.get_user_by_email(email)
        if user and user["org_id"] != org_id:
            raise SSOError("That email address belongs to an account in another organisation.",
                           "person: address belongs to another organisation", 403)
        if user and not user["is_active"]:
            raise SSOError("Your account here has been deactivated. Ask your administrator.",
                           "person: deactivated", 403)
        if user:
            if user["sso_subject"] and user["sso_subject"] != subject:
                # Found by email, but already tied to a different identity at the provider. Re-tying it
                # silently would let whoever holds that address at the provider take the account over.
                raise SSOError("This account is linked to a different company sign-in identity. Ask your "
                               "administrator to unlink it under Settings, People.",
                               "person: address is linked to another provider identity", 403)
            if not user["sso_subject"]:
                if user["role"] == "admin" and claims.get("email_verified") is not True:
                    raise SSOError("An administrator account is linked to company sign-in only when the provider "
                                   "confirms the email address. Sign in with your password.",
                                   "person: administrator not linked without a verified address", 403)
                repo.link_sso_subject(user["id"], subject)
            return user, False
        name = str(claims.get("name") or "").strip()[:200] or email.split("@")[0]
        try:
            user_id = repo.create_sso_user(email, name, connection["default_role"], org_id, subject)
        except repo.EmailTaken:
            raise SSOError("That email address belongs to an account in another organisation.",
                           "person: address taken", 403) from None
        return repo.get_user(user_id), True


def finish(state: str, code: str, error: str = "") -> dict:
    """Complete a sign-in the provider sent back. Returns {"code", "user", "created"}; the code
    is what the web app exchanges for a session."""
    if not state or len(state) > 200:
        raise SSOError("That sign-in link is not complete. Start again.", "callback: no state")
    login = _claim_login(state)
    try:
        return _finish(login, state, code, error)
    except SSOError as problem:
        problem.org_id = login["org_id"]
        raise


def _finish(login: dict, state: str, code: str, error: str) -> dict:
    with tenancy.scoped(None):
        connection = get_connection(login["org_id"])
    if not connection or not connection["enabled"]:
        raise SSOError("Company sign-in is turned off for your organisation.", "callback: connection off", 403)
    if error or not code:
        raise SSOError("The provider did not sign you in. Try again, or ask your administrator.",
                       f"callback: provider answered {_error_code(error) or 'without a code'}", 401)
    metadata = discover(connection["issuer"])
    claims = _verified_claims(connection, metadata, _id_token(connection, metadata, code, login["code_verifier"]),
                              login["nonce"])
    user, created = _person(connection, claims)
    handover = secrets.token_urlsafe(32)
    with tenancy.scoped(None), tx() as conn:
        conn.execute(update(sso_logins).where(sso_logins.c.id == state).values(
            user_id=user["id"], exchange_hash=_digest(handover)))
    return {"code": handover, "user": user, "created": created, "org_id": connection["org_id"]}


def _error_code(error: str) -> str:
    """The provider's error code if it looks like one (access_denied, login_required…); anything else is not recorded."""
    return error if re.fullmatch(r"[a-z_]{1,40}", error or "") else ("an error" if error else "")


def exchange(code: str, browser_key: str = "") -> dict:
    """Swap the one-time code for the person it was issued to. Works once, for a minute, and only
    in the browser that started the sign-in."""
    if not code or len(code) > 200:
        raise SSOError("That sign-in could not be completed. Start again.", "exchange: no code", 401)
    with tenancy.scoped(None), tx() as conn:
        row = one_row(conn.execute(select(sso_logins).where(sso_logins.c.exchange_hash == _digest(code))))
        if not row or row["exchanged_at"] is not None or not row["user_id"]:
            raise SSOError("That sign-in could not be completed. Start again.", "exchange: unknown or used code", 401)
        # Someone else's sign-in, sent as a link, must not sign this browser in to their account.
        if not row["browser_hash"] or not hmac.compare_digest(
                hashlib.sha256((browser_key or "").encode()).hexdigest(), row["browser_hash"]):
            raise SSOError("That sign-in was not started in this browser. Start again.",
                           "exchange: not the browser that started it", 401)
        taken = conn.execute(update(sso_logins).where(sso_logins.c.id == row["id"], sso_logins.c.exchanged_at.is_(None))
                             .values(exchanged_at=now())).rowcount
        used_at = conn.execute(select(sso_logins.c.used_at).where(sso_logins.c.id == row["id"])).scalar()
        if not taken or used_at < now() - timedelta(seconds=EXCHANGE_SECONDS):
            raise SSOError("That sign-in could not be completed. Start again.", "exchange: code expired", 401)
        user = repo.get_user(row["user_id"])
    if not user or not user["is_active"]:
        raise SSOError("Your account here has been deactivated.", "exchange: account not active", 403)
    return user
