"""Deterministic pricing analysis.

The analysis is regular expressions, fixed regulatory constants and arithmetic: no
model call, every number auditable. Market benchmarks come from competitors' public
product pages when enough of them could be read, otherwise from the built-in table.
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.app.documents.repo import get_submission
from backend.app.identity.deps import get_current_user, require_reviewer
from backend.app.market import monitor as market_monitor
from backend.app.market import sources as market_sources
from backend.app.platform.audit import log_action
from backend.app.pricing.optimizer import TIERS, ExtractionTimeout, analyze

log = logging.getLogger("complyline.pricing")

router = APIRouter(prefix="/api/revenue", tags=["revenue"])


class RevenueRequest(BaseModel):
    text: Optional[str] = Field(default=None, max_length=400_000)
    submission_id: Optional[str] = Field(default=None, max_length=64)
    accounts: int = 100_000


def _live_benchmarks():
    """Live tier table + its provenance; falls back to static on any failure."""
    try:
        return market_monitor.build_live_tiers(TIERS)
    except Exception:  # market data must never break the analysis
        log.exception("live benchmarks unavailable, using static table")
        return None, None


@router.get("/market")
def market_snapshot(user: dict = Depends(get_current_user)):
    """Latest competitor observations and how they feed each tier's benchmarks."""
    tiers, source = _live_benchmarks()
    return {
        "refreshing": market_monitor.is_refreshing(),
        "source": source,
        "tiers": {t: {"purchase_apr_typical": list(s["purchase_apr_typical"]),
                      "cash_back_typical": list(s["cash_back_typical"]),
                      "comparables": s["comparables"]} for t, s in (tiers or TIERS).items()},
        "cards": market_monitor.latest_observations() if tiers else [],
    }


@router.post("/market/refresh")
def market_refresh(user: dict = Depends(require_reviewer)):
    """Re-read every competitor page in the background (takes about a minute)."""
    if not market_monitor.request_refresh():
        return {"started": False, "reason": "a refresh is already running"}
    log_action(user["id"], user["email"], "refresh_market_pricing", "market", "",
               f"{len(market_sources.list_sources(active_only=True))} competitor cards")
    return {"started": True}


@router.post("/analyze")
def analyze_revenue(body: RevenueRequest, user: dict = Depends(get_current_user)):
    text = (body.text or "").strip()

    # Fall back to a stored submission's document text when no raw text is given
    if not text and body.submission_id:
        sub = get_submission(body.submission_id, org_id=user["org_id"])
        if not sub:
            raise HTTPException(404, "Submission not found")
        if user["role"] == "submitter" and sub["submitted_by"] != user["id"]:
            raise HTTPException(403, "You can only check your own submissions.")
        text = (sub.get("document_text") or "").strip()

    if not text:
        raise HTTPException(400, "No document text to analyze")

    # Clamp accounts to a sane range so the sizing math can't be abused
    try:
        accounts = int(body.accounts or 100_000)
    except (TypeError, ValueError):
        accounts = 100_000
    accounts = max(1, min(accounts, 100_000_000))

    tiers, source = _live_benchmarks()
    try:
        result = analyze(text, accounts=accounts, tiers=tiers, benchmark_source=source)
    except ExtractionTimeout:
        log.warning("pricing check gave up on a document of %d characters", len(text))
        raise HTTPException(422, "The pricing terms could not be read from this document in time. "
                                 "Paste only the rates-and-fees section and try again.") from None

    # Keep the market data current without making the user wait for it
    try:
        if market_monitor.needs_refresh():
            market_monitor.request_refresh()
    except Exception:
        log.exception("could not schedule market refresh")

    log_action(
        user["id"], user["email"], "run_revenue_analysis",
        "submission", body.submission_id or "",
        f"{result['summary']['findings']} findings, {result['summary']['violations']} violations",
    )
    return result
