"""Market intelligence: industry pricing, industry wording, what changed, and data health.

Everything served here was read from issuers' public pages by fixed rules. Each figure
and each clause carries the address of the page it came from.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.app.identity.deps import get_current_user, require_roles
from backend.app.identity.repo import list_orgs
from backend.app.market import monitor, repo, sources, wording
from backend.app.market.disclosure import TERMS
from backend.app.platform.audit import log_action
from backend.app.platform.config import get_settings

router = APIRouter(prefix="/api/market", tags=["market"])
require_admin = require_roles("admin")

TIER_LABELS = {"all": "All cards", "no_fee": "No annual fee", "mid_fee": "Annual fee under $150",
               "premium": "Annual fee $150 to $499", "super_premium": "Annual fee $500 or more"}
PRICING_NOTE = ("Published rates and fees are the ranges issuers advertise on their public pages, not the rates "
                "they book. The figures are a comparison across the cards listed below, not a whole-industry "
                "average.")
WORDING_NOTE = ("Phrasings are read from issuers' public rates-and-fees tables and card pages. Numbers are replaced "
                "by {N} so the same sentence with different figures counts once. Grouping is by fixed rules; no "
                "model reads or rewrites the text.")


def _iso(value) -> Optional[str]:
    return value.isoformat() if hasattr(value, "isoformat") else value


def _term(term: str) -> dict:
    label, unit, group, _, _ = TERMS[term]
    return {"term": term, "label": label, "unit": unit, "group": group}


def _active() -> list:
    return sources.list_sources(active_only=True)


# ── Industry pricing ─────────────────────────────────────────────────────────

@router.get("/pricing")
def pricing(tier: str = "all", user: dict = Depends(get_current_user)):
    """Median, average and range for every term, and the cards behind them."""
    if tier not in TIER_LABELS:
        raise HTTPException(400, "Unknown card tier.")
    active = _active()
    keys = {source["card_key"] for source in active}
    values = [row for row in repo.latest_terms() if row["card_key"] in keys]
    stats = [dict(_term(stat["term"]), **{name: stat[name] for name in ("cards", "median", "mean", "low", "high")})
             for stat in repo.summarise(values) if stat["tier"] == tier]

    by_card = {}
    for row in values:
        by_card.setdefault(row["card_key"], {})[row["term"]] = {
            "value": row["value"], "evidence": row["evidence"], "source_url": row["source_url"],
            "source_kind": row["source_kind"], "fetched_at": _iso(row["fetched_at"])}
    cards = [{"card_key": source["card_key"], "issuer": source["issuer"], "card_name": source["card_name"],
              "tier": source["tier"], "terms": by_card.get(source["card_key"], {}),
              "full_table": any(item["source_kind"] == "terms" for item in by_card.get(source["card_key"], {}).values())}
             for source in active if tier in ("all", source["tier"])]
    read = [card for card in cards if card["terms"]]
    last = repo.last_run_at()
    return {
        "tier": tier,
        "tiers": [{"key": key, "label": label} for key, label in TIER_LABELS.items()],
        "as_of": _iso(max((row["fetched_at"] for row in values), default=None)),
        "last_attempt": _iso(last),
        "refreshing": monitor.is_refreshing(),
        "cards_configured": len(cards),
        "cards_read": len(read),
        "cards_with_full_table": sum(card["full_table"] for card in cards),
        "issuers_read": len({card["issuer"] for card in read}),
        "history_days": repo.history_days(),
        "stats": stats,
        "cards": cards,
        "note": PRICING_NOTE,
    }


@router.get("/pricing/history")
def pricing_history(term: str, tier: str = "all", user: dict = Depends(get_current_user)):
    """The daily statistics for one term, oldest first."""
    if term not in TERMS or tier not in TIER_LABELS:
        raise HTTPException(400, "Unknown term or card tier.")
    points = [{"date": _iso(row["observed_on"]), "cards": row["cards"], "median": row["median"],
               "mean": row["mean"], "low": row["low"], "high": row["high"]} for row in repo.history(term, tier)]
    return dict(_term(term), tier=tier, points=points)


# ── Industry wording ─────────────────────────────────────────────────────────

def _issuers_read(source_kind: str, clauses: list) -> int:
    """How many issuers had a readable page of this kind: the "of M" in "used by N of M issuers"."""
    return len({clause["issuer"] for clause in clauses if clause["source_kind"] == source_kind})


def _group(group: dict, issuers_total: int) -> dict:
    examples = {}
    for clause in sorted(group["clauses"], key=lambda item: (item["issuer"], item["card_name"])):
        examples.setdefault(clause["issuer"], {
            "issuer": clause["issuer"], "card_name": clause["card_name"], "text": clause["text"],
            "source_url": clause["source_url"], "first_seen_at": _iso(clause["first_seen_at"]),
            "last_seen_at": _iso(clause["last_seen_at"])})
    return {"template": group["template"], "issuers": group["issuers"], "issuer_count": len(group["issuers"]),
            "issuers_total": issuers_total, "variants": group["variants"], "examples": list(examples.values())}


@router.get("/wording")
def wording_overview(user: dict = Depends(get_current_user)):
    """Every clause type with how many issuers and phrasings it has, and its most used phrasing."""
    clauses = repo.current_clauses()
    types = []
    for key, (label, group_name, kind) in wording.CLAUSE_TYPES.items():
        mine = [clause for clause in clauses if clause["clause_type"] == key]
        groups = wording.group(mine)
        total = _issuers_read(kind, clauses)
        types.append({"key": key, "label": label, "group": group_name, "source": kind,
                      "issuers": len({clause["issuer"] for clause in mine}), "issuers_total": total,
                      "phrasings": len(groups),
                      "top": ({"template": groups[0]["template"], "issuer_count": len(groups[0]["issuers"])}
                              if groups else None)})
    return {"types": types, "as_of": _iso(max((clause["last_seen_at"] for clause in clauses), default=None)),
            "issuers_read": len({clause["issuer"] for clause in clauses}), "note": WORDING_NOTE}


class CompareRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    clause_type: Optional[str] = None


@router.post("/wording/compare")
def wording_compare(body: CompareRequest, user: dict = Depends(get_current_user)):
    """The industry phrasings closest to a clause the user pasted."""
    text = body.text.strip()
    if len(text) < 8:
        raise HTTPException(400, "Paste a full clause to compare.")
    if body.clause_type and body.clause_type not in wording.CLAUSE_TYPES:
        raise HTTPException(400, "Unknown clause type.")
    clauses = repo.current_clauses(clause_type=body.clause_type)
    matches = []
    for key in ([body.clause_type] if body.clause_type else list(wording.CLAUSE_TYPES)):
        mine = [clause for clause in clauses if clause["clause_type"] == key]
        if not mine:
            continue
        total = _issuers_read(wording.CLAUSE_TYPES[key][2], repo.current_clauses()) if body.clause_type else None
        for score, group in wording.closest(text, wording.group(mine), limit=3):
            matches.append(dict(_group(group, total or len({c["issuer"] for c in mine})), score=score,
                                clause_type=key, clause_label=wording.CLAUSE_TYPES[key][0]))
    matches.sort(key=lambda match: (-match["score"], -match["issuer_count"]))
    return {"template": wording.template(wording.clean(text)), "matches": matches[:5]}


@router.get("/wording/{clause_type}")
def wording_detail(clause_type: str, user: dict = Depends(get_current_user)):
    """Every phrasing of one clause type, most widely used first, with each issuer's own words."""
    if clause_type not in wording.CLAUSE_TYPES:
        raise HTTPException(404, "Unknown clause type.")
    label, group_name, kind = wording.CLAUSE_TYPES[clause_type]
    clauses = repo.current_clauses()
    total = _issuers_read(kind, clauses)
    groups = wording.group([clause for clause in clauses if clause["clause_type"] == clause_type])
    return {"key": clause_type, "label": label, "group": group_name, "source": kind, "issuers_total": total,
            "groups": [_group(group, total) for group in groups], "note": WORDING_NOTE}


# ── What changed ─────────────────────────────────────────────────────────────

@router.get("/changes")
def changes(days: int = 7, user: dict = Depends(get_current_user)):
    days = max(1, min(int(days), 90))
    out = []
    for row in repo.recent_changes(days):
        subject = (TERMS.get(row["subject"], (row["subject"],))[0] if row["kind"] == "price"
                   else wording.CLAUSE_TYPES.get(row["subject"], (row["subject"],))[0])
        out.append({"id": row["id"], "detected_at": _iso(row["detected_at"]), "issuer": row["issuer"],
                    "card_name": row["card_name"], "kind": row["kind"], "subject": row["subject"],
                    "subject_label": subject, "old_value": row["old_value"], "new_value": row["new_value"],
                    "source_url": row["source_url"]})
    return {"days": days, "changes": out}


# ── Data health and the source list ──────────────────────────────────────────

def _health() -> list:
    pages, held = repo.latest_pages(), repo.held_terms()
    values = repo.latest_terms()
    clauses = repo.current_clauses()
    out = []
    for source in sources.list_sources():
        key = source["card_key"]
        marketing, terms = pages.get((key, "marketing")), pages.get((key, "terms"))
        mine = [row for row in values if row["card_key"] == key]
        out.append({
            "card_key": key, "issuer": source["issuer"], "card_name": source["card_name"], "tier": source["tier"],
            "marketing_url": source["marketing_url"], "terms_url": source["terms_url"],
            "is_active": source["is_active"], "is_builtin": source["is_builtin"],
            "last_read_at": _iso(marketing["fetched_at"]) if marketing else None,
            "card_page": ({"status": marketing["status"], "error": marketing["error"]} if marketing else None),
            "terms_page": ({"status": terms["status"], "error": terms["error"], "url": terms["url"]} if terms else None),
            "values": len(mine),
            "values_from_table": sum(row["source_kind"] == "terms" for row in mine),
            "clauses": sum(clause["card_key"] == key for clause in clauses),
            "held": [{"term": row["term"], "label": TERMS.get(row["term"], (row["term"],))[0],
                      "reason": row["held_reason"]} for row in held if row["card_key"] == key],
        })
    return out


@router.get("/health")
def health(user: dict = Depends(get_current_user)):
    """For each card on the list: whether its pages were read and what was held back."""
    rows = _health()
    active = [row for row in rows if row["is_active"]]
    return {
        "last_attempt": _iso(repo.last_run_at()),
        "refreshing": monitor.is_refreshing(),
        "cards": rows,
        "summary": {
            "active": len(active),
            "read": sum(row["values"] > 0 for row in active),
            "full_table": sum(row["values_from_table"] > 0 for row in active),
            "not_read": sum(row["values"] == 0 for row in active),
            "held": sum(len(row["held"]) for row in active),
        },
    }


class SourceRequest(BaseModel):
    issuer: str = Field(max_length=100)
    card_name: str = Field(max_length=200)
    tier: str
    marketing_url: str = Field(max_length=2000)
    terms_url: str = Field(default="", max_length=2000)


class SourceUpdate(BaseModel):
    is_active: bool


def require_operator(user: dict = Depends(require_admin)) -> dict:
    """
    Who may change the list of competitor cards. The list, and the figures read from it, are shared by
    every organisation on the service, so one organisation's administrator must not be able to change
    what another sees. With a single organisation its administrators run the list; once there are
    several, only the service's own administrator (ADMIN_EMAIL) does.
    """
    operator = get_settings().admin_email
    if (operator and user["email"].lower() == operator) or len(list_orgs()) <= 1:
        return user
    raise HTTPException(403, "The competitor list is shared by every organisation on this service, "
                             "so only the service operator can change it.")


@router.post("/sources")
def add_source(body: SourceRequest, user: dict = Depends(require_operator)):
    try:
        source = sources.add_source(body.issuer, body.card_name, body.tier, body.marketing_url, body.terms_url)
    except sources.SourceError as error:
        raise HTTPException(400, str(error)) from None
    log_action(user["id"], user["email"], "add_market_source", "market_source", source["card_key"],
               f"{source['issuer']} {source['card_name']}: {source['marketing_url']}")
    return source


@router.post("/sources/{card_key}/active")
def update_source(card_key: str, body: SourceUpdate, user: dict = Depends(require_operator)):
    source = sources.set_active(card_key, body.is_active)
    if source is None:
        raise HTTPException(404, "That card is not on the list.")
    log_action(user["id"], user["email"], "resume_market_source" if body.is_active else "pause_market_source",
               "market_source", card_key, f"{source['issuer']} {source['card_name']}")
    return source
