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
    return create_engine(settings.database_url, pool_pre_ping=True, pool_size=5, max_overflow=10,
                         pool_recycle=1800)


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

    wait_until_reachable()

    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    command.upgrade(config, "head")
