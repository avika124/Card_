"""Security behaviour: passwords, sessions, sign-in limits, account management,
browser access, uploads and outbound fetches."""
import time

import jwt
import pytest

from backend.tests.support import (
    ADMIN,
    COMPLIANCE,
    DEMO_PASSWORD,
    GOOD_PASSWORD,
    LEGAL,
    SUBMITTER,
    add_user,
    page,
    reload_settings,
    stored_password_hash,
)

OWNER = "owner@bank.example"
NEW_PASSWORD = "an entirely different passphrase"


def _login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _headers(client, email, password=GOOD_PASSWORD):
    resp = _login(client, email, password)
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


# ── Passwords ───────────────────────────────────────────────────────────────

def test_passwords_are_stored_with_argon2(client):
    assert stored_password_hash(COMPLIANCE).startswith("$argon2id$")


def test_old_style_hash_still_signs_in_and_is_upgraded(client):
    add_user("veteran@company.com", legacy_hash=True)
    assert not stored_password_hash("veteran@company.com").startswith("$argon2")
    assert _login(client, "veteran@company.com", "wrong password entirely").status_code == 401
    assert _login(client, "veteran@company.com", GOOD_PASSWORD).status_code == 200
    assert stored_password_hash("veteran@company.com").startswith("$argon2id$")
    assert _login(client, "veteran@company.com", GOOD_PASSWORD).status_code == 200


def test_email_is_not_case_sensitive_at_sign_in(client):
    assert _login(client, "Compliance@Company.COM", DEMO_PASSWORD).status_code == 200


@pytest.mark.parametrize("candidate, accepted", [
    ("short", False),
    ("password123", False),
    ("passwordpassword", False),
    ("aaaaaaaaaaaaaaaa", False),
    ("compliance2026", False),
    (NEW_PASSWORD, True),
])
def test_password_rules(client, auth, candidate, accepted):
    resp = client.post("/api/auth/change-password", headers=auth(COMPLIANCE),
                       json={"current_password": DEMO_PASSWORD, "new_password": candidate})
    assert resp.status_code == (200 if accepted else 400), resp.text


def test_changing_password_needs_the_current_one_and_ends_old_sessions(client, auth):
    old = auth(COMPLIANCE)
    wrong = client.post("/api/auth/change-password", headers=old,
                        json={"current_password": "not it", "new_password": NEW_PASSWORD})
    same = client.post("/api/auth/change-password", headers=old,
                       json={"current_password": DEMO_PASSWORD, "new_password": DEMO_PASSWORD})
    assert wrong.status_code == same.status_code == 400

    changed = client.post("/api/auth/change-password", headers=old,
                          json={"current_password": DEMO_PASSWORD, "new_password": NEW_PASSWORD})
    assert changed.status_code == 200
    fresh = {"Authorization": f"Bearer {changed.json()['token']}"}
    assert changed.json()["user"]["must_change_password"] is False
    assert client.get("/api/auth/me", headers=fresh).status_code == 200
    assert client.get("/api/auth/me", headers=old).status_code == 401           # the old session is over
    assert _login(client, COMPLIANCE, DEMO_PASSWORD).status_code == 401
    assert _login(client, COMPLIANCE, NEW_PASSWORD).status_code == 200


# ── Production start-up and default passwords ───────────────────────────────

def test_production_has_no_demo_accounts_and_creates_the_configured_admin(production):
    for demo in (ADMIN, COMPLIANCE, LEGAL, SUBMITTER):
        assert _login(production, demo, DEMO_PASSWORD).status_code == 401
    resp = _login(production, OWNER, GOOD_PASSWORD)
    assert resp.status_code == 200
    user = resp.json()["user"]
    assert user["role"] == "admin" and user["company"] == "First Example Bank"
    assert user["must_change_password"] is False


def test_the_configured_admin_password_is_applied_when_set_or_changed_not_on_every_start(production, monkeypatch):
    from fastapi.testclient import TestClient

    from backend.tests.support import make_app
    headers = _headers(production, OWNER)
    production.post("/api/auth/change-password", headers=headers,
                    json={"current_password": GOOD_PASSWORD, "new_password": NEW_PASSWORD})
    with TestClient(make_app()) as restarted:                    # a restart keeps the password they chose
        assert _login(restarted, OWNER, NEW_PASSWORD).status_code == 200
        assert _login(restarted, OWNER, GOOD_PASSWORD).status_code == 401

    recovery = "a different recovery passphrase"                 # locked out: the operator sets a new one
    monkeypatch.setenv("ADMIN_PASSWORD", recovery)
    reload_settings()
    with TestClient(make_app()) as recovered:
        assert _login(recovered, OWNER, recovery).status_code == 200
        assert _login(recovered, OWNER, NEW_PASSWORD).status_code == 401


def test_the_published_default_password_does_not_open_an_account_in_production(production):
    add_user("compliance@company.com", company="First Example Bank", password=DEMO_PASSWORD)
    blocked = _login(production, "compliance@company.com", DEMO_PASSWORD)
    assert blocked.status_code == 403 and "default password" in blocked.json()["detail"]
    assert "token" not in blocked.json()

    # An administrator resets it; the person then signs in and must choose their own.
    owner = _headers(production, OWNER)
    uid = next(u["id"] for u in production.get("/api/auth/users", headers=owner).json()["users"]
               if u["email"] == "compliance@company.com")
    assert production.post(f"/api/auth/users/{uid}/reset-password", headers=owner,
                           json={"password": NEW_PASSWORD}).status_code == 200
    resp = _login(production, "compliance@company.com", NEW_PASSWORD)
    assert resp.status_code == 200 and resp.json()["user"]["must_change_password"] is True


def test_an_account_whose_password_no_longer_meets_the_rules_must_replace_it_first(production):
    add_user("compliance@company.com", company="First Example Bank", password="short-one")
    resp = _login(production, "compliance@company.com", "short-one")
    assert resp.status_code == 200 and resp.json()["user"]["must_change_password"] is True
    headers = {"Authorization": f"Bearer {resp.json()['token']}"}

    blocked = production.get("/api/submissions", headers=headers)
    assert blocked.status_code == 403 and blocked.json()["detail"] == "password_change_required"
    assert production.get("/api/analytics", headers=headers).status_code == 403
    assert production.get("/api/auth/me", headers=headers).json()["must_change_password"] is True

    weak = production.post("/api/auth/change-password", headers=headers,
                           json={"current_password": "short-one", "new_password": "password1234"})
    assert weak.status_code == 400
    changed = production.post("/api/auth/change-password", headers=headers,
                              json={"current_password": "short-one", "new_password": NEW_PASSWORD})
    assert changed.status_code == 200
    fresh = {"Authorization": f"Bearer {changed.json()['token']}"}
    assert production.get("/api/submissions", headers=fresh).status_code == 200


def test_production_refuses_to_start_without_a_real_secret_key(monkeypatch):
    from backend.app.platform.config import ConfigError, load_settings
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "too-short")
    with pytest.raises(ConfigError):
        load_settings()
    monkeypatch.delenv("SECRET_KEY")
    with pytest.raises(ConfigError):
        load_settings()
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    monkeypatch.setenv("SEED_DEMO_USERS", "true")
    assert load_settings().seed_demo_users is False             # never in production, whatever the flag says


# ── Sign-in limits ──────────────────────────────────────────────────────────

def test_repeated_failures_lock_sign_in_for_that_account_only(client, auth):
    admin = auth(ADMIN)
    for _ in range(5):
        assert _login(client, LEGAL, "guess").status_code == 401
    locked = _login(client, LEGAL, DEMO_PASSWORD)
    assert locked.status_code == 429 and "Too many" in locked.json()["detail"]
    assert _login(client, COMPLIANCE, DEMO_PASSWORD).status_code == 200       # others are unaffected

    legal_id = next(u["id"] for u in client.get("/api/auth/users", headers=admin).json()["users"]
                    if u["email"] == LEGAL)
    reset = client.post(f"/api/auth/users/{legal_id}/reset-password", headers=admin, json={"password": NEW_PASSWORD})
    assert reset.status_code == 200
    unlocked = _login(client, LEGAL, NEW_PASSWORD)
    assert unlocked.status_code == 200 and unlocked.json()["user"]["must_change_password"] is True


def test_a_success_clears_the_failure_count(client):
    for _ in range(4):
        _login(client, LEGAL, "guess")
    assert _login(client, LEGAL, DEMO_PASSWORD).status_code == 200
    for _ in range(4):
        assert _login(client, LEGAL, "guess").status_code == 401
    assert _login(client, LEGAL, DEMO_PASSWORD).status_code == 200


def test_unknown_accounts_are_limited_too(client):
    for _ in range(5):
        assert _login(client, "nobody@company.com", "guess").status_code == 401
    assert _login(client, "nobody@company.com", "guess").status_code == 429


# ── Sessions ────────────────────────────────────────────────────────────────

def test_forged_expired_and_unsigned_tokens_are_refused(client, auth):
    from backend.app.platform.config import get_settings
    me = client.get("/api/auth/me", headers=auth(COMPLIANCE)).json()
    claims = {"sub": me["id"], "email": me["email"], "role": "admin", "company": me["company"], "tv": 0}
    now = int(time.time())

    def call(token):
        return client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code

    assert call(jwt.encode({**claims, "exp": now + 600}, "some-other-secret-key-0123456789abcdef", "HS256")) == 401
    assert call(jwt.encode({**claims, "exp": now - 5}, get_settings().secret_key, "HS256")) == 401
    assert call(jwt.encode({**claims, "exp": now + 600}, None, algorithm="none")) == 401
    assert call(jwt.encode({"sub": me["id"]}, get_settings().secret_key, "HS256")) == 401      # no expiry


def test_a_role_written_into_a_token_is_ignored(client, auth):
    """The role always comes from the account, never from what the token claims."""
    from backend.app.platform.config import get_settings
    me = client.get("/api/auth/me", headers=auth(SUBMITTER)).json()
    token = jwt.encode({"sub": me["id"], "role": "admin", "tv": 0, "exp": int(time.time()) + 600},
                       get_settings().secret_key, "HS256")
    assert client.get("/api/auth/users", headers={"Authorization": f"Bearer {token}"}).status_code == 403


# ── Managing accounts ───────────────────────────────────────────────────────

def test_user_list_is_for_admins_and_never_contains_hashes(client, auth):
    for other in (COMPLIANCE, LEGAL, SUBMITTER):
        assert client.get("/api/auth/users", headers=auth(other)).status_code == 403
    users = client.get("/api/auth/users", headers=auth(ADMIN)).json()["users"]
    assert len(users) == 4
    for user in users:
        assert not {"password_hash", "salt", "token_version"} & set(user)


def test_new_accounts_are_validated(client, auth):
    admin = auth(ADMIN)
    base = {"email": "new.person@company.com", "name": "New Person", "role": "legal", "department": "",
            "password": GOOD_PASSWORD}
    for change in ({"email": "not-an-email"}, {"role": "superuser"}, {"password": "short"}, {"name": "  "}):
        assert client.post("/api/auth/users", headers=admin, json={**base, **change}).status_code == 400
    assert client.post("/api/auth/users", headers=admin, json=base).status_code == 200
    duplicate = client.post("/api/auth/users", headers=admin, json={**base, "email": "New.Person@Company.com"})
    assert duplicate.status_code == 400 and "already exists" in duplicate.json()["detail"]


def test_deactivating_an_account_ends_its_access(client, auth):
    admin = auth(ADMIN)
    legal = auth(LEGAL)
    users = {u["email"]: u["id"] for u in client.get("/api/auth/users", headers=admin).json()["users"]}

    assert client.post(f"/api/auth/users/{users[LEGAL]}/active", headers=auth(COMPLIANCE),
                       json={"active": False}).status_code == 403
    assert client.post(f"/api/auth/users/{users[ADMIN]}/active", headers=admin,
                       json={"active": False}).status_code == 400                # not yourself / the last admin
    assert client.post("/api/auth/users/no-such-user/active", headers=admin,
                       json={"active": False}).status_code == 404

    assert client.post(f"/api/auth/users/{users[LEGAL]}/active", headers=admin,
                       json={"active": False}).json() == {"ok": True}
    assert client.get("/api/auth/me", headers=legal).status_code == 401
    assert _login(client, LEGAL, DEMO_PASSWORD).status_code == 401
    listed = next(u for u in client.get("/api/auth/users", headers=admin).json()["users"] if u["email"] == LEGAL)
    assert not listed["is_active"]

    client.post(f"/api/auth/users/{users[LEGAL]}/active", headers=admin, json={"active": True})
    assert _login(client, LEGAL, DEMO_PASSWORD).status_code == 200


def test_admins_cannot_manage_accounts_of_another_organisation(client, auth):
    outsider = add_user("someone@other-bank.example", company="Other Bank")
    admin = auth(ADMIN)
    assert client.post(f"/api/auth/users/{outsider}/active", headers=admin, json={"active": False}).status_code == 404
    assert client.post(f"/api/auth/users/{outsider}/reset-password", headers=admin,
                       json={"password": NEW_PASSWORD}).status_code == 404
    assert _login(client, "someone@other-bank.example", GOOD_PASSWORD).status_code == 200


# ── Organisations are separated ─────────────────────────────────────────────

def test_another_organisation_cannot_see_or_flag_our_findings(client, auth, submit):
    sid = submit()
    finding = client.get(f"/api/submissions/{sid}", headers=auth(COMPLIANCE)).json()["findings"][0]
    add_user("reviewer@other-bank.example", role="compliance", company="Other Bank")
    outsider = _headers(client, "reviewer@other-bank.example")

    assert client.get(f"/api/submissions/{sid}", headers=outsider).status_code == 404
    assert client.get(f"/api/submissions/{sid}/docx", headers=outsider).status_code == 404
    assert client.post(f"/api/submissions/{sid}/review", headers=outsider,
                       json={"decision": "approved"}).status_code == 404
    assert client.post(f"/api/findings/{finding['id']}/false-positive", headers=outsider).status_code == 404
    assert client.get("/api/submissions", headers=outsider).json()["submissions"] == []
    still = client.get(f"/api/submissions/{sid}", headers=auth(COMPLIANCE)).json()["findings"][0]
    assert not still["is_false_positive"]


def test_review_decisions_are_limited_to_the_known_set(client, auth, submit):
    sid = submit()
    resp = client.post(f"/api/submissions/{sid}/review", headers=auth(COMPLIANCE), json={"decision": "deleted"})
    assert resp.status_code == 422


# ── Browser access ──────────────────────────────────────────────────────────

def test_only_the_listed_site_may_call_the_api_from_a_browser(client):
    def preflight(origin):
        return client.options("/api/auth/login", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type"})

    allowed = preflight("https://app.example.com")
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "https://app.example.com"
    assert "access-control-allow-credentials" not in allowed.headers
    for other in ("https://evil.vercel.app", "https://card-compliance-abc123.vercel.app", "https://example.org"):
        refused = preflight(other)
        assert "access-control-allow-origin" not in refused.headers

    plain = client.get("/", headers={"Origin": "https://evil.vercel.app"})
    assert "access-control-allow-origin" not in plain.headers
    assert plain.headers["x-content-type-options"] == "nosniff" and plain.headers["x-frame-options"] == "DENY"


# ── Uploads ─────────────────────────────────────────────────────────────────

def test_uploads_are_limited_by_size_and_checked_by_type(client, auth, monkeypatch):
    headers = auth(SUBMITTER)
    form = {"title": "Upload", "regulations": "udaap", "run_conflict": "false"}

    def upload(name, data, kind="application/octet-stream"):
        return client.post("/api/submissions", headers=headers, data=form, files={"file": (name, data, kind)})

    assert upload("notes.doc", b"\xd0\xcf\x11\xe0old word").status_code == 400
    assert "docx" in upload("notes.doc", b"\xd0\xcf\x11\xe0old word").json()["detail"]
    assert upload("fake.pdf", b"this is not a pdf").status_code == 400
    assert upload("fake.docx", b"this is not a zip").status_code == 400
    assert upload("binary.txt", b"abc\x00\x00\x00def").status_code == 400
    assert upload("empty.txt", b"").status_code == 400
    assert upload("../../etc/passwd", b"root").status_code == 400

    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    reload_settings()
    assert upload("big.txt", b"a" * (1024 * 1024 + 10)).status_code == 413
    assert upload("fits.txt", b"Earn rewards. " * 100).status_code == 200


def test_very_long_pasted_text_is_refused(client, auth, monkeypatch):
    monkeypatch.setenv("MAX_DOCUMENT_CHARS", "2000")
    reload_settings()
    resp = client.post("/api/submissions", headers=auth(SUBMITTER),
                       data={"title": "Long", "regulations": "udaap", "text": "word " * 1000})
    assert resp.status_code == 413
    assert client.post("/api/memory/documents", headers=auth(COMPLIANCE),
                       data={"source": "Long", "text": "word " * 1000}).status_code == 413


def test_unknown_regulation_ids_are_refused(client, auth):
    resp = client.post("/api/submissions", headers=auth(SUBMITTER),
                       data={"title": "T", "regulations": "udaap,made-up", "text": "Some text."})
    assert resp.status_code == 400


# ── Outbound fetches ────────────────────────────────────────────────────────

@pytest.mark.parametrize("url", [
    "http://www.consumerfinance.gov/rules/",              # not https
    "https://localhost/admin",
    "https://127.0.0.1/",
    "https://10.0.0.8/internal",
    "https://169.254.169.254/latest/meta-data/",          # cloud metadata service
    "https://[::1]/",
    "https://intranet/",
    "https://db.internal/",
    "https://user:secret@www.consumerfinance.gov/",
    "https://www.consumerfinance.gov:8443/",
    "file:///etc/passwd",
    "ftp://example.com/file",
])
def test_addresses_that_are_not_public_https_pages_are_refused(web, url):
    from backend.app.platform.http import FetchError, check_url
    with pytest.raises(FetchError) as refused:
        check_url(url)
    assert refused.value.kind == "refused"
    assert web.requested == []


def test_a_public_name_that_points_inside_is_refused(web):
    from backend.app.platform.http import FetchError, check_url, fetch
    web.dns["rebind.example.com"] = "192.168.1.20"
    web.dns["gone.example.com"] = None
    with pytest.raises(FetchError):
        check_url("https://rebind.example.com/")
    with pytest.raises(FetchError):
        check_url("https://gone.example.com/")
    with pytest.raises(FetchError):
        fetch("https://rebind.example.com/", retries=0)
    assert web.requested == []


def test_redirects_are_followed_only_to_public_pages(web):
    from backend.app.platform.http import FetchError, fetch
    web.redirect("https://www.example.com/old", "/new")
    web.set("https://www.example.com/new", page("moved here"))
    assert "moved here" in fetch("https://www.example.com/old").text()

    web.redirect("https://www.example.com/trap", "https://169.254.169.254/latest/meta-data/")
    with pytest.raises(FetchError) as refused:
        fetch("https://www.example.com/trap")
    assert refused.value.kind == "refused"
    assert "https://169.254.169.254/latest/meta-data/" not in web.requested

    web.redirect("https://www.example.com/loop", "/loop")
    with pytest.raises(FetchError):
        fetch("https://www.example.com/loop")


def test_oversized_pages_and_blocked_sites_are_reported(web):
    from backend.app.platform.http import FetchError, fetch
    web.set("https://www.example.com/huge", "x" * 5000)
    with pytest.raises(FetchError) as too_large:
        fetch("https://www.example.com/huge", max_bytes=1000)
    assert too_large.value.kind == "too_large"
    web.set("https://www.example.com/forbidden", "no", status=403)
    with pytest.raises(FetchError) as blocked:
        fetch("https://www.example.com/forbidden")
    assert blocked.value.kind == "blocked" and blocked.value.status == 403
    web.set("https://www.example.com/missing", "no", status=404)
    with pytest.raises(FetchError) as missing:
        fetch("https://www.example.com/missing")
    assert missing.value.kind == "http"


def test_the_app_cannot_be_pointed_at_internal_addresses(client, auth, web):
    headers = auth(COMPLIANCE)
    for url in ("https://169.254.169.254/latest/meta-data/", "http://www.occ.gov/", "https://localhost:8000/api"):
        loaded = client.post("/api/kb/ingest-url", headers=headers,
                             json={"url": url, "source": "Sneaky", "regulation": "udaap"})
        watched = client.post("/api/reg-monitor/watches", headers=headers,
                              json={"url": url, "name": "Sneaky", "regulation": "udaap"})
        assert loaded.status_code == 400 and watched.status_code == 400
    assert web.requested == []
    assert client.get("/api/reg-monitor/watches", headers=headers).json()["watches"] == []
