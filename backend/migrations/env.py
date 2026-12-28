"""Alembic environment. The database address comes from the app's own settings."""
from alembic import context
from sqlalchemy import text

from backend.app.platform import schema  # noqa: F401  (registers every table)
from backend.app.platform.db import get_engine, metadata

# Two processes starting together (the API and the worker) must not migrate at once.
_MIGRATION_LOCK = 7411001


def run_migrations_online() -> None:
    engine = get_engine()
    with engine.connect() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_lock(:key)"), {"key": _MIGRATION_LOCK})
        try:
            context.configure(connection=connection, target_metadata=metadata,
                              render_as_batch=engine.dialect.name == "sqlite", compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
            connection.commit()
        finally:
            if engine.dialect.name == "postgresql":
                connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": _MIGRATION_LOCK})
                connection.commit()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported; run against a database.")
run_migrations_online()
