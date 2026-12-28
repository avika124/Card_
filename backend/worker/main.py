"""The background worker: runs queued jobs and fires the daily schedules.

Run:
  python -m backend.worker.main
"""
import logging
import os
import signal

from dotenv import load_dotenv

from backend.app.platform.config import REPO_ROOT

load_dotenv(REPO_ROOT / ".env")

from backend.app import registry  # noqa: E402,F401  (registers the background jobs)
from backend.app.platform import db, jobs, llm  # noqa: E402
from backend.app.platform.config import get_settings  # noqa: E402
from backend.app.platform.logs import configure_logging  # noqa: E402

log = logging.getLogger("complyline.worker")


def main() -> None:
    os.environ.setdefault("SERVICE_ROLE", "worker")
    settings = get_settings()
    configure_logging()
    if settings.is_production and not llm.is_configured():
        # Without the key every analysis this worker picked up would fail. Stopping here
        # leaves the jobs to the API's built-in worker and makes the mistake visible.
        raise SystemExit("ANTHROPIC_API_KEY is not set for the worker service: refusing to start.")
    if settings.is_sqlite:
        log.warning("the worker is using a SQLite file; it only sees the API's jobs when both share that file")
    # Accounts and the import of older data are the API's job: it owns the data disk.
    db.migrate()
    jobs.ensure_schedules()

    worker = jobs.Worker(kind="worker")
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: worker.stop())
    worker.run_forever()


if __name__ == "__main__":
    main()
