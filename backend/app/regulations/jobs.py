"""Background job: the daily check of every organisation's watched regulator pages."""
from backend.app.platform import jobs
from backend.app.regulations import monitor

KIND = "regulations.check_all"


@jobs.register(KIND, max_attempts=2, timeout_seconds=1800)
def check_all(payload: dict) -> dict:
    return monitor.run_once(payload.get("org_id"))
