"""
python_fastapi/routers/revenue.py — Deterministic revenue/pricing analysis

Wraps rag/revenue_optimizer.py. The analysis is fully deterministic (regex
extraction + fixed regulatory constants + arithmetic) — no model call, every
number auditable. Analyze either raw pasted text or a stored submission.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from python_fastapi.auth import get_current_user
from core.database import get_submission, log_action
from rag.revenue_optimizer import analyze

router = APIRouter(prefix="/api/revenue", tags=["revenue"])


class RevenueRequest(BaseModel):
    text: Optional[str] = None
    submission_id: Optional[str] = None
    accounts: int = 100_000


@router.post("/analyze")
def analyze_revenue(body: RevenueRequest, user: dict = Depends(get_current_user)):
    text = (body.text or "").strip()

    # Fall back to a stored submission's document text when no raw text is given
    if not text and body.submission_id:
        sub = get_submission(body.submission_id)
        if not sub or sub.get("company") != user["company"]:
            raise HTTPException(404, "Submission not found")
        text = (sub.get("document_text") or "").strip()

    if not text:
        raise HTTPException(400, "No document text to analyze")

    # Clamp accounts to a sane range so the sizing math can't be abused
    try:
        accounts = int(body.accounts or 100_000)
    except (TypeError, ValueError):
        accounts = 100_000
    accounts = max(1, min(accounts, 100_000_000))

    result = analyze(text, accounts=accounts)
    log_action(
        user["id"], user["email"], "run_revenue_analysis",
        "submission", body.submission_id or "",
        f"{result['summary']['findings']} findings, {result['summary']['violations']} violations",
    )
    return result
