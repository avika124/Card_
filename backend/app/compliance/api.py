"""Review decisions, false-positive flags, the Word report and analytics."""
import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.app.compliance import repo
from backend.app.compliance.report import generate_compliance_docx
from backend.app.compliance.schemas import ReviewDecisionRequest
from backend.app.documents.api import visible_submission
from backend.app.documents.repo import get_submission, get_submissions
from backend.app.identity.deps import get_current_user, require_reviewer
from backend.app.identity.repo import get_user
from backend.app.platform.audit import create_notification, get_audit_log, log_action
from backend.app.platform.config import get_settings
from backend.app.platform.notifier import dispatch

router = APIRouter(prefix="/api", tags=["compliance"])


@router.post("/submissions/{submission_id}/review")
def review_submission(submission_id: str, body: ReviewDecisionRequest, user: dict = Depends(require_reviewer)):
    submission = get_submission(submission_id, org_id=user["org_id"])
    if not submission:
        raise HTTPException(404, "Submission not found.")
    if body.decision in ("rejected", "escalated") and not body.notes.strip():
        raise HTTPException(400, "Notes are required for reject/escalate decisions.")
    own = submission["submitted_by"] == user["id"]
    if own and get_settings().second_person_review:
        raise HTTPException(403, "You submitted this document, so someone else has to decide it.")
    if submission["status"] in ("analyzing", "failed"):
        raise HTTPException(409, "This document has not been analysed yet, so it cannot be decided.")

    repo.create_review(submission_id, user["id"], body.decision, body.notes)

    submitter = get_user(submission["submitted_by"])
    if submitter:
        create_notification(
            submission["org_id"], submitter["id"], "decision", f"Decision: {body.decision.upper()}",
            f"Your submission '{submission['title']}' was {body.decision}. {body.notes[:80]}")
    dispatch("review_decision", submission=submission, decision=body.decision, reviewer_name=user["name"],
             notes=body.notes, submitter_email=submitter["email"] if submitter else None,
             submitter_name=submitter["name"] if submitter else None)
    # Deciding your own document is allowed unless SECOND_PERSON_REVIEW is on; either way the record says so.
    log_action(user["id"], user["email"], "review_decision", "submission", submission_id,
               f"{body.decision} (own submission)" if own else body.decision)
    return {"ok": True}


@router.post("/findings/{finding_id}/false-positive")
def flag_finding_false_positive(finding_id: str, user: dict = Depends(require_reviewer)):
    if not repo.mark_false_positive(finding_id, "findings", user["id"], user["org_id"]):
        raise HTTPException(404, "Finding not found.")
    log_action(user["id"], user["email"], "flag_false_positive", "finding", finding_id)
    return {"ok": True}


@router.post("/conflicts/{conflict_id}/false-positive")
def flag_conflict_false_positive(conflict_id: str, user: dict = Depends(require_reviewer)):
    if not repo.mark_false_positive(conflict_id, "conflicts", user["id"], user["org_id"]):
        raise HTTPException(404, "Conflict not found.")
    log_action(user["id"], user["email"], "flag_false_positive", "conflict", conflict_id)
    return {"ok": True}


@router.get("/submissions/{submission_id}/docx")
def download_submission_docx(submission_id: str, user: dict = Depends(get_current_user)):
    submission = visible_submission(submission_id, user)
    result = {"findings": repo.get_findings(submission_id),
              "conflict_check": {"conflicts": repo.get_conflicts(submission_id)}}
    document = generate_compliance_docx(result, document_name=submission["title"])
    return StreamingResponse(
        io.BytesIO(document),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="report_{submission_id[:8]}.docx"'})


@router.get("/analytics")
def analytics(user: dict = Depends(get_current_user)):
    # A submitter sees only their own documents everywhere else; the same holds for the counts.
    return repo.get_analytics(user["org_id"], submitted_by=user["id"] if user["role"] == "submitter" else None)


@router.get("/analytics/export/submissions")
def export_submissions(user: dict = Depends(require_reviewer)):
    return {"submissions": [{"id": s["id"], "title": s["title"], "status": s["status"]}
                            for s in get_submissions(user["org_id"])]}


@router.get("/analytics/export/audit-log")
def export_audit_log(user: dict = Depends(require_reviewer)):
    return {"audit_log": get_audit_log(user["org_id"], limit=1000)}
