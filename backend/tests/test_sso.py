"""Single sign-on, driven through the API against a stand-in identity provider.

The provider below behaves like a real OpenID Connect provider: it checks the client's
secret, the return address and the PKCE verifier, and signs ID tokens with its own key.
Each test then tries one way of getting in that must not work.
"""
import base64
import hashlib
import json
import time
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from backend.tests.support import ADMIN, COMPLIANCE, DEMO_PASSWORD, GOOD_PASSWORD, SUBMITTER, add_user

ISSUER = "https://login.acme-idp.example"
CLIENT_ID = "complyline-client"
CLIENT_SECRET = "s3cret-from-the-provider-0123456789"
RETURN_ADDRESS = "http://localhost:8000/api/auth/sso/callback"
APP = "https://app.example.com"

# What a browser keeps to itself while a sign-in is away at the provider, and the hash it sends first.
KEY = "browser-key-" + "k" * 32
KEY_HASH = hashlib.sha256(KEY.encode()).hexdigest()


class Provider:
    def __init__(self, web, issuer=ISSUER):
        self.web, self.issuer = web, issuer
        self.key, self.kid = rsa.generate_private_key(public_exponent=65537, key_size=2048), "key-1"
        self.codes, self.token_calls, self.tweak, self.metadata_extra = {}, [], None, {}
        web.handle(f"{issuer}/.well-known/openid-configuration", lambda method, kwargs: (200, self.metadata()))
        web.handle(f"{issuer}/keys", lambda method, kwargs: (200, self.jwks()))
        web.handle(f"{issuer}/token", self._token)

    def metadata(self):
        return {"issuer": self.issuer, "authorization_endpoint": f"{self.issuer}/authorize",
                "token_endpoint": f"{self.issuer}/token", "jwks_uri": f"{self.issuer}/keys",
                "id_token_signing_alg_values_supported": ["RS256"], **self.metadata_extra}

    def jwks(self):
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        return {"keys": [{**jwk, "kid": self.kid, "use": "sig", "alg": "RS256"}]}

    def rotate_key(self):
        self.key, self.kid = rsa.generate_private_key(public_exponent=65537, key_size=2048), "key-2"

    def approve(self, authorize_url, email, **claims):
        """The person signs in at the provider. Returns the code the provider sends back."""
        query = {key: values[0] for key, values in parse_qs(urlsplit(authorize_url).query).items()}
        assert authorize_url.startswith(f"{self.issuer}/authorize?")
        assert query["response_type"] == "code" and query["client_id"] == CLIENT_ID
        assert query["redirect_uri"] == RETURN_ADDRESS and query["code_challenge_method"] == "S256"
        assert "openid" in query["scope"].split() and len(query["state"]) >= 32 and len(query["nonce"]) >= 32
        code = f"code-{len(self.codes) + 1}"
        self.codes[code] = {"challenge": query["code_challenge"], "claims": {
            "iss": self.issuer, "aud": CLIENT_ID, "sub": claims.pop("sub", None) or f"subject-of-{email.lower()}", "email": email, "email_verified": True,
            "name": email.split("@")[0].title(), "nonce": query["nonce"], "iat": int(time.time()),
            "exp": int(time.time()) + 300, **claims}}
        return query["state"], code

    def _token(self, method, kwargs):
        form = dict(kwargs.get("data") or {})
        self.token_calls.append(form)
        assert method == "POST"
        client = kwargs.get("auth") or (form.get("client_id"), form.get("client_secret"))
        if tuple(client) != (CLIENT_ID, CLIENT_SECRET):
            return 401, {"error": "invalid_client"}
        grant = self.codes.pop(form.get("code"), None)
        if not grant or form.get("grant_type") != "authorization_code" or form.get("redirect_uri") != RETURN_ADDRESS:
            return 400, {"error": "invalid_grant"}
        expected = base64.urlsafe_b64encode(hashlib.sha256(form.get("code_verifier", "").encode()).digest()).rstrip(b"=")
        if expected.decode() != grant["challenge"]:
            return 400, {"error": "invalid_grant", "error_description": "PKCE verifier does not match"}
        token = jwt.encode(grant["claims"], self.key, algorithm="RS256", headers={"kid": self.kid})
        if self.tweak:
            token = self.tweak(token, grant["claims"])
        return 200, {"access_token": "unused", "token_type": "Bearer", "id_token": token}


@pytest.fixture
def provider(web):
    from backend.app.identity import sso
    sso._cache.clear()
    return Provider(web)


@pytest.fixture
def connected(client, auth, provider):
    """The demo organisation (people at company.com) connected to the provider."""
    _connect(client, auth(ADMIN))
    return provider


def _connect(client, headers, **changes):
    body = {"issuer": ISSUER, "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "domains": ["company.com"],
            "default_role": "submitter", "enabled": True, "required": False, **changes}
    return client.post("/api/admin/sso", headers=headers, json=body)


def _start(client, email):
    reply = client.post("/api/auth/sso/start", json={"email": email, "browser_key_hash": KEY_HASH})
    assert reply.status_code == 200, reply.text
    return reply.json()["url"]


def _return(client, state, code, **extra):
    """The provider sends the browser back. Returns what lands in the web app's address fragment."""
    reply = client.get("/api/auth/sso/callback", params={"state": state, "code": code, **extra}, follow_redirects=False)
    assert reply.status_code == 303, reply.text
    location = reply.headers["location"]
    assert location.startswith(f"{APP}/sso#")
    return {key: values[0] for key, values in parse_qs(location.split("#", 1)[1]).items()}


def _sign_in(client, provider, email, **claims):
    state, code = provider.approve(_start(client, email), email, **claims)
    return _return(client, state, code)


def _session(client, provider, email, **claims):
    landed = _sign_in(client, provider, email, **claims)
    assert "code" in landed, landed
    reply = client.post("/api/auth/sso/exchange", json={"code": landed["code"], "browser_key": KEY})
    assert reply.status_code == 200, reply.text
    return reply.json()


def _actions(client, auth):
    return [entry["action"] for entry in client.get("/api/audit-log?limit=500", headers=auth(ADMIN)).json()["entries"]]


def _refused(client, auth, provider, email, expected, **claims):
    """A sign-in that must not work: no session, nobody created, and the reason on the record."""
    from sqlalchemy import text

    from backend.app.platform import tenancy
    from backend.app.platform.db import tx
    people = len(client.get("/api/auth/users", headers=auth(ADMIN)).json()["users"])
    landed = _sign_in(client, provider, email, **claims)
    assert "code" not in landed and landed["error"]
    assert len(client.get("/api/auth/users", headers=auth(ADMIN)).json()["users"]) == people
    with tenancy.scoped(None), tx() as conn:
        reasons = conn.execute(text("SELECT detail FROM audit_log WHERE action = 'sso_login_failed'")).scalars().all()
    assert any(expected in reason for reason in reasons), reasons
    return landed["error"]


# ── Signing in ──────────────────────────────────────────────────────────────

def test_a_new_person_signs_in_and_gets_an_account_in_their_organisation(client, auth, connected):
    session = _session(client, connected, "new.joiner@company.com")
    user = session["user"]
    ours = client.get("/api/auth/me", headers=auth(ADMIN)).json()
    assert user["email"] == "new.joiner@company.com" and user["role"] == "submitter" and user["name"] == "New.Joiner"
    assert user["org_id"] == ours["org_id"] and user["company"] == ours["company"] and user["sign_in"] == "sso"
    assert "sso_subject" not in user and "password_hash" not in user
    headers = {"Authorization": f"Bearer {session['token']}"}
    assert client.get("/api/auth/me", headers=headers).json()["id"] == user["id"]
    assert client.get("/api/submissions", headers=headers).status_code == 200
    # The provider was asked properly: PKCE verifier sent, secret in the request, never in the address.
    assert len(connected.token_calls) == 1 and len(connected.token_calls[0]["code_verifier"]) >= 43
    actions = _actions(client, auth)
    assert "user_created_by_sso" in actions and actions.count("login") >= 2

    # The second time, the same account: nobody is created twice, even if the address changed case.
    again = _session(client, connected, "New.Joiner@company.com")
    assert again["user"]["id"] == user["id"]
    people = client.get("/api/auth/users", headers=auth(ADMIN)).json()["users"]
    assert [p["email"] for p in people].count("new.joiner@company.com") == 1
    # An account made this way has no password to guess.
    for password in ("", "password", GOOD_PASSWORD):
        assert client.post("/api/auth/login", json={"email": "new.joiner@company.com",
                                                    "password": password}).status_code in (401, 422)


def test_someone_who_already_has_an_account_keeps_it(client, auth, connected):
    before = client.get("/api/auth/me", headers=auth(COMPLIANCE)).json()
    session = _session(client, connected, COMPLIANCE)
    assert session["user"]["id"] == before["id"] and session["user"]["role"] == "compliance"
    assert session["user"]["sign_in"] == "both"
    # If the provider later reports a new address for the same person, it is still the same account.
    state, code = connected.approve(_start(client, COMPLIANCE), "renamed@company.com", sub=f"subject-of-{COMPLIANCE}")
    landed = _return(client, state, code)
    assert client.post("/api/auth/sso/exchange", json={"code": landed["code"], "browser_key": KEY}).json()["user"]["id"] == before["id"]


def test_each_step_works_once(client, auth, connected):
    state, code = connected.approve(_start(client, "once@company.com"), "once@company.com")
    landed = _return(client, state, code)
    # The provider's answer cannot be replayed...
    replay = _return(client, state, code)
    assert "code" not in replay and "already used" in replay["error"]
    # ...and neither can the web app's one-time code.
    assert client.post("/api/auth/sso/exchange", json={"code": landed["code"], "browser_key": KEY}).status_code == 200
    assert client.post("/api/auth/sso/exchange", json={"code": landed["code"], "browser_key": KEY}).status_code == 401
    assert client.post("/api/auth/sso/exchange", json={"code": "made-up", "browser_key": KEY}).status_code == 401
    assert client.post("/api/auth/sso/exchange", json={"code": "", "browser_key": KEY}).status_code == 401


def test_a_sign_in_that_takes_too_long_is_refused(client, auth, connected):
    from datetime import timedelta

    from sqlalchemy import update

    from backend.app.platform import tenancy
    from backend.app.platform.db import now, tx
    from backend.app.platform.schema import sso_logins
    state, code = connected.approve(_start(client, "slow@company.com"), "slow@company.com")
    with tenancy.scoped(None), tx() as conn:
        conn.execute(update(sso_logins).values(created_at=now() - timedelta(minutes=11)))
    assert "took too long" in _return(client, state, code)["error"]

    landed = _sign_in(client, connected, "slow@company.com")
    with tenancy.scoped(None), tx() as conn:
        conn.execute(update(sso_logins).values(used_at=now() - timedelta(minutes=2)))
    assert client.post("/api/auth/sso/exchange", json={"code": landed["code"], "browser_key": KEY}).status_code == 401


def test_a_made_up_or_missing_state_is_refused(client, auth, connected):
    for state in ("", "never-issued", "x" * 500):
        reply = client.get("/api/auth/sso/callback", params={"state": state, "code": "anything"}, follow_redirects=False)
        assert reply.status_code == 303 and "#error=" in reply.headers["location"]
    assert connected.token_calls == []


def test_the_provider_saying_no_is_passed_on(client, auth, connected):
    state, _ = connected.approve(_start(client, "denied@company.com"), "denied@company.com")
    landed = _return(client, state, "", error="access_denied")
    assert "did not sign you in" in landed["error"] and connected.token_calls == []
    # The organisation's own audit log shows the failed attempt and why.
    entries = client.get("/api/audit-log?limit=500", headers=auth(ADMIN)).json()["entries"]
    failed = [entry for entry in entries if entry["action"] == "sso_login_failed"]
    assert len(failed) == 1 and "access_denied" in failed[0]["detail"]


# ── Tokens that must not be believed ────────────────────────────────────────

def _resign(key, kid="key-1", algorithm="RS256", **changes):
    def tweak(token, claims):
        return jwt.encode({**claims, **changes}, key, algorithm=algorithm, headers={"kid": kid})
    return tweak


def test_a_token_signed_by_someone_else_is_refused(client, auth, connected):
    stranger = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    connected.tweak = _resign(stranger)
    _refused(client, auth, connected, "mallory@company.com", "id token: InvalidSignatureError")


def test_an_unsigned_token_is_refused(client, auth, connected):
    def unsigned(token, claims):
        part = lambda data: base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()  # noqa: E731
        return f"{part({'alg': 'none', 'typ': 'JWT'})}.{part(claims)}."
    connected.tweak = unsigned
    _refused(client, auth, connected, "mallory@company.com", "signing method 'none' not accepted")


def test_a_token_signed_with_a_shared_secret_is_refused(client, auth, connected):
    """The classic confusion: sign with HS256 using something the attacker knows."""
    for secret in (CLIENT_SECRET, connected.jwks()["keys"][0]["n"]):
        def forged(token, claims, secret=secret):
            return jwt.encode(claims, secret, algorithm="HS256", headers={"kid": "key-1"})
        connected.tweak = forged
        _refused(client, auth, connected, "mallory@company.com", "signing method 'HS256' not accepted")


@pytest.mark.parametrize("changes, reason", [
    ({"aud": "some-other-application"}, "id token: InvalidAudienceError"),
    ({"iss": "https://login.evil.example"}, "id token: InvalidIssuerError"),
    ({"exp": int(time.time()) - 3600}, "id token: ExpiredSignatureError"),
    ({"nonce": "not-the-one-we-sent"}, "nonce does not match"),
    ({"aud": [CLIENT_ID, "another-app"], "azp": "another-app"}, "issued to another application"),
    ({"email_verified": False}, "email not verified"),
    ({"email": "boss@other-bank.example"}, "domain other-bank.example not listed"),
    ({"email": ""}, "no email"),
])
def test_a_token_with_the_wrong_contents_is_refused(client, auth, connected, changes, reason):
    connected.tweak = lambda token, claims: jwt.encode({**claims, **changes}, connected.key, algorithm="RS256",
                                                       headers={"kid": connected.kid})
    _refused(client, auth, connected, "mallory@company.com", reason)


def test_a_token_missing_required_claims_is_refused(client, auth, connected):
    def stripped(token, claims):
        kept = {key: value for key, value in claims.items() if key != "exp"}
        return jwt.encode(kept, connected.key, algorithm="RS256", headers={"kid": connected.kid})
    connected.tweak = stripped
    _refused(client, auth, connected, "mallory@company.com", "id token: MissingRequiredClaimError")


def test_the_provider_changing_its_key_does_not_lock_people_out(client, auth, connected):
    assert _session(client, connected, "first@company.com")["user"]["email"] == "first@company.com"
    connected.rotate_key()
    assert _session(client, connected, "second@company.com")["user"]["email"] == "second@company.com"


def test_a_google_account_must_be_managed_by_the_organisation(client, auth, web):
    from backend.app.identity import sso
    sso._cache.clear()
    google = Provider(web, issuer="https://accounts.google.com")
    assert _connect(client, auth(ADMIN), issuer="https://accounts.google.com").status_code == 200
    # A personal Google account can carry any address its owner once confirmed.
    _refused(client, auth, google, "mallory@company.com", "Google hd not listed")
    assert _session(client, google, "real@company.com", hd="company.com")["user"]["email"] == "real@company.com"


# ── Who may sign in ─────────────────────────────────────────────────────────

def test_an_address_that_belongs_to_another_organisation_is_refused(client, auth, connected):
    """Their administrator lists our domain? Refused at set-up. And if a person with our address
    somehow sits in their organisation, signing in through our provider does not move them."""
    add_user("contractor@company.com", role="compliance", company="Other Bank")
    reason = _refused(client, auth, connected, "contractor@company.com", "another organisation")
    assert "another organisation" in reason


def test_a_deactivated_person_cannot_come_back_through_the_provider(client, auth, connected):
    user = _session(client, connected, "leaver@company.com")["user"]
    assert client.post(f"/api/auth/users/{user['id']}/active", headers=auth(ADMIN), json={"active": False}).status_code == 200
    reason = _refused(client, auth, connected, "leaver@company.com", "person: deactivated")
    assert "deactivated" in reason


def test_a_session_from_sign_on_ends_when_the_person_is_deactivated(client, auth, connected):
    session = _session(client, connected, "leaver@company.com")
    headers = {"Authorization": f"Bearer {session['token']}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    client.post(f"/api/auth/users/{session['user']['id']}/active", headers=auth(ADMIN), json={"active": False})
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_requiring_company_sign_in_closes_the_password_door_except_for_administrators(client, auth, connected):
    admin = auth(ADMIN)             # signed in before the rule
    assert _connect(client, admin, required=True, client_secret="").json()["required"] is True
    refused = client.post("/api/auth/login", json={"email": COMPLIANCE, "password": DEMO_PASSWORD})
    assert refused.status_code == 403 and "company account" in refused.json()["detail"]
    # A wrong password still gets the ordinary answer, so the rule tells a guesser nothing.
    wrong = client.post("/api/auth/login", json={"email": COMPLIANCE, "password": "not-the-password"})
    assert wrong.status_code == 401 and wrong.json()["detail"] == "Invalid email or password."
    # Administrators keep their password, so a broken provider cannot lock the organisation out.
    assert client.post("/api/auth/login", json={"email": ADMIN, "password": DEMO_PASSWORD}).status_code == 200
    # The same person gets in through the provider.
    assert _session(client, connected, COMPLIANCE)["user"]["email"] == COMPLIANCE
    assert "login_blocked_sso_required" in _actions(client, auth)
    # Another organisation is not affected.
    add_user("reviewer@other-bank.example", company="Other Bank")
    assert client.post("/api/auth/login", json={"email": "reviewer@other-bank.example",
                                                "password": GOOD_PASSWORD}).status_code == 200


def test_turning_it_off_stops_sign_ins(client, auth, connected):
    state, code = connected.approve(_start(client, "late@company.com"), "late@company.com")
    assert _connect(client, auth(ADMIN), enabled=False, required=True, client_secret="").status_code == 200
    assert client.get("/api/admin/sso", headers=auth(ADMIN)).json()["required"] is False     # off cannot be required
    assert "turned off" in _return(client, state, code)["error"]
    assert client.post("/api/auth/sso/start", json={"email": "late@company.com", "browser_key_hash": KEY_HASH}).status_code == 404
    assert client.post("/api/auth/login", json={"email": COMPLIANCE, "password": DEMO_PASSWORD}).status_code == 200


def test_an_address_with_no_connection_is_told_to_use_a_password(client, auth, connected):
    for email in ("someone@unconnected.example", "not-an-address", ""):
        reply = client.post("/api/auth/sso/start", json={"email": email, "browser_key_hash": KEY_HASH})
        assert reply.status_code == 404 and "password" in reply.json()["detail"]


# ── Setting it up ───────────────────────────────────────────────────────────

def test_only_an_administrator_sets_it_up_and_the_secret_never_comes_back(client, auth, provider):
    for email in (COMPLIANCE, SUBMITTER):
        assert client.get("/api/admin/sso", headers=auth(email)).status_code == 403
        assert _connect(client, auth(email)).status_code == 403
        assert client.delete("/api/admin/sso", headers=auth(email)).status_code == 403
    assert client.get("/api/admin/sso").status_code == 401
    empty = client.get("/api/admin/sso", headers=auth(ADMIN)).json()
    assert empty["configured"] is False and empty["redirect_uri"] == RETURN_ADDRESS

    saved = _connect(client, auth(ADMIN))
    assert saved.status_code == 200
    view = saved.json()
    assert view["configured"] and view["has_secret"] and view["secret_readable"] and view["domains"] == ["company.com"]
    assert CLIENT_SECRET not in saved.text and "client_secret" not in view
    # It is encrypted where it is stored.
    from sqlalchemy import select

    from backend.app.platform import tenancy
    from backend.app.platform.db import tx
    from backend.app.platform.schema import sso_connections
    with tenancy.scoped(None), tx() as conn:
        stored = conn.execute(select(sso_connections.c.client_secret_enc)).scalar()
    assert stored and CLIENT_SECRET not in stored
    # Saving again without a secret keeps the stored one, and the change is on the record without it.
    assert _connect(client, auth(ADMIN), client_secret="", default_role="compliance").json()["default_role"] == "compliance"
    assert _session(client, provider, "kept@company.com")["user"]["role"] == "compliance"
    log = client.get("/api/audit-log?limit=500", headers=auth(ADMIN)).text
    assert "sso_connection_saved" in log and CLIENT_SECRET not in log
    # Another organisation's administrator sees nothing of it.
    add_user("admin@other-bank.example", role="admin", company="Other Bank")
    token = client.post("/api/auth/login", json={"email": "admin@other-bank.example", "password": GOOD_PASSWORD}).json()["token"]
    assert client.get("/api/admin/sso", headers={"Authorization": f"Bearer {token}"}).json()["configured"] is False

    assert client.delete("/api/admin/sso", headers=auth(ADMIN)).json()["configured"] is False
    assert client.delete("/api/admin/sso", headers=auth(ADMIN)).status_code == 404
    assert client.post("/api/auth/sso/start", json={"email": "kept@company.com", "browser_key_hash": KEY_HASH}).status_code == 404


@pytest.mark.parametrize("changes, message", [
    ({"issuer": "http://login.acme-idp.example"}, "https://"),
    ({"issuer": "login.acme-idp.example"}, "https://"),
    ({"issuer": ISSUER + "?tenant=1"}, "must not contain"),
    ({"client_id": "  "}, "client ID"),
    ({"client_secret": ""}, "client secret"),
    ({"domains": []}, "at least one email domain"),
    ({"domains": ["gmail.com"]}, "public mail service"),
    ({"domains": ["not a domain"]}, "not an email domain"),
    ({"domains": ["*.company.com"]}, "not an email domain"),
    ({"default_role": "admin"}, "administrator"),
    ({"default_role": "owner"}, "administrator"),
])
def test_a_connection_that_would_be_unsafe_is_not_saved(client, auth, provider, changes, message):
    reply = _connect(client, auth(ADMIN), **changes)
    assert reply.status_code == 400 and message in reply.json()["detail"], reply.text
    assert client.get("/api/admin/sso", headers=auth(ADMIN)).json()["configured"] is False


def test_an_organisation_cannot_claim_another_organisations_people(client, auth, provider):
    add_user("admin@other-bank.example", role="admin", company="Other Bank")
    token = client.post("/api/auth/login", json={"email": "admin@other-bank.example", "password": GOOD_PASSWORD}).json()["token"]
    theirs = {"Authorization": f"Bearer {token}"}
    # Their administrator lists our domain: refused, because our people already have accounts here.
    reply = _connect(client, theirs, domains=["company.com"])
    assert reply.status_code == 400 and "another organisation" in reply.json()["detail"]
    # A domain is connected by one organisation only.
    assert _connect(client, auth(ADMIN), domains=["company.com", "acme-holdings.example"]).status_code == 200
    reply = _connect(client, theirs, domains=["other-bank.example", "acme-holdings.example"])
    assert reply.status_code == 400 and "already connected" in reply.json()["detail"]
    assert _connect(client, theirs, domains=["other-bank.example"]).status_code == 200


def test_the_connection_test_reports_what_is_wrong(client, auth, provider, web):
    from backend.app.identity import sso
    check = lambda issuer: client.post("/api/admin/sso/test", headers=auth(ADMIN), json={"issuer": issuer}).json()  # noqa: E731
    assert check(ISSUER)["ok"] is True
    assert check("https://nothing-here.example")["ok"] is False
    assert "could not be read" in check("https://nothing-here.example")["detail"]
    # The address answers for a different issuer (a copy-paste of the wrong tenant, or a lookalike).
    web.handle("https://lookalike.example/.well-known/openid-configuration", lambda m, k: (200, provider.metadata()))
    assert "different issuer" in check("https://lookalike.example")["detail"]
    # An address inside the hosting network is never contacted.
    web.dns["idp.internal.example"] = "10.0.0.5"
    web.handle("https://idp.internal.example/.well-known/openid-configuration", lambda m, k: (200, {}))
    sso._cache.clear()
    before = len(web.requested)
    assert check("https://idp.internal.example")["ok"] is False
    assert "https://idp.internal.example/.well-known/openid-configuration" not in web.requested[before:]
    assert client.post("/api/admin/sso/test", headers=auth(COMPLIANCE), json={"issuer": ISSUER}).status_code == 403


def test_a_provider_whose_endpoints_are_not_https_is_not_used(client, auth, provider):
    provider.metadata_extra = {"token_endpoint": "http://login.acme-idp.example/token"}
    assert _connect(client, auth(ADMIN)).status_code == 200
    reply = client.post("/api/auth/sso/start", json={"email": "anyone@company.com", "browser_key_hash": KEY_HASH})
    assert reply.status_code == 502


def test_a_changed_secret_key_asks_for_the_client_secret_again(client, auth, connected, monkeypatch):
    from cryptography.fernet import Fernet

    from backend.app.identity import sso
    monkeypatch.setattr(sso, "_cipher", lambda: Fernet(base64.urlsafe_b64encode(b"k" * 32)))
    assert client.get("/api/admin/sso", headers=auth(ADMIN)).json()["secret_readable"] is False
    landed = _sign_in(client, connected, "anyone@company.com")
    assert "client secret entered again" in landed["error"]


# ── Found by an independent security review ─────────────────────────────────

def test_a_sign_in_finishes_only_in_the_browser_that_started_it(client, connected):
    """Someone who starts a sign-in to their own account and sends you the link must not sign your browser in as them."""
    landed = _sign_in(client, connected, "sender@company.com")
    for wrong in ("another-browsers-value-0123456789", "x" * 16):
        refused = client.post("/api/auth/sso/exchange", json={"code": landed["code"], "browser_key": wrong})
        assert refused.status_code == 401 and "not started in this browser" in refused.json()["detail"]
    assert client.post("/api/auth/sso/exchange", json={"code": landed["code"]}).status_code == 422      # no value at all
    assert client.post("/api/auth/sso/start", json={"email": "sender@company.com"}).status_code == 422   # nor a start without its hash
    # The browser that started it is unaffected by the attempts.
    assert client.post("/api/auth/sso/exchange", json={"code": landed["code"], "browser_key": KEY}).status_code == 200


def test_an_account_is_not_handed_to_a_different_identity_that_carries_its_address(client, auth, connected):
    first = _session(client, connected, "pat@company.com")["user"]
    # Someone else at the provider now carries Pat's address (re-used, or set by hand).
    taken = _sign_in(client, connected, "pat@company.com", sub="a-different-person")
    assert "code" not in taken and "linked to a different company sign-in identity" in taken["error"]

    # An administrator can unlink the account when the change is genuine; it ends Pat's sessions.
    admin = auth(ADMIN)
    assert client.post(f"/api/auth/users/{first['id']}/unlink-sso", headers=admin).status_code == 200
    assert client.post(f"/api/auth/users/{first['id']}/unlink-sso", headers=admin).status_code == 400      # nothing left to unlink
    assert "unlink_sso" in _actions(client, auth)
    again = _session(client, connected, "pat@company.com", sub="a-different-person")["user"]
    assert again["id"] == first["id"]


def test_an_administrator_is_linked_only_when_the_provider_confirms_the_address(client, auth, connected):
    unconfirmed = _sign_in(client, connected, ADMIN, email_verified=None)
    assert "code" not in unconfirmed and "Sign in with your password" in unconfirmed["error"]
    confirmed = _session(client, connected, ADMIN)
    assert confirmed["user"]["role"] == "admin" and confirmed["user"]["sign_in"] == "both"
    # A reviewer's account is linked on the provider's word alone, as before.
    assert _session(client, connected, COMPLIANCE, email_verified=None)["user"]["email"] == COMPLIANCE


def test_changing_the_provider_forgets_the_old_links(client, auth, connected):
    from backend.app.identity import repo
    person = _session(client, connected, "pat@company.com")["user"]
    assert repo.get_user(person["id"])["sso_subject"]
    assert _connect(client, auth(ADMIN), issuer="https://login.new-idp.example").status_code == 200
    assert not repo.get_user(person["id"])["sso_subject"]


def test_only_a_recognised_error_code_from_the_provider_is_written_to_the_audit_log(client, auth, connected):
    """Anyone can open the return address with any text after error=. That text must not reach the sealed log."""
    def failed_with(error):
        state = parse_qs(urlsplit(_start(client, "pat@company.com")).query)["state"][0]
        landed = _return(client, state, "", error=error)
        assert "code" not in landed
        entries = client.get("/api/audit-log", headers=auth(ADMIN)).json()["entries"]
        return next(entry["detail"] for entry in entries if entry["action"] == "sso_login_failed")

    assert failed_with("access_denied") == "callback: provider answered access_denied"
    assert failed_with("URGENT: your session expired, sign in at evil.example") == "callback: provider answered an error"


def test_one_address_cannot_use_up_an_organisations_sign_in_starts(connected):
    from backend.app.identity import sso
    sso._starts_by_address.clear()
    for _ in range(sso.STARTS_PER_ADDRESS):
        sso.start("pat@company.com", KEY_HASH, "203.0.113.9")
    with pytest.raises(sso.SSOError) as refused:
        sso.start("pat@company.com", KEY_HASH, "203.0.113.9")
    assert refused.value.status == 429
    assert sso.start("pat@company.com", KEY_HASH, "198.51.100.7")           # everyone else carries on
    sso._starts_by_address.clear()
