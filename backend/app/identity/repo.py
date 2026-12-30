"""Organisations, user accounts and sign-in attempts."""
import hmac
import logging
from datetime import timedelta
from typing import Optional

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from backend.app.platform.config import get_settings
from backend.app.platform.db import all_rows, new_id, now, one_row, tx
from backend.app.platform.schema import app_meta, login_attempts, organisations, users
from backend.app.platform.security import hash_password, verify_password

log = logging.getLogger("complyline.identity")

ROLES = ("submitter", "compliance", "legal", "admin")
REVIEWER_ROLES = ("compliance", "legal", "admin")
DEMO_PASSWORD = "password123"  # noqa: S105 (local demo accounts only; must be changed at first sign-in)

# A user as the rest of the app sees it: the account plus its organisation's name.
_USER = select(users, organisations.c.name.label("company")).join(
    organisations, organisations.c.id == users.c.org_id)


class EmailTaken(Exception):
    pass


# ── Organisations ───────────────────────────────────────────────────────────

def get_or_create_org(name: str, conn=None) -> str:
    def work(connection):
        found = connection.execute(select(organisations.c.id).where(organisations.c.name == name)).scalar()
        if found:
            return found
        org_id = new_id()
        connection.execute(insert(organisations).values(id=org_id, name=name, created_at=now()))
        return org_id
    if conn is not None:
        return work(conn)
    with tx() as connection:
        return work(connection)


def list_orgs() -> list:
    with tx() as conn:
        return all_rows(conn.execute(select(organisations).order_by(organisations.c.name)))


# ── Users ───────────────────────────────────────────────────────────────────

def get_user_by_email(email: str) -> Optional[dict]:
    with tx() as conn:
        return one_row(conn.execute(_USER.where(users.c.email == email.strip().lower())))


def get_user(user_id: str) -> Optional[dict]:
    with tx() as conn:
        return one_row(conn.execute(_USER.where(users.c.id == user_id)))


def get_users(org_id: str) -> list:
    with tx() as conn:
        return all_rows(conn.execute(_USER.where(users.c.org_id == org_id).order_by(users.c.name)))


def create_user(email: str, name: str, role: str, org_id: str, department: str, password: str,
                must_change: bool = False, conn=None) -> str:
    email = email.strip().lower()
    values = dict(id=new_id(), org_id=org_id, email=email, name=name, role=role, department=department,
                  password_hash=hash_password(password), salt="", created_at=now(), is_active=True,
                  must_change_password=must_change, token_version=0)

    def work(connection):
        if connection.execute(select(users.c.id).where(users.c.email == email)).first() is not None:
            raise EmailTaken(email)
        try:
            connection.execute(insert(users).values(**values))
        except IntegrityError:
            # The address belongs to an account this organisation cannot see (another organisation's).
            raise EmailTaken(email) from None
    if conn is not None:
        work(conn)
    else:
        with tx() as connection:
            work(connection)
    return values["id"]


def create_sso_user(email: str, name: str, role: str, org_id: str, subject: str) -> str:
    """An account that only the organisation's identity provider can open: it has no password."""
    user_id = new_id()
    try:
        with tx() as conn:
            conn.execute(insert(users).values(
                id=user_id, org_id=org_id, email=email.strip().lower(), name=name, role=role, department="",
                password_hash="", salt="", created_at=now(), is_active=True, must_change_password=False,
                token_version=0, auth_method="sso", sso_subject=subject))
    except IntegrityError:
        raise EmailTaken(email) from None
    return user_id


def link_sso_subject(user_id: str, subject: str) -> None:
    with tx() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(sso_subject=subject))


def unlink_sso(user_id: str) -> None:
    """Forget which identity at the provider this account is tied to. The next company sign-in ties it again."""
    with tx() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(
            sso_subject="", token_version=users.c.token_version + 1))


def end_sessions(user_id: str) -> None:
    with tx() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(token_version=users.c.token_version + 1))


def get_user_by_sso_subject(org_id: str, subject: str) -> Optional[dict]:
    with tx() as conn:
        return one_row(conn.execute(_USER.where(users.c.org_id == org_id, users.c.sso_subject == subject)))


def record_login(user_id: str) -> None:
    with tx() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(last_login=now()))


def set_password(user_id: str, password: str, must_change: bool = False, end_sessions: bool = True) -> None:
    """Store a new Argon2 hash. Ending sessions makes every token issued before now invalid."""
    with tx() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(
            password_hash=hash_password(password), salt="", must_change_password=must_change,
            token_version=users.c.token_version + (1 if end_sessions else 0)))


def require_password_change(user_id: str) -> None:
    with tx() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(must_change_password=True))


def set_user_active(user_id: str, active: bool) -> None:
    with tx() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(
            is_active=active, token_version=users.c.token_version + 1))


def count_active_admins(org_id: str) -> int:
    with tx() as conn:
        return conn.execute(select(func.count()).select_from(users).where(
            users.c.org_id == org_id, users.c.role == "admin", users.c.is_active.is_(True))).scalar()


# ── Sign-in attempts (rate limiting) ────────────────────────────────────────

def record_login_attempt(email: str, ip: str, succeeded: bool) -> None:
    with tx() as conn:
        conn.execute(insert(login_attempts).values(
            email=email.strip().lower()[:320], ip_address=(ip or "")[:64], succeeded=succeeded, attempted_at=now()))
        conn.execute(delete(login_attempts).where(login_attempts.c.attempted_at < now() - timedelta(days=30)))


def recent_failed_logins(window_minutes: int, email: Optional[str] = None, ip: Optional[str] = None) -> int:
    """Failed sign-ins inside the window. For an email, only failures since its last success count."""
    since = now() - timedelta(minutes=window_minutes)
    failed = select(func.count()).select_from(login_attempts).where(login_attempts.c.succeeded.is_(False))
    with tx() as conn:
        if email is not None:
            email = email.strip().lower()
            last_ok = conn.execute(select(func.max(login_attempts.c.attempted_at)).where(
                login_attempts.c.email == email, login_attempts.c.succeeded.is_(True))).scalar()
            if last_ok is not None and last_ok > since:
                since = last_ok
            return conn.execute(failed.where(
                login_attempts.c.email == email, login_attempts.c.attempted_at > since)).scalar()
        return conn.execute(failed.where(
            login_attempts.c.ip_address == (ip or ""), login_attempts.c.attempted_at > since)).scalar()


def clear_failed_logins(email: str) -> None:
    with tx() as conn:
        conn.execute(delete(login_attempts).where(
            login_attempts.c.email == email.strip().lower(), login_attempts.c.succeeded.is_(False)))


# ── First accounts ──────────────────────────────────────────────────────────

_DEMO_USERS = (
    ("admin@company.com", "Admin User", "admin"),
    ("compliance@company.com", "Compliance Officer", "compliance"),
    ("legal@company.com", "Legal Counsel", "legal"),
    ("marketing@company.com", "Marketing Manager", "submitter"),
)


def bootstrap_users() -> None:
    """Production never creates accounts with a known password: demo users are only
    seeded when SEED_DEMO_USERS is on outside production, and the first real
    administrator comes from ADMIN_EMAIL / ADMIN_PASSWORD."""
    settings = get_settings()
    with tx() as conn:
        count = conn.execute(select(func.count()).select_from(users)).scalar()
        if count == 0 and settings.seed_demo_users:
            org_id = get_or_create_org("Acme Financial", conn)
            for email, name, role in _DEMO_USERS:
                create_user(email, name, role, org_id, role.title(), DEMO_PASSWORD, conn=conn)
            log.warning("seeded demo accounts with a well-known password (SEED_DEMO_USERS is on)")
    if settings.admin_email:
        _ensure_admin(settings)
    elif count == 0 and not settings.seed_demo_users:
        log.warning("no user accounts exist: set ADMIN_EMAIL and ADMIN_PASSWORD to create the first administrator")


_ADMIN_MARKER = "configured_admin"


def _ensure_admin(settings) -> None:
    """Create the configured administrator, or restore access to it.

    The configured password is applied when ADMIN_EMAIL / ADMIN_PASSWORD are first
    set and whenever they are changed, not on every start: an administrator who
    then chooses their own password keeps it. To regain access when every
    administrator is locked out, set a new ADMIN_PASSWORD and restart.
    """
    fingerprint = hmac.new(settings.secret_key.encode(),
                           f"{settings.admin_email}\n{settings.admin_password}".encode(), "sha256").hexdigest()
    with tx() as conn:
        applied = conn.execute(select(app_meta.c.value).where(app_meta.c.key == _ADMIN_MARKER)).scalar()

        def remember():
            conn.execute(delete(app_meta).where(app_meta.c.key == _ADMIN_MARKER))
            conn.execute(insert(app_meta).values(key=_ADMIN_MARKER, value=fingerprint, updated_at=now()))

        row = conn.execute(select(users).where(users.c.email == settings.admin_email)).first()
        if row is not None:
            if applied == fingerprint:
                return
            matches, _ = verify_password(settings.admin_password, row.password_hash, row.salt)
            if not (matches and row.is_active and row.role == "admin"):
                conn.execute(update(users).where(users.c.id == row.id).values(
                    password_hash=hash_password(settings.admin_password), salt="", role="admin", is_active=True,
                    must_change_password=False, token_version=users.c.token_version + 1))
                log.warning("administrator %s was restored from ADMIN_EMAIL / ADMIN_PASSWORD", settings.admin_email)
            remember()
            return
        remember()
        company = settings.admin_company
        if not company:
            largest = conn.execute(
                select(organisations.c.name, func.count(users.c.id).label("n"))
                .join(users, users.c.org_id == organisations.c.id)
                .group_by(organisations.c.name).order_by(func.count(users.c.id).desc())).first()
            company = largest.name if largest else "Default"
        org_id = get_or_create_org(company, conn)
        create_user(settings.admin_email, settings.admin_name, "admin", org_id, "Admin",
                    settings.admin_password, conn=conn)
        log.warning("created administrator %s from ADMIN_EMAIL / ADMIN_PASSWORD", settings.admin_email)
