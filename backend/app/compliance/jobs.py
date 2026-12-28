"""Background job: analyse a submitted document.

The check takes one to two minutes, so the submit request returns at once and the
result is written to the submission when the job finishes. The job lives in the
database, so a restart in the middle of an analysis does not lose it.
"""
import logging

from backend.app.compliance import repo, service
from backend.app.documents.repo import get_submission, update_submission_status, waiting_for_analysis
from backend.app.identity.repo import REVIEWER_ROLES, get_user
from backend.app.platform import jobs
from backend.app.platform.audit import log_action, notify_roles
from backend.app.platform.llm import LLMError

log = logging.getLogger("complyline.compliance")

KIND = "compliance.analyze_submission"


def _record_failure(payload: dict, message: str) -> None:
    submission = get_submission(payload.get("submission_id", ""))
    if not submission or submission["status"] != "analyzing":
        return
    update_submission_status(submission["id"], "failed", analysis_error=message[:500])
    submitter = get_user(submission["submitted_by"]) or {}
    log_action(submission["submitted_by"], submitter.get("email"), "submit_failed", "submission",
               submission["id"], message[:200], org_id=submission["org_id"])


@jobs.register(KIND, max_attempts=2, timeout_seconds=900, on_give_up=_record_failure)
def analyze_submission(payload: dict) -> dict:
    submission = get_submission(payload["submission_id"])
    if not submission:
        raise jobs.PermanentJobError("The submission no longer exists.")
    if submission["status"] != "analyzing":
        return {"skipped": True}        # already analysed (the job ran twice)
    try:
        result = service.analyze(
            submission["org_id"], submission["company"], submission["document_text"], submission["regulations"],
            product=submission["product"] or None, run_conflict_check=bool(submission["run_conflict"]))
    except LLMError as error:
        raise jobs.PermanentJobError(str(error)) from error

    current = get_submission(submission["id"])
    if not current or current["status"] != "analyzing":
        return {"skipped": True}        # finished by another run in the meantime: keep that result
    repo.save_results(submission["id"], result.get("findings", []),
                      (result.get("conflict_check") or {}).get("conflicts", []))
    update_submission_status(submission["id"], "pending", analysis_error="")

    submitter = get_user(submission["submitted_by"]) or {}
    title = submission["title"]
    notify_roles(submission["org_id"], REVIEWER_ROLES, "review", f"New: {title}",
                 f"{submitter.get('name', 'Someone')} submitted '{title}'. "
                 f"Risk: {str(result.get('overall_risk', '?')).upper()}")
    log_action(submission["submitted_by"], submitter.get("email"), "submit", "submission", submission["id"],
               title, org_id=submission["org_id"])
    return {"overall_risk": result.get("overall_risk"), "findings": len(result.get("findings", []))}


def requeue_lost_analyses(older_than_seconds: int = 120) -> int:
    """A submission waiting for its analysis with no job behind it would wait for ever
    (the job could not be queued, or the data was moved between databases). Queue it."""
    queued = 0
    for submission_id, org_id in waiting_for_analysis(older_than_seconds):
        if not jobs.is_active(f"analyze:{submission_id}"):
            _, created = jobs.enqueue(KIND, {"submission_id": submission_id}, org_id=org_id,
                                      dedupe_key=f"analyze:{submission_id}")
            queued += created
    if queued:
        log.warning("queued %d analyses that had no job", queued)
    return queued


jobs.HOUSEKEEPING.append(requeue_lost_analyses)
