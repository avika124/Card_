"""What the market publishes, as the builder uses it: a starting figure for each field,
and the industry figures shown beside it.

Starting figures are the current median across the cards read for the offer's fee tier.
Where too few cards in the tier publish a term, the median across all cards is used, and
where issuers' pages have not been read at all, a fixed fallback.
"""
import math
import re

from backend.app.market import repo as market
from backend.app.market import sources, wording
from backend.app.offers import rules

MIN_CARDS = 2


def _stats() -> tuple:
    keys = {source["card_key"] for source in sources.list_sources(active_only=True)}
    values = [row for row in market.latest_terms() if row["card_key"] in keys]
    as_of = max((row["fetched_at"] for row in values), default=None)
    return {(stat["tier"], stat["term"]): stat for stat in market.summarise(values)}, as_of


def industry(tier: str) -> dict:
    """field -> the industry figures for it, from the offer's tier where enough cards publish it."""
    stats, as_of = _stats()
    out = {}
    for field, spec in {**rules.PRICING_FIELDS, **rules.FEATURE_FIELDS}.items():
        term = spec[4]
        if not term:
            continue
        for scope in (tier, "all"):
            stat = stats.get((scope, term))
            if stat and stat["cards"] >= MIN_CARDS:
                out[field] = {"median": stat["median"], "low": stat["low"], "high": stat["high"],
                              "cards": stat["cards"], "scope": "tier" if scope == tier else "all"}
                break
    return {"fields": out, "as_of": as_of.isoformat() if hasattr(as_of, "isoformat") else as_of}


def starting_offer(tier: str, card_type: str, name: str, issuer: str) -> dict:
    """A new offer whose figures start at the industry median, kept inside the legal limits."""
    offer = rules.blank(tier, card_type, name, issuer)
    figures = industry(tier)["fields"]
    pricing = offer["pricing"]
    for field in rules.PRICING_FIELDS:
        if field in figures and field not in ("penalty_apr", "annual_fee"):
            pricing[field] = round(figures[field]["median"], 2)
    if tier != "no_fee" and figures.get("annual_fee", {}).get("scope") == "tier":
        pricing["annual_fee"] = round(figures["annual_fee"]["median"], 2)
    # The median is only a starting point: it never starts an offer outside a limit.
    pricing["grace_days"] = max(rules.GRACE_MIN, int(round(pricing["grace_days"])))
    for fee in ("late_fee_max", "returned_payment_fee_max"):
        pricing[fee] = min(pricing[fee], rules.LATE_REPEAT)
    for low, high in (("purchase_apr_low", "purchase_apr_high"), ("bt_apr_low", "bt_apr_high")):
        pricing[high] = max(pricing[low], pricing[high])
    needed = math.ceil(pricing["annual_fee"] / rules.FIRST_YEAR_RATIO / 100) * 100
    pricing["min_credit_line"] = float(max(pricing["min_credit_line"], needed))
    for group in ("intro_purchase", "intro_bt"):
        months = figures.get(f"{group}.months")
        if months:
            offer["features"][group]["months"] = max(rules.INTRO_MIN_MONTHS, int(round(months["median"])))
    if card_type == "cash_back" and "rewards.rate" in figures:
        offer["features"]["rewards"]["rate"] = round(figures["rewards.rate"]["median"], 2)
    elif card_type == "points":
        offer["features"]["rewards"]["rate"] = 1.0
    return offer


_SENTENCE_END = re.compile(r'(?<=[.!?])\s+(?=[A-Z"“])')


def _issuers(text: str, groups: list):
    best = wording.closest(text, groups, limit=1)
    return set(best[0][1]["issuers"]) if best and best[0][0] >= wording.SIMILAR else None


def usage(clause_type: str, text: str, library: dict) -> dict:
    """How many issuers word this clause the same way, from the wording library.

    The library holds issuers' clauses a sentence at a time, so a wording of several
    sentences is used by the issuers who use every one of its sentences.
    """
    entry = library.get(clause_type)
    if not entry or not text:
        return {}
    users = _issuers(text, entry["groups"])
    if users is None:
        users = None
        for sentence in _SENTENCE_END.split(text):
            found = _issuers(sentence, entry["groups"])
            if found is None:
                users = set()
                break
            users = found if users is None else users & found
    return {"issuers": len(users or ()), "of": entry["total"]}


def library() -> dict:
    """clause type -> its wording groups and how many issuers were read for it."""
    clauses = market.current_clauses()
    out = {}
    for key, (_label, _group, kind) in wording.CLAUSE_TYPES.items():
        mine = [clause for clause in clauses if clause["clause_type"] == key]
        if mine:
            total = len({clause["issuer"] for clause in clauses if clause["source_kind"] == kind})
            out[key] = {"groups": wording.group(mine), "total": total}
    return out
