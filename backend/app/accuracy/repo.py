"""Storage for runs of the accuracy check."""
from typing import Optional

from sqlalchemy import insert, select, update

from backend.app.platform.db import all_rows, new_id, now, one_row, tx
from backend.app.platform.schema import accuracy_runs, users

_RUN = (select(accuracy_runs, users.c.name.label("started_by_name"))
        .join(users, users.c.id == accuracy_runs.c.started_by, isouter=True))


def create(org_id: str, user_id: str, set_version: str, model: str, library_loaded: bool) -> str:
    run_id = new_id()
    with tx() as conn:
        conn.execute(insert(accuracy_runs).values(
            id=run_id, org_id=org_id, started_by=user_id, status="running", set_version=set_version, model=model,
            library_loaded=library_loaded, started_at=now(), results=[]))
    return run_id


def get(run_id: str, org_id: str) -> Optional[dict]:
    with tx() as conn:
        return one_row(conn.execute(_RUN.where(accuracy_runs.c.id == run_id, accuracy_runs.c.org_id == org_id)))


def list_for(org_id: str, limit: int = 20) -> list:
    with tx() as conn:
        return all_rows(conn.execute(
            _RUN.where(accuracy_runs.c.org_id == org_id).order_by(accuracy_runs.c.started_at.desc()).limit(limit)))


def running(org_id: str) -> Optional[dict]:
    with tx() as conn:
        return one_row(conn.execute(
            _RUN.where(accuracy_runs.c.org_id == org_id, accuracy_runs.c.status == "running")
            .order_by(accuracy_runs.c.started_at.desc()).limit(1)))


def latest_finished(org_id: str) -> Optional[dict]:
    with tx() as conn:
        return one_row(conn.execute(
            _RUN.where(accuracy_runs.c.org_id == org_id, accuracy_runs.c.status == "done")
            .order_by(accuracy_runs.c.started_at.desc()).limit(1)))


def save(run_id: str, org_id: str, **values) -> None:
    with tx() as conn:
        conn.execute(update(accuracy_runs).where(accuracy_runs.c.id == run_id, accuracy_runs.c.org_id == org_id)
                     .values(**values))
