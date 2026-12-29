"""Database access: one engine, one set of tables, Postgres in production.

Postgres is used when DATABASE_URL is set. Without it the app runs on a SQLite
file in the data directory, which is what local development and the tests use.
Timestamps are stored in UTC and handed to the rest of the app as ISO strings.
"""
import logging
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from sqlalchemy import DateTime, MetaData, String, Text, create_engine, event
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.types import TypeDecorator

from backend.app.platform import tenancy
from backend.app.platform.config import get_settings

log = logging.getLogger("complyline.db")

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"

metadata = MetaData(naming_convention={
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
})


def _clean(value, length=None):
    if isinstance(value, str):
        if "\x00" in value:
            value = value.replace("\x00", "")     # Postgres refuses NUL characters in text
        if length and len(value) > length:
            value = value[:length]
    return value


class CleanString(TypeDecorator):
    """A short text column whose content can never make the database refuse a row:
    NUL characters are removed and a value longer than the column is cut to fit."""
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return _clean(value, self.impl.length)


class CleanText(TypeDecorator):
    """A long text column; NUL characters (which old PDF extractions contain) are removed."""
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return _clean(value)


class UTCDateTime(TypeDecorator):
    """A timestamp that is always UTC, on Postgres and on SQLite alike."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


_engine: Optional[Engine] = None
_engine_lock = threading.Lock()


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                _engine = _build_engine()
    return _engine


def _build_engine() -> Engine:
    settings = get_settings()
    if settings.is_sqlite:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        engine = create_engine(settings.database_url, connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()
        return engine
    engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=5, max_overflow=10,
                           pool_recycle=1800)
    enforce, role = settings.tenant_isolation == "on", settings.database_role

    @event.listens_for(engine, "begin")
    def _bind_transaction(connection):
        """Tell the database which organisation this transaction is for. The row-level security
        policies (migration 0004) read it, and hide every other organisation's rows from it."""
        scope = tenancy.current() if enforce else tenancy.SYSTEM
        if role:
            connection.exec_driver_sql(
                "SELECT set_config('role', %s, true), set_config('app.org_id', %s, true)", (role, scope))
        else:
            connection.exec_driver_sql("SELECT set_config('app.org_id', %s, true)", (scope,))
    return engine


def isolation_status() -> dict:
    """Whether the database itself keeps organisations apart, and if not, why."""
    settings = get_settings()
    if settings.is_sqlite:
        return {"enforced": False, "mode": "application",
                "detail": "This installation runs on a SQLite file, which has no row-level security. "
                          "Every query filters by organisation in the application."}
    if settings.tenant_isolation != "on":
        return {"enforced": False, "mode": "application", "detail": "Turned off by TENANT_ISOLATION=off."}
    with tx() as conn:
        role = conn.exec_driver_sql(
            "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user").scalar()
        tables = conn.exec_driver_sql(
            "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = current_schema() AND c.relkind = 'r' AND c.relrowsecurity AND c.relforcerowsecurity"
        ).scalar()
    if role:
        return {"enforced": False, "mode": "application", "tables": tables,
                "detail": "The database user is allowed to bypass row-level security, so the policies have no "
                          "effect. Set DATABASE_ROLE to a role without that right."}
    if not tables:
        return {"enforced": False, "mode": "application", "tables": 0,
                "detail": "No table has row-level security yet. It is added by database migration 0004."}
    return {"enforced": True, "mode": "database", "tables": tables,
            "detail": f"Row-level security is on for {tables} tables. A transaction bound to one "
                      "organisation cannot read or change another organisation's rows."}


def reset_engine() -> None:
    """Drop the cached engine (the tests point each run at a fresh database)."""
    global _engine
    with _engine_lock:
        if _engine is not None:
            _engine.dispose()
        _engine = None


@contextmanager
def tx() -> Iterator[Connection]:
    """One transaction: committed when the block ends, rolled back on an error."""
    with get_engine().begin() as conn:
        yield conn


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def as_dict(row) -> Optional[dict]:
    return None if row is None else {key: _plain(value) for key, value in row._mapping.items()}


def all_rows(result) -> list:
    return [as_dict(row) for row in result]


def one_row(result) -> Optional[dict]:
    return as_dict(result.first())


def wait_until_reachable(timeout_seconds: Optional[int] = None) -> None:
    """Wait for the database to accept connections (it may still be starting when we do)."""
    if timeout_seconds is None:
        timeout_seconds = get_settings().database_wait_seconds
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            with get_engine().connect() as conn:
                conn.exec_driver_sql("SELECT 1")
            return
        except OperationalError:
            if time.monotonic() >= deadline:
                raise
            log.warning("the database is not reachable yet, trying again")
            time.sleep(3)


def migrate() -> None:
    """Bring the database schema up to date. Safe to call from several processes at once."""
    from alembic import command
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    wait_until_reachable()

    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    with get_engine().connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
    known = {revision.revision for revision in ScriptDirectory.from_config(config).walk_revisions()}
    if current is not None and current not in known:
        # This is an older version started against a database a newer one has upgraded (a rollback).
        # Newer versions only add to the schema, so run on it as it is rather than refuse to start.
        logging.getLogger("complyline.db").warning(
            "The database is at revision %s, which this version does not know. It was upgraded by a newer "
            "version; starting without changing it.", current)
        return
    command.upgrade(config, "head")
