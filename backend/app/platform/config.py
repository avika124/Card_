"""Runtime settings, read once from the environment and validated.

Everything configurable lives here so no other module reads os.environ for
behaviour. Tests change the environment and call reset_settings().
"""
from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

log = logging.getLogger("complyline.settings")

REPO_ROOT = Path(__file__).resolve().parents[3]
MIN_SECRET_KEY_LENGTH = 32


class ConfigError(RuntimeError):
    """The service is misconfigured and must not start."""


def _flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _number(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        raise ConfigError(f"{name} must be a whole number, got {raw!r}") from None


@dataclass(frozen=True)
class Settings:
    env: str
    secret_key: str
    frontend_origins: tuple[str, ...]
    frontend_origin_regex: Optional[str]
    session_ttl_hours: int
    seed_demo_users: bool
    admin_email: str
    admin_password: str
    admin_name: str
    admin_company: str
    login_max_failures: int
    login_window_minutes: int
    max_upload_mb: int
    max_request_mb: int
    max_document_chars: int
    enable_api_docs: bool
    data_dir: Path
    database_url: str
    anthropic_api_key: str
    model: str
    max_tokens: int
    llm_timeout_seconds: int
    embedded_worker: str            # auto | on | off
    daily_jobs_utc_hour: int
    worker_concurrency: int         # how many background jobs run at the same time
    database_wait_seconds: int      # how long start-up waits for the database to accept connections
    log_format: str                 # json | text
    log_level: str
    app_base_url: str
    public_api_url: str             # where browsers reach this API; single sign-on returns here
    tenant_isolation: str           # on | off: whether transactions are bound to one organisation in the database
    second_person_review: bool      # a reviewer cannot decide a document they submitted themselves
    client_ip_header: str           # optional: a header the hosting edge overwrites with the caller's address
    database_role: str              # optional Postgres role to act as, when the connecting user bypasses row security
    sso_allow_insecure_issuer: bool # development only: an identity provider on http://localhost
    slack_webhook_url: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    from_email: str

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def legacy_sqlite_path(self) -> Path:
        """The single-file database written by the previous version of the app."""
        return self.data_dir / "compliance.db"

    @property
    def is_production(self) -> bool:
        return self.env == "production"


def load_settings() -> Settings:
    env = (os.environ.get("APP_ENV") or "development").strip().lower()
    production = env == "production"

    secret_key = (os.environ.get("SECRET_KEY") or "").strip()
    if (os.environ.get("SERVICE_ROLE") or "").strip().lower() == "worker" and not secret_key:
        # The worker never signs or reads a session, so it is not given the key.
        secret_key = secrets.token_hex(32)
    elif production:
        if len(secret_key) < MIN_SECRET_KEY_LENGTH:
            raise ConfigError(
                f"SECRET_KEY must be set to at least {MIN_SECRET_KEY_LENGTH} random characters in production. "
                'Generate one with: python -c "import secrets; print(secrets.token_hex(32))"'
            )
    elif not secret_key:
        secret_key = secrets.token_hex(32)
        log.warning("SECRET_KEY is not set: using a temporary key, so sessions end when the server restarts")

    origins = tuple(o.strip().rstrip("/") for o in
                    os.environ.get("FRONTEND_ORIGIN", "http://localhost:5173").split(",") if o.strip())
    if production and any(o == "*" for o in origins):
        raise ConfigError("FRONTEND_ORIGIN must list exact sites in production, not '*'")

    admin_email = (os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    admin_password = os.environ.get("ADMIN_PASSWORD") or ""
    if bool(admin_email) != bool(admin_password):
        log.warning("ADMIN_EMAIL and ADMIN_PASSWORD must be set together: ignoring the one that is set")
        admin_email, admin_password = "", ""

    data_dir = Path(os.environ["DATA_DIR"]) if os.environ.get("DATA_DIR") else REPO_ROOT / "data"
    database_url = _database_url(os.environ.get("DATABASE_URL", ""), data_dir)
    embedded_worker = (os.environ.get("EMBEDDED_WORKER") or "auto").strip().lower()
    if embedded_worker not in ("auto", "on", "off"):
        raise ConfigError("EMBEDDED_WORKER must be auto, on or off")
    smtp_user = (os.environ.get("SMTP_USER") or "").strip()
    tenant_isolation = (os.environ.get("TENANT_ISOLATION") or "on").strip().lower()
    if tenant_isolation not in ("on", "off"):
        raise ConfigError("TENANT_ISOLATION must be on or off")
    database_role = (os.environ.get("DATABASE_ROLE") or "").strip()
    if database_role and not database_role.replace("_", "").isalnum():
        raise ConfigError("DATABASE_ROLE must be a plain role name (letters, digits and underscores)")
    # Render sets RENDER_EXTERNAL_URL for a web service; PUBLIC_API_URL overrides it anywhere else.
    public_api_url = (os.environ.get("PUBLIC_API_URL") or os.environ.get("RENDER_EXTERNAL_URL")
                      or "http://localhost:8000").strip().rstrip("/")

    return Settings(
        env=env,
        secret_key=secret_key,
        frontend_origins=origins,
        frontend_origin_regex=(os.environ.get("FRONTEND_ORIGIN_REGEX") or "").strip() or None,
        session_ttl_hours=_number("SESSION_TTL_HOURS", 12),
        seed_demo_users=_flag("SEED_DEMO_USERS", default=False) and not production,
        admin_email=admin_email,
        admin_password=admin_password,
        admin_name=(os.environ.get("ADMIN_NAME") or "Administrator").strip(),
        admin_company=(os.environ.get("ADMIN_COMPANY") or "").strip(),
        login_max_failures=_number("LOGIN_MAX_FAILURES", 5),
        login_window_minutes=_number("LOGIN_WINDOW_MINUTES", 15),
        max_upload_mb=_number("MAX_UPLOAD_MB", 10),
        max_request_mb=_number("MAX_REQUEST_MB", 25),
        max_document_chars=_number("MAX_DOCUMENT_CHARS", 400_000, minimum=1000),
        enable_api_docs=_flag("ENABLE_API_DOCS", default=not production),
        data_dir=data_dir,
        database_url=database_url,
        anthropic_api_key=(os.environ.get("ANTHROPIC_API_KEY") or "").strip(),
        model=(os.environ.get("MODEL") or "claude-sonnet-4-6").strip(),
        max_tokens=_number("MAX_TOKENS", 16000, minimum=256),
        llm_timeout_seconds=_number("LLM_TIMEOUT_SECONDS", 300, minimum=10),
        embedded_worker=embedded_worker,
        daily_jobs_utc_hour=min(23, _number("DAILY_JOBS_UTC_HOUR", 10, minimum=0)),
        worker_concurrency=min(16, _number("WORKER_CONCURRENCY", 4, minimum=1)),
        database_wait_seconds=_number("DATABASE_WAIT_SECONDS", 90, minimum=0),
        log_format=(os.environ.get("LOG_FORMAT") or ("json" if production else "text")).strip().lower(),
        log_level=(os.environ.get("LOG_LEVEL") or "INFO").strip().upper(),
        app_base_url=(os.environ.get("APP_BASE_URL") or (origins[0] if origins else "http://localhost:5173")).rstrip("/"),
        public_api_url=public_api_url,
        tenant_isolation=tenant_isolation,
        second_person_review=_flag("SECOND_PERSON_REVIEW", default=False),
        client_ip_header=(os.environ.get("CLIENT_IP_HEADER") or "").strip().lower()[:64],
        database_role=database_role,
        sso_allow_insecure_issuer=_flag("SSO_ALLOW_INSECURE_ISSUER", default=False) and not production,
        slack_webhook_url=(os.environ.get("SLACK_WEBHOOK_URL") or "").strip(),
        smtp_host=(os.environ.get("SMTP_HOST") or "").strip(),
        smtp_port=_number("SMTP_PORT", 587),
        smtp_user=smtp_user,
        smtp_password=os.environ.get("SMTP_PASSWORD") or "",
        from_email=(os.environ.get("FROM_EMAIL") or smtp_user or "compliance@localhost").strip(),
    )


def _database_url(raw: str, data_dir: Path) -> str:
    """Postgres when DATABASE_URL is set, otherwise a SQLite file in the data directory."""
    raw = raw.strip()
    if not raw:
        return f"sqlite:///{data_dir / 'complyline.db'}"
    for prefix in ("postgres://", "postgresql://"):
        if raw.startswith(prefix):
            return "postgresql+psycopg://" + raw[len(prefix):]
    if raw.startswith(("postgresql+psycopg://", "sqlite:")):
        return raw
    raise ConfigError("DATABASE_URL must be a postgresql:// or sqlite:/// address")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def reset_settings() -> None:
    get_settings.cache_clear()
