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

REPO_ROOT = Path(__file__).resolve().parent.parent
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

    @property
    def is_production(self) -> bool:
        return self.env == "production"


def load_settings() -> Settings:
    env = (os.environ.get("APP_ENV") or "development").strip().lower()
    production = env == "production"

    secret_key = (os.environ.get("SECRET_KEY") or "").strip()
    if production:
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
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def reset_settings() -> None:
    get_settings.cache_clear()
