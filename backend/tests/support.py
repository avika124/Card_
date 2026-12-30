"""Shared test plumbing (imported by conftest.py and by the tests).

The tests drive the real HTTP API. Everything that depends on how the backend
is built lives in this file, so the tests themselves stay the same when the
internals are reorganised:

  * make_app / reset_state / drain_jobs  - the seams to the application
  * FakeLLM                              - stands in for the Anthropic client
  * FakeWeb                              - stands in for outbound HTTP
"""
import json
import os
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

_DATA_DIR = os.environ.get("COMPLYLINE_TEST_DATA_DIR") or tempfile.mkdtemp(prefix="complyline-test-")
os.environ["COMPLYLINE_TEST_DATA_DIR"] = _DATA_DIR
os.environ["DATA_DIR"] = _DATA_DIR
os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-long-enough-0123456789")
os.environ["ANTHROPIC_API_KEY"] = "test-key"
os.environ["MAX_TOKENS"] = "2000"
os.environ["FRONTEND_ORIGIN"] = "https://app.example.com"
os.environ["SEED_DEMO_USERS"] = "true"
os.environ["EMBEDDED_WORKER"] = "off"          # the tests run queued jobs themselves (drain_jobs)
os.environ["LOG_FORMAT"] = "text"
os.environ["DATABASE_WAIT_SECONDS"] = "0"     # a database that is not there should fail the test at once
# Set TEST_DATABASE_URL to run the suite against Postgres; otherwise a SQLite file is used.
if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
else:
    os.environ.pop("DATABASE_URL", None)
for _name in ("APP_ENV", "ADMIN_EMAIL", "ADMIN_PASSWORD", "ADMIN_COMPANY", "FRONTEND_ORIGIN_REGEX"):
    os.environ.pop(_name, None)
for _name in ("SLACK_WEBHOOK_URL", "SMTP_HOST", "SMTP_USER"):
    os.environ.pop(_name, None)

DEMO_PASSWORD = "password123"
GOOD_PASSWORD = "correct horse battery staple"
ADMIN = "admin@company.com"
COMPLIANCE = "compliance@company.com"
LEGAL = "legal@company.com"
SUBMITTER = "marketing@company.com"


# ── Seams to the application ────────────────────────────────────────────────

def make_app():
    from backend.app.main import create_app
    return create_app()


_APP_ROLE = "complyline_app_test"
_role_ready = False


def _act_as_an_ordinary_role():
    """Row-level security does not apply to a superuser, and the database user in CI is one.
    Make the app act as an ordinary role that owns the tables, so the suite runs with the
    policies in force, as it does in production."""
    global _role_ready
    if _role_ready or not os.environ.get("DATABASE_URL", "").startswith("postgres"):
        return
    _role_ready = True
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        if not conn.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user").fetchone()[0]:
            return                                  # already an ordinary user: nothing to arrange
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (_APP_ROLE,)).fetchone():
            conn.execute(f"CREATE ROLE {_APP_ROLE} NOLOGIN NOSUPERUSER NOBYPASSRLS")
        foreign = conn.execute("SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tableowner <> %s",
                               (_APP_ROLE,)).fetchone()[0]
        if foreign:
            conn.execute("DROP SCHEMA public CASCADE")
            conn.execute("CREATE SCHEMA public")
        conn.execute(f"ALTER SCHEMA public OWNER TO {_APP_ROLE}")
    os.environ["DATABASE_ROLE"] = _APP_ROLE


def reset_state():
    """Empty every store so each test starts from a fresh install."""
    from sqlalchemy import inspect, text

    from backend.app.platform import db
    _act_as_an_ordinary_role()
    from backend.app.platform.config import get_settings, reset_settings
    reset_settings()
    db.reset_engine()
    for child in Path(_DATA_DIR).iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    if not get_settings().is_sqlite:
        # A shared Postgres database: empty every table instead of deleting a file.
        engine = db.get_engine()
        names = [name for name in inspect(engine).get_table_names() if name != "alembic_version"]
        if names:
            with engine.begin() as conn:
                conn.execute(text("TRUNCATE TABLE " + ", ".join(f'"{name}"' for name in names) + " CASCADE"))


def prepare_database():
    """A fresh, empty database with the current schema (for tests that do not start the API)."""
    from backend.app.platform import db
    reset_state()
    db.migrate()


def reload_settings():
    """Call after changing environment variables in a test."""
    from backend.app.platform import db
    from backend.app.platform.config import reset_settings
    reset_settings()
    db.reset_engine()


def add_user(email, role="compliance", company="Acme Financial", password=GOOD_PASSWORD, legacy_hash=False):
    """Create an account directly in the store (other organisations, old-style hashes)."""
    import hashlib

    from sqlalchemy import update

    from backend.app.identity.repo import create_user, get_or_create_org
    from backend.app.platform.db import tx
    from backend.app.platform.schema import users
    uid = create_user(email, email.split("@")[0], role, get_or_create_org(company), "", password)
    if legacy_hash:
        salt = "0123456789abcdef"
        digest = hashlib.sha256(f"{salt}{password}".encode()).hexdigest()
        with tx() as conn:
            conn.execute(update(users).where(users.c.id == uid).values(password_hash=digest, salt=salt))
    return uid


def stored_password_hash(email):
    from backend.app.identity.repo import get_user_by_email
    return get_user_by_email(email)["password_hash"]


def drain_jobs():
    """Run queued background work to completion, in this thread."""
    from backend.app import registry  # noqa: F401
    from backend.app.platform import jobs
    return jobs.run_pending()


# ── Fakes ───────────────────────────────────────────────────────────────────

COMPLIANCE_REPLY = {
    "overall_risk": "high",
    "summary": "The headline omits the APR.",
    "rag_enhanced": True,
    "findings": [
        {"regulation": "UDAAP", "severity": "low", "issue": "Vague claim", "detail": "d1",
         "regulatory_citation": "12 USC 5531", "excerpt": "best card", "recommendation": "r1"},
        {"regulation": "TILA / Reg Z / CARD Act", "severity": "high", "issue": "APR missing",
         "detail": "d2", "regulatory_citation": "12 CFR 1026.16(b)", "excerpt": "0% intro",
         "recommendation": "r2", "suggested_wording": "0% intro APR for 12 months, then [standard purchase APR]"},
        {"regulation": "UDAAP", "severity": "medium", "issue": "Fine print", "detail": "d3",
         "regulatory_citation": "12 USC 5536", "excerpt": "terms apply", "recommendation": "r3"},
    ],
}

CONFLICT_REPLY = {
    "has_conflicts": True,
    "conflict_risk": "medium",
    "summary": "The fee differs from the prior agreement.",
    "conflicts": [
        {"severity": "medium", "category": "rate_fee", "title": "Annual fee differs",
         "new_document_says": "$0 annual fee", "prior_communication_says": "$95 annual fee",
         "prior_source": "agreement-2025", "explanation": "e", "recommendation": "r"},
    ],
    "consistent_items": ["Rewards rate matches"],
}


class FakeLLM:
    """Replaces anthropic.Anthropic. Replies with JSON chosen by the prompt."""

    def __init__(self):
        self.compliance = COMPLIANCE_REPLY
        self.conflict = CONFLICT_REPLY
        self.raw = None            # send this exact text instead of JSON
        self.error = None          # raise this instead of replying
        self.stop_reason = "end_turn"
        self.calls = []

    def client_factory(self, *args, **kwargs):
        return SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        system = kwargs.get("system") or ""
        if not isinstance(system, str):
            system = " ".join(block.get("text", "") for block in system)
        is_conflict = "PRIOR communications" in system
        # `compliance` may be a function of the request, for tests that need a different reply per document.
        compliance = self.compliance(kwargs) if callable(self.compliance) else self.compliance
        text = self.raw if self.raw is not None else json.dumps(self.conflict if is_conflict else compliance)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)],
            stop_reason=self.stop_reason,
            model=kwargs.get("model", "test-model"),
            usage=SimpleNamespace(input_tokens=1200, output_tokens=340,
                                  cache_read_input_tokens=0, cache_creation_input_tokens=0),
        )

    @property
    def kinds(self):
        out = []
        for call in self.calls:
            system = call.get("system") or ""
            if not isinstance(system, str):
                system = " ".join(block.get("text", "") for block in system)
            out.append("conflict" if "PRIOR communications" in system else "compliance")
        return out


class FakeWeb:
    """Replaces outbound HTTP. Pages are registered per URL; anything else fails."""

    def __init__(self):
        self.pages = {}
        self.requested = []
        self.handlers = {}
        self.dns = {}              # host name -> IP address; anything else resolves to a public address

    def resolve(self, host, *args, **kwargs):
        import socket
        if host in ("localhost", "127.0.0.1", "::1") and host not in self.dns:
            # The test database lives on this machine; tests that probe loopback set self.dns.
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", args[0] if args else 0))]
        address = self.dns.get(host, "93.184.216.34")
        if address is None:
            raise socket.gaierror(f"no such host: {host}")
        family = socket.AF_INET6 if ":" in address else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (address, 443))]

    def redirect(self, url, target):
        self.pages[url] = (None, 302, None, target)

    def set(self, url, html=None, status=200, error=None):
        self.pages[url] = (html, status, error, None)

    def handle(self, url, handler):
        """Answer requests to `url` with handler(method, kwargs) -> (status, body)."""
        self.handlers[url] = handler

    def request(self, method, url, **kwargs):
        import requests
        self.requested.append(url)
        if url in self.handlers:
            status, body = self.handlers[url](method, kwargs)
            resp = requests.models.Response()
            resp.status_code, resp.url = status, url
            resp._content = body if isinstance(body, bytes) else json.dumps(body).encode()
            resp._content_consumed = True
            resp.headers["Content-Type"] = "application/json"
            return resp
        if url not in self.pages:
            raise requests.exceptions.ConnectionError(f"no fake page registered for {url}")
        html, status, error, location = self.pages[url]
        if error:
            raise error
        resp = requests.models.Response()
        resp.status_code = status
        resp.url = url
        resp._content = html if isinstance(html, bytes) else (html or "").encode("utf-8")
        resp._content_consumed = True
        if location:
            resp.headers["Location"] = location
        resp.headers["Content-Type"] = "text/html; charset=utf-8"
        resp.encoding = "utf-8"
        return resp


def page(body_text: str) -> str:
    return (f"<html><head><title>t</title><script>var x=1</script></head><body><nav>menu</nav>"
            f"<main>{body_text}</main><footer>footer</footer></body></html>")
