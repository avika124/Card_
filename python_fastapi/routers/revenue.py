"""
python_fastapi/routers/revenue.py — Deterministic revenue/pricing analysis

Wraps rag/revenue_optimizer.py. The analysis is fully deterministic (regex
extraction + fixed regulatory constants + arithmetic) — no model call, every
number auditable. Analyze either raw pasted text or a stored submission.

Market benchmarks come from monitor/market_monitor.py (competitors' public
product pages) when enough of them can be read, otherwise the static table.
"""
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from python_fastapi.auth import get_current_user, require_roles
from core.database import get_submission, log_action
from monitor import market_monitor
from rag.revenue_optimizer import TIERS, analyze

router = APIRouter(prefix="/api/revenue", tags=["revenue"])


class RevenueRequest(BaseModel):
    text: Optional[str] = None
    submission_id: Optional[str] = None
    accounts: int = 100_000


def _live_benchmarks():
    """Live tier table + its provenance; falls back to static on any failure."""
    try:
        return market_monitor.build_live_tiers(TIERS)
    except Exception:  # market data must never break the analysis
        market_monitor.log.exception("live benchmarks unavailable, using static table")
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
def market_refresh(background: BackgroundTasks,
                   user: dict = Depends(require_roles("compliance", "legal", "admin"))):
    """Re-read every competitor page in the background (takes about a minute)."""
    if market_monitor.is_refreshing():
        return {"started": False, "reason": "a refresh is already running"}
    background.add_task(market_monitor.refresh_market_data)
    log_action(user["id"], user["email"], "refresh_market_pricing", "market", "",
               f"{len(market_monitor.COMPETITOR_CARDS)} competitor pages")
    return {"started": True}


@router.post("/analyze")
def analyze_revenue(body: RevenueRequest, background: BackgroundTasks,
                    user: dict = Depends(get_current_user)):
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

    tiers, source = _live_benchmarks()
    result = analyze(text, accounts=accounts, tiers=tiers, benchmark_source=source)

    # Keep the market data current without making the user wait for it
    try:
        if not market_monitor.is_refreshing() and market_monitor.needs_refresh():
            background.add_task(market_monitor.refresh_market_data)
    except Exception:
        market_monitor.log.exception("could not schedule market refresh")

    log_action(
        user["id"], user["email"], "run_revenue_analysis",
        "submission", body.submission_id or "",
        f"{result['summary']['findings']} findings, {result['summary']['violations']} violations",
    )
    return result
