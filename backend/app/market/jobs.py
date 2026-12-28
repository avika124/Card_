"""Background job: re-read every competitor's public pricing page (daily, and on request)."""
from backend.app.market import monitor
from backend.app.platform import jobs


@jobs.register(monitor.REFRESH_JOB, max_attempts=2, timeout_seconds=600)
def refresh(payload: dict) -> dict:
    return monitor.refresh_market_data()
