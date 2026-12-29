"""Submitting documents for review, and the organisation's company memory."""
import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from backend.app.compliance import repo as results
from backend.app.compliance.jobs import KIND as ANALYZE
from backend.app.documents import memory
from backend.app.documents.extraction import REFERENCE_TYPES, check_text_length, extract_text, read_upload
from backend.app.documents.repo import create_submission, get_submission, get_submissions
from backend.app.identity.deps import get_current_user, require_reviewer
from backend.app.platform import jobs, llm
from backend.app.platform.audit import log_action
from backend.app.platform.config import REPO_ROOT
from backend.app.regulations.catalog import REGULATIONS

log = logging.getLogger("complyline.documents")
router = APIRouter(prefix="/api", tags=["documents"])

SAMPLES_DIR = REPO_ROOT / "test-docs"


def visible_submission(submission_id: str, user: dict) -> dict:
    """The submission, if this user may see it."""
    submission = get_submission(submission_id, org_id=user["org_id"])
    if not submission:
        raise HTTPException(404, "Submission not found.")
    if user["role"] == "submitter" and submission["submitted_by"] != user["id"]:
        raise HTTPException(403, "You can only view your own submissions.")
    return submission


@router.post("/submissions")
async def submit_document(
    title: str = Form(...),
    doc_type: str = Form("marketing"),
    product: str = Form("general"),
    channel: str = Form("general"),
    priority: str = Form("normal"),
    regulations: str = Form(...),  # comma-separated regulation ids
    run_conflict: bool = Form(True),
    text: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    user: dict = Depends(get_current_user),
):
    reg_ids = [r.strip() for r in regulations.split(",") if r.strip()]
    if not title.strip() or not reg_ids:
        raise HTTPException(400, "Title and at least one regulation are required.")
    unknown = [r for r in reg_ids if r not in REGULATIONS]
    if unknown:
        raise HTTPException(400, f"Unknown regulation: {', '.join(unknown[:5])}.")
    if len(title) > 300:
        raise HTTPException(400, "Title is too long (300 characters at most).")
    for label, value, limit in (("Document type", doc_type, 64), ("Product", product, 200),
                                ("Channel", channel, 64), ("Priority", priority, 32)):
        if len(value) > limit:
            raise HTTPException(400, f"{label} is too long ({limit} characters at most).")

    doc_name = "Pasted Text"
    doc_text = check_text_length(text or "")
    if file is not None:
        doc_name, doc_text = await read_upload(file)
    if not doc_text.strip():
        raise HTTPException(400, "Document content is empty — paste text or upload a file.")

    # Fail now on a missing key rather than two minutes later on the submission.
    if not llm.is_configured():
        raise HTTPException(500, "Server is not configured with an ANTHROPIC_API_KEY.")

    submission_id = create_submission(
        org_id=user["org_id"], title=title, document_text=doc_text, document_name=doc_name, doc_type=doc_type,
        product=product or "general", channel=channel, submitted_by=user["id"], regulations=reg_ids,
        run_conflict=run_conflict, priority=priority, status="analyzing")
    jobs.enqueue(ANALYZE, {"submission_id": submission_id}, org_id=user["org_id"],
                 dedupe_key=f"analyze:{submission_id}")
    return {"id": submission_id, "status": "analyzing"}


@router.get("/submissions/{submission_id}/status")
def submission_status(submission_id: str, user: dict = Depends(get_current_user)):
    submission = visible_submission(submission_id, user)
    status = submission["status"]
    payload = {"id": submission_id, "status": status, "done": status != "analyzing"}
    if status == "failed":
        payload["error"] = submission.get("analysis_error") or "Analysis failed."
    elif payload["done"]:
        found = results.get_findings(submission_id)
        payload["finding_count"] = len(found)
        payload["conflict_count"] = len(results.get_conflicts(submission_id))
        payload["overall_risk"] = results.overall_risk(found)
    return payload


@router.get("/submissions")
def list_submissions(status: Optional[str] = None, mine: bool = False, user: dict = Depends(get_current_user)):
    submitted_by = user["id"] if (mine or user["role"] == "submitter") else None
    rows = get_submissions(user["org_id"], status=status, submitted_by=submitted_by, with_text=False)
    return {"submissions": results.with_result_summary(rows, user["org_id"])}


@router.get("/submissions/{submission_id}")
def get_submission_detail(submission_id: str, user: dict = Depends(get_current_user)):
    submission = visible_submission(submission_id, user)
    return {
        "submission": submission,
        "findings": results.get_findings(submission_id),
        "conflicts": results.get_conflicts(submission_id),
        "reviews": results.get_reviews(submission_id),
    }


# ── Company memory ──────────────────────────────────────────────────────────

@router.get("/memory/doc-types")
def doc_types():
    return {"doc_types": memory.DOC_TYPES}


@router.get("/memory/stats")
def memory_stats(user: dict = Depends(get_current_user)):
    return memory.stats(user["org_id"], user["company"])


@router.get("/memory/documents")
def list_documents(doc_type: Optional[str] = None, user: dict = Depends(get_current_user)):
    return {"documents": memory.list_documents(user["org_id"], doc_type)}


@router.post("/memory/documents")
async def add_document(
    source: str = Form(...),
    doc_type: str = Form("marketing"),
    product: str = Form("general"),
    date: str = Form(""),
    version: str = Form(""),
    text: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    user: dict = Depends(require_reviewer),
):
    if not source.strip() or len(source) > 200:
        raise HTTPException(400, "Give the document a name of up to 200 characters.")
    if file is not None:
        _, text = await read_upload(file, allowed=REFERENCE_TYPES)
    if not text or not text.strip():
        raise HTTPException(400, "Provide a file or text.")
    added = memory.add_document(user["org_id"], check_text_length(text), source=source.strip(), doc_type=doc_type,
                                product=product, date=date[:32], version=version[:64])
    log_action(user["id"], user["email"], "add_company_memory", "memory", source)
    return {"status": "ok", "chunks_added": added, "source": source}


@router.delete("/memory/documents/{source_name}")
def delete_document(source_name: str, user: dict = Depends(require_reviewer)):
    removed = memory.delete_document(user["org_id"], source_name)
    log_action(user["id"], user["email"], "delete_company_memory", "memory", source_name)
    return {"status": "deleted", "chunks_removed": removed}


def _sample_doc_type(name: str) -> str:
    name = name.lower()
    if "marketing" in name:
        return "marketing"
    if "agreement" in name or "disclosure" in name:
        return "disclosure"
    return "script" if "collection" in name else "policy"


@router.post("/memory/bulk-load-samples")
def bulk_load_samples(user: dict = Depends(require_reviewer)):
    if not SAMPLES_DIR.exists():
        raise HTTPException(404, "No sample documents bundled with this deployment.")
    loaded = []
    for path in sorted(list(SAMPLES_DIR.glob("*.txt")) + list(SAMPLES_DIR.glob("*.docx"))):
        try:
            text = extract_text(Path(path).read_bytes(), path.suffix.lower())
            if memory.add_document(user["org_id"], text, source=path.stem, doc_type=_sample_doc_type(path.stem)):
                loaded.append(path.stem)
        except Exception:
            log.warning("could not load sample document %s", path.name)
    log_action(user["id"], user["email"], "bulk_load_company_memory", "memory", f"{len(loaded)} files")
    return {"status": "ok", "loaded": loaded}
