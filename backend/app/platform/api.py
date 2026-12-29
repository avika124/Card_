"""Platform routes: health checks, the audit log, notifications and operations."""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.app.identity.deps import get_current_user, require_reviewer, require_roles
from backend.app.platform import audit, jobs
from backend.app.platform.db import tx
from backend.app.platform.notifier import send_slack

router = APIRouter(tags=["platform"])


@router.get("/healthz")
def liveness():
    """The process is up. Used by the host to decide whether to restart it."""
    return {"status": "ok"}


@router.get("/readyz")
def readiness():
    """The service can do its job: the database answers."""
    try:
        with tx() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "unavailable", "database": "down"}, status_code=503)
    return {"status": "ok", "database": "ok"}


@router.get("/api/audit-log")
def audit_log(limit: int = 200, user: dict = Depends(require_reviewer)):
    return {"entries": audit.get_audit_log(user["org_id"], limit=limit)}


@router.get("/api/audit-log/verify")
def verify_audit_log(user: dict = Depends(require_reviewer)):
    """Recompute every seal of the organisation's audit log and say whether it is intact."""
    return audit.verify_chain(user["org_id"])


@router.get("/api/notifications")
def list_notifications(unread_only: bool = False, user: dict = Depends(get_current_user)):
    return {"notifications": audit.get_notifications(user["id"], unread_only=unread_only)}


@router.post("/api/notifications/mark-read")
def mark_read(user: dict = Depends(get_current_user)):
    audit.mark_notifications_read(user["id"])
    return {"ok": True}


@router.post("/api/settings/test-slack")
def test_slack(user: dict = Depends(require_roles("admin"))):
    return {"ok": send_slack("🧪 Test notification from ComplyLine")}


@router.get("/api/admin/operations")
def operations(user: dict = Depends(require_roles("admin"))):
    """What the background system is doing: workers, queue, schedules, failed jobs."""
    def brief(job: dict) -> dict:
        out = {key: job[key] for key in ("id", "kind", "status", "attempts", "created_at", "finished_at")}
        # Shared jobs (pricing, schedules) belong to no organisation: show that they failed, not why.
        out["last_error"] = job["last_error"] if job["org_id"] == user["org_id"] else ""
        return out
    mine = [job for job in jobs.list_jobs(status="failed", limit=200) if job["org_id"] in (None, user["org_id"])]
    return {
        "workers": [{"kind": w["kind"], "last_seen_at": w["last_seen_at"]} for w in jobs.workers_alive()],
        "queue": jobs.queue_depth(),
        "schedules": [{key: s[key] for key in ("name", "kind", "next_run_at", "last_run_at", "enabled")}
                      for s in jobs.list_schedules()],
        "failed_jobs": [brief(job) for job in mine[:50]],
    }
