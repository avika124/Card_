"""Background jobs, kept in the database so nothing is lost when a process restarts.

  enqueue(...)    add a job (optionally one-at-a-time per dedupe key)
  Worker          claims jobs and runs their handlers; also fires the schedules
  run_pending()   run everything that is waiting, in this thread (tests, one-off scripts)

A handler is a function taking the job's payload. If it raises, the job is retried
with a growing delay until its attempts run out; PermanentJobError skips the retries.
A job whose worker died is put back in the queue once that worker stops reporting in.
"""
import logging
import os
import socket
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Optional

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError, OperationalError

from backend.app.platform import tenancy
from backend.app.platform.config import get_settings
from backend.app.platform.db import all_rows, get_engine, new_id, now, one_row, tx
from backend.app.platform.schema import jobs, schedules, worker_heartbeats

log = logging.getLogger("complyline.jobs")

ACTIVE = ("queued", "running")
HEARTBEAT_SECONDS = 15
WORKER_DEAD_AFTER_SECONDS = 90
KEEP_FINISHED_DAYS = 30


class PermanentJobError(Exception):
    """Retrying cannot help (bad input, a refused request): fail the job now."""


@dataclass
class Handler:
    run: Callable[[dict], Optional[dict]]
    max_attempts: int
    timeout_seconds: int
    on_give_up: Optional[Callable[[dict, str], None]]


HANDLERS: dict = {}


def register(kind: str, *, max_attempts: int = 3, timeout_seconds: int = 900,
             on_give_up: Optional[Callable[[dict, str], None]] = None):
    def decorator(function):
        HANDLERS[kind] = Handler(function, max_attempts, timeout_seconds, on_give_up)
        return function
    return decorator


# ── Adding and inspecting jobs ──────────────────────────────────────────────

def enqueue(kind: str, payload: Optional[dict] = None, *, org_id: Optional[str] = None,
            dedupe_key: Optional[str] = None, delay_seconds: int = 0) -> tuple:
    """Add a job. Returns (job_id, created); created is False when a job with the
    same dedupe key is already waiting or running."""
    handler = HANDLERS.get(kind)
    values = dict(
        id=new_id(), org_id=org_id, kind=kind, payload=payload or {}, status="queued", dedupe_key=dedupe_key,
        attempts=0, max_attempts=handler.max_attempts if handler else 3,
        timeout_seconds=handler.timeout_seconds if handler else 900,
        run_after=now() + timedelta(seconds=delay_seconds), created_at=now(), last_error="")
    try:
        with tx() as conn:
            conn.execute(insert(jobs).values(**values))
        return values["id"], True
    except IntegrityError:
        if not dedupe_key:
            raise
        with tx() as conn:
            existing = conn.execute(select(jobs.c.id).where(
                jobs.c.dedupe_key == dedupe_key, jobs.c.status.in_(ACTIVE))).scalar()
        return existing, False


def is_active(dedupe_key: str) -> bool:
    with tx() as conn:
        return conn.execute(select(jobs.c.id).where(
            jobs.c.dedupe_key == dedupe_key, jobs.c.status.in_(ACTIVE)).limit(1)).first() is not None


def get_job(job_id: str) -> Optional[dict]:
    with tx() as conn:
        return one_row(conn.execute(select(jobs).where(jobs.c.id == job_id)))


def list_jobs(status: Optional[str] = None, limit: int = 100) -> list:
    query = select(jobs).order_by(jobs.c.created_at.desc()).limit(max(1, min(limit, 500)))
    if status:
        query = query.where(jobs.c.status == status)
    with tx() as conn:
        return all_rows(conn.execute(query))


def queue_depth() -> dict:
    with tx() as conn:
        rows = conn.execute(select(jobs.c.status, jobs.c.id).where(jobs.c.status.in_(ACTIVE))).all()
    counts = {"queued": 0, "running": 0}
    for status, _ in rows:
        counts[status] += 1
    return counts


# ── Running jobs ────────────────────────────────────────────────────────────

def claim(worker_id: str) -> Optional[dict]:
    """Take the oldest job that is due. Two workers can never take the same one."""
    with tx() as conn:
        candidate = (select(jobs.c.id).where(jobs.c.status == "queued", jobs.c.run_after <= now())
                     .order_by(jobs.c.run_after, jobs.c.created_at).limit(1))
        if get_engine().dialect.name == "postgresql":
            candidate = candidate.with_for_update(skip_locked=True)
        job_id = conn.execute(candidate).scalar()
        if not job_id:
            return None
        taken = conn.execute(
            update(jobs).where(jobs.c.id == job_id, jobs.c.status == "queued")
            .values(status="running", locked_by=worker_id, locked_at=now(), started_at=now(),
                    attempts=jobs.c.attempts + 1))
        if taken.rowcount != 1:
            return None
        return one_row(conn.execute(select(jobs).where(jobs.c.id == job_id)))


def _record(job: dict, **values) -> bool:
    """Write a job's outcome. Only the run that currently holds the job may do so, so a
    run that was presumed dead and replaced cannot overwrite its replacement.

    A short database outage must not leave a finished job marked as running, so this
    keeps trying for about half a minute.
    """
    mine = (jobs.c.id == job["id"]) & (jobs.c.status == "running") & (jobs.c.attempts == job["attempts"])
    mine = mine & (jobs.c.locked_by == job["locked_by"] if job.get("locked_by") else jobs.c.locked_by.is_(None))
    for attempt in range(1, 8):
        try:
            with tx() as conn:
                written = conn.execute(update(jobs).where(mine).values(**values)).rowcount == 1
            if not written:
                log.warning("job outcome not recorded: another run has taken the job over",
                            extra={"job_id": job["id"], "kind": job["kind"]})
            return written
        except OperationalError:
            if attempt == 7:
                raise
            time.sleep(5)
    return False


def run_job(job: dict) -> str:
    """Run one claimed job. Returns its new status."""
    handler = HANDLERS.get(job["kind"])
    started = time.monotonic()
    try:
        if handler is None:
            raise PermanentJobError(f"no handler is registered for {job['kind']!r}")
        # A job that belongs to an organisation can only touch that organisation's rows.
        with tenancy.scoped(job["org_id"]):
            result = handler.run(job["payload"] or {})
    except Exception as error:   # a failing job must never take the worker down
        message = f"{type(error).__name__}: {error}"[:2000]
        if isinstance(error, PermanentJobError):
            message = str(error)[:2000]
        final = isinstance(error, PermanentJobError) or job["attempts"] >= job["max_attempts"]
        log.warning("job %s", "failed" if final else "will be retried",
                    extra={"job_id": job["id"], "kind": job["kind"], "attempt": job["attempts"], "error": message},
                    exc_info=not isinstance(error, PermanentJobError))
        if final:
            # A PermanentJobError carries wording written for the user; anything else may not.
            _give_up(job, handler, message, shown=message if isinstance(error, PermanentJobError) else None)
            return "failed"
        delay = min(900, 30 * 2 ** (job["attempts"] - 1))
        _record(job, status="queued", locked_by=None, locked_at=None, last_error=message,
                run_after=now() + timedelta(seconds=delay))
        return "queued"
    _record(job, status="succeeded", locked_by=None, locked_at=None, finished_at=now(), last_error="",
            result=result if isinstance(result, dict) else None)
    log.info("job succeeded", extra={"job_id": job["id"], "kind": job["kind"], "attempt": job["attempts"],
                                     "seconds": round(time.monotonic() - started, 1)})
    return "succeeded"


GAVE_UP_MESSAGE = "The work could not be completed. The error has been logged; please try again."


def _give_up(job: dict, handler: Optional[Handler], message: str, shown: Optional[str] = None) -> None:
    """Mark a job as failed for good. `message` is the technical detail kept on the job;
    `shown` is what the job's owner may be told, when the cause is safe to show."""
    if not _record(job, status="failed", locked_by=None, locked_at=None, finished_at=now(), last_error=message):
        return
    if handler and handler.on_give_up:
        try:
            with tenancy.scoped(job["org_id"]):
                handler.on_give_up(job["payload"] or {}, shown or GAVE_UP_MESSAGE)
        except Exception:
            log.exception("could not record the failure of job %s", job["id"])


def run_pending(worker_id: str = "inline", limit: int = 1000) -> int:
    """Run every job that is due, in this thread. Returns how many ran."""
    ran = 0
    while ran < limit:
        job = claim(worker_id)
        if job is None:
            break
        run_job(job)
        ran += 1
    return ran


def recover_stale() -> int:
    """Put back jobs whose worker has stopped reporting in.

    A job that is merely slow is left alone while its worker is alive: handing it to a
    second worker would run it twice at the same time.
    """
    recovered = 0
    with tx() as conn:
        alive = set(conn.execute(select(worker_heartbeats.c.worker_id).where(
            worker_heartbeats.c.last_seen_at >= now() - timedelta(seconds=WORKER_DEAD_AFTER_SECONDS))).scalars())
        running = all_rows(conn.execute(select(jobs).where(jobs.c.status == "running")))
    for job in running:
        locked_at = datetime.fromisoformat(job["locked_at"]) if job["locked_at"] else now()
        held_for = now() - locked_at
        if job["locked_by"] in alive:
            if held_for > timedelta(seconds=job["timeout_seconds"]):
                log.error("job is running far past its expected time",
                          extra={"job_id": job["id"], "kind": job["kind"], "minutes": int(held_for.total_seconds() / 60)})
            continue
        if held_for <= timedelta(seconds=WORKER_DEAD_AFTER_SECONDS):
            continue
        if job["attempts"] >= job["max_attempts"]:
            _give_up(job, HANDLERS.get(job["kind"]), "The job did not finish: its worker stopped.",
                     shown="The work was interrupted before it finished. Please try again.")
        else:
            with tx() as conn:
                conn.execute(update(jobs).where(jobs.c.id == job["id"], jobs.c.status == "running",
                                                jobs.c.attempts == job["attempts"]).values(
                    status="queued", locked_by=None, locked_at=None, run_after=now(),
                    last_error="requeued: its worker stopped"))
        log.warning("recovered a job whose worker stopped", extra={"job_id": job["id"], "kind": job["kind"]})
        recovered += 1
    return recovered


# Extra periodic checks that areas register (for example: analyses that lost their job).
HOUSEKEEPING: list = []


def run_housekeeping() -> None:
    recover_stale()
    tick_schedules()
    prune()
    for check in HOUSEKEEPING:
        try:
            check()
        except Exception:
            log.exception("housekeeping check %s failed", getattr(check, "__name__", check))


def prune() -> None:
    cutoff = now() - timedelta(days=KEEP_FINISHED_DAYS)
    with tx() as conn:
        conn.execute(delete(jobs).where(jobs.c.status == "succeeded", jobs.c.finished_at < cutoff))
        conn.execute(delete(worker_heartbeats).where(
            worker_heartbeats.c.last_seen_at < now() - timedelta(days=1)))


# ── Schedules ───────────────────────────────────────────────────────────────

DAILY = 24 * 3600
# name, job kind, interval, minutes after the daily hour
DEFAULT_SCHEDULES = (
    ("market-pricing-daily", "market.refresh", DAILY, 0),
    ("regulations-daily", "regulations.check_all", DAILY, 30),
)


def _next_daily(hour: int, minute_offset: int) -> datetime:
    first = now().replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(minutes=minute_offset)
    return first if first > now() else first + timedelta(days=1)


def ensure_schedules() -> None:
    hour = get_settings().daily_jobs_utc_hour
    for name, kind, interval, offset in DEFAULT_SCHEDULES:
        try:
            with tx() as conn:
                if conn.execute(select(schedules.c.name).where(schedules.c.name == name)).first() is None:
                    conn.execute(insert(schedules).values(
                        name=name, kind=kind, payload={}, interval_seconds=interval,
                        next_run_at=_next_daily(hour, offset), enabled=True))
        except IntegrityError:   # another process created it at the same moment
            pass


def tick_schedules() -> int:
    """Queue a job for every schedule that is due. Each firing is queued exactly once."""
    fired = 0
    with tx() as conn:
        due = conn.execute(select(schedules).where(
            schedules.c.enabled.is_(True), schedules.c.next_run_at <= now())).all()
    for schedule in due:
        following = schedule.next_run_at
        while following <= now():
            following += timedelta(seconds=schedule.interval_seconds)
        with tx() as conn:
            advanced = conn.execute(
                update(schedules)
                .where(schedules.c.name == schedule.name, schedules.c.next_run_at == schedule.next_run_at)
                .values(next_run_at=following, last_run_at=now()))
        if advanced.rowcount == 1:
            # Keyed by kind, so a firing is skipped while the same work is already queued or running.
            enqueue(schedule.kind, schedule.payload or {}, dedupe_key=schedule.kind)
            log.info("schedule fired", extra={"schedule": schedule.name, "kind": schedule.kind})
            fired += 1
    return fired


def list_schedules() -> list:
    with tx() as conn:
        return all_rows(conn.execute(select(schedules).order_by(schedules.c.name)))


# ── Workers ─────────────────────────────────────────────────────────────────

def beat(worker_id: str, kind: str) -> None:
    with tx() as conn:
        seen = conn.execute(update(worker_heartbeats).where(worker_heartbeats.c.worker_id == worker_id)
                            .values(last_seen_at=now()))
        if seen.rowcount == 0:
            conn.execute(insert(worker_heartbeats).values(
                worker_id=worker_id, kind=kind, started_at=now(), last_seen_at=now()))


def external_worker_alive() -> bool:
    with tx() as conn:
        return conn.execute(select(worker_heartbeats.c.worker_id).where(
            worker_heartbeats.c.kind == "worker",
            worker_heartbeats.c.last_seen_at >= now() - timedelta(seconds=WORKER_DEAD_AFTER_SECONDS),
        ).limit(1)).first() is not None


def workers_alive() -> list:
    with tx() as conn:
        return all_rows(conn.execute(select(worker_heartbeats).where(
            worker_heartbeats.c.last_seen_at >= now() - timedelta(seconds=WORKER_DEAD_AFTER_SECONDS))))


class Worker:
    """Claims and runs jobs until stopped.

    kind "worker" is the separate worker service. kind "embedded" runs inside the API
    process, so a deployment without a worker service still gets its jobs done; in
    "auto" mode it stands aside whenever a separate worker is reporting in.
    """

    def __init__(self, kind: str = "worker", poll_seconds: float = 2.0, concurrency: Optional[int] = None):
        self.kind = kind
        self.poll_seconds = poll_seconds
        self.concurrency = concurrency or get_settings().worker_concurrency
        self.id = f"{kind}-{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self._stop = threading.Event()

    def start_in_background(self) -> None:
        threading.Thread(target=self.run_forever, name="complyline-worker", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _heartbeat_loop(self) -> None:
        while not self._stop.is_set():
            try:
                beat(self.id, self.kind)
            except Exception:
                log.exception("worker heartbeat failed")
            self._stop.wait(HEARTBEAT_SECONDS)

    def _standing_aside(self) -> bool:
        return (self.kind == "embedded" and get_settings().embedded_worker == "auto"
                and external_worker_alive())

    def _runner_loop(self) -> None:
        """Claim and run jobs, one at a time, until stopped."""
        while not self._stop.is_set():
            try:
                job = None if self._standing_aside() else claim(self.id)
                if job is None:
                    self._stop.wait(self.poll_seconds)
                else:
                    run_job(job)
            except Exception:
                log.exception("worker loop error")
                self._stop.wait(5)

    def run_forever(self) -> None:
        """Run `concurrency` jobs at a time, plus housekeeping, until stop() is called."""
        log.info("worker started", extra={"worker_id": self.id, "worker_kind": self.kind,
                                          "concurrency": self.concurrency})
        threads = [threading.Thread(target=self._heartbeat_loop, name="complyline-heartbeat", daemon=True)]
        threads += [threading.Thread(target=self._runner_loop, name=f"complyline-job-{n}", daemon=True)
                    for n in range(self.concurrency)]
        for thread in threads:
            thread.start()
        while not self._stop.is_set():
            try:
                if not self._standing_aside():
                    run_housekeeping()
            except Exception:
                log.exception("worker housekeeping error")
            self._stop.wait(30)
        log.info("worker stopping: letting running jobs finish", extra={"worker_id": self.id})
        for thread in threads[1:]:
            thread.join(timeout=25)   # anything still running is picked up again after a restart
        try:
            # Sign off, so the API's built-in runner takes over at once instead of waiting.
            with tx() as conn:
                conn.execute(delete(worker_heartbeats).where(worker_heartbeats.c.worker_id == self.id))
        except Exception:
            log.exception("could not remove the worker heartbeat")
        log.info("worker stopped", extra={"worker_id": self.id})
