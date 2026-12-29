"""Background job: read every card on the source list (daily, and on request)."""
from backend.app.market import monitor, pipeline
from backend.app.platform import jobs


@jobs.register(monitor.REFRESH_JOB, max_attempts=2, timeout_seconds=1800)
def refresh(payload: dict) -> dict:
    return pipeline.run()
