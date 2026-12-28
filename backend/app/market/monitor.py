"""
Live competitor pricing for the pricing benchmarks.

Fetches the public product pages of comparable credit cards, pulls the headline
pricing terms out with fixed regular expressions, and stores every observation
(with the exact text it was read from) so a benchmark can be traced back to
its source page and fetch time.

Design rules, in line with the rest of the pricing engine:
  - No model call anywhere. Fetching is a network job; extraction is regex.
  - A value is used only if it passes a plausibility check. A page that cannot
    be read, or a number that looks wrong, is recorded as a failure and never
    silently turned into a benchmark.
  - Live data only ever replaces the *market* benchmarks (typical APR range,
    comparable-card labels, flat cash-back range). Regulatory constants and
    the fee-cap arithmetic in pricing/optimizer.py are never touched.
  - If too few competitor pages can be read for a tier, that tier keeps the
    static table and the output says so.
"""

import copy
import logging
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from bs4 import BeautifulSoup
from sqlalchemy import func, insert, select

from backend.app.platform import jobs
from backend.app.platform.db import all_rows, tx
from backend.app.platform.http import FetchError, fetch
from backend.app.platform.schema import market_pricing

log = logging.getLogger("complyline.market")

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
}
MAX_PAGE_BYTES = 8 * 1024 * 1024   # hard cap on a downloaded page
FETCH_TIMEOUT = 25                 # seconds per request
POLITE_DELAY = 1.5                 # seconds between requests
MAX_AGE_DAYS = 14                  # observations older than this are not used
STALE_AFTER_HOURS = 24             # auto-refresh when the newest run is older
MIN_CARDS_PER_TIER = 2             # live data replaces a tier only at/above this

# Annual-fee band each tier covers; mirrors TIERS in pricing/optimizer.py.
# A scraped fee outside its card's band is rejected rather than trusted.
TIER_FEE_BANDS = {
    "no_fee": (0, 0),
    "mid_fee": (1, 149),
    "premium": (150, 499),
    "super_premium": (500, 10_000),
}

# Public product pages of the comparable cards, grouped by tier.
COMPETITOR_CARDS = [
    {"key": "chase_freedom_unlimited", "issuer": "Chase", "name": "Chase Freedom Unlimited", "tier": "no_fee",
     "url": "https://creditcards.chase.com/cash-back-credit-cards/freedom/unlimited"},
    {"key": "citi_double_cash", "issuer": "Citi", "name": "Citi Double Cash", "tier": "no_fee",
     "url": "https://www.citi.com/credit-cards/citi-double-cash-credit-card"},
    {"key": "wells_fargo_active_cash", "issuer": "Wells Fargo", "name": "Wells Fargo Active Cash", "tier": "no_fee",
     "url": "https://creditcards.wellsfargo.com/active-cash-credit-card/"},
    {"key": "discover_it_cash_back", "issuer": "Discover", "name": "Discover it Cash Back", "tier": "no_fee",
     "url": "https://www.discover.com/credit-cards/cash-back/it-card.html"},
    {"key": "capital_one_quicksilver", "issuer": "Capital One", "name": "Capital One Quicksilver", "tier": "no_fee",
     "url": "https://www.capitalone.com/credit-cards/quicksilver/"},
    {"key": "chase_sapphire_preferred", "issuer": "Chase", "name": "Chase Sapphire Preferred", "tier": "mid_fee",
     "url": "https://creditcards.chase.com/rewards-credit-cards/sapphire/preferred"},
    {"key": "capital_one_venture", "issuer": "Capital One", "name": "Capital One Venture", "tier": "mid_fee",
     "url": "https://www.capitalone.com/credit-cards/venture/"},
    {"key": "wells_fargo_autograph_journey", "issuer": "Wells Fargo", "name": "Wells Fargo Autograph Journey", "tier": "mid_fee",
     "url": "https://creditcards.wellsfargo.com/autograph-journey-visa-credit-card/"},
    {"key": "capital_one_venture_x", "issuer": "Capital One", "name": "Capital One Venture X", "tier": "premium",
     "url": "https://www.capitalone.com/credit-cards/venture-x/"},
    {"key": "amex_gold", "issuer": "American Express", "name": "Amex Gold", "tier": "premium",
     "url": "https://www.americanexpress.com/us/credit-cards/card/gold-card/"},
    {"key": "chase_united_quest", "issuer": "Chase", "name": "Chase United Quest", "tier": "premium",
     "url": "https://creditcards.chase.com/travel-credit-cards/united/united-quest"},
    {"key": "chase_sapphire_reserve", "issuer": "Chase", "name": "Chase Sapphire Reserve", "tier": "super_premium",
     "url": "https://creditcards.chase.com/rewards-credit-cards/sapphire/reserve"},
    {"key": "amex_platinum", "issuer": "American Express", "name": "Amex Platinum", "tier": "super_premium",
     "url": "https://www.americanexpress.com/us/credit-cards/card/platinum/"},
    {"key": "chase_united_club", "issuer": "Chase", "name": "Chase United Club", "tier": "super_premium",
     "url": "https://creditcards.chase.com/travel-credit-cards/united/club-infinite"},
]


# ─────────────────────────────────────────────────────────────────────────────
# Fetch
# ─────────────────────────────────────────────────────────────────────────────

def fetch_page(url: str, retries: int = 2):
    """Download a page and return (visible_text, error). error is None on success."""
    try:
        body = fetch(url, headers=HEADERS, timeout=FETCH_TIMEOUT, max_bytes=MAX_PAGE_BYTES, retries=retries).body
    except FetchError as e:
        return "", e.message

    try:
        soup = BeautifulSoup(body.decode("utf-8", errors="replace"), "html.parser")
        for tag in soup.find_all(["script", "style", "noscript", "template"]):
            tag.decompose()
        text = soup.get_text(" ", strip=True)
    except Exception as e:  # malformed markup
        return "", f"parse failed: {type(e).__name__}"

    if len(text) < 500:
        return "", "page returned almost no text (JavaScript-rendered, redirected or blocking)"
    return text, None


# ─────────────────────────────────────────────────────────────────────────────
# Extraction (regex only)
# ─────────────────────────────────────────────────────────────────────────────

_PCT = r"(\d{1,2}\.\d{1,2})\s?%"

_APR_RANGE_PATTERNS = [
    # "19.99% - 28.99% variable APR" / "18.99% to 28.99% variable APR"
    re.compile(_PCT + r"\s*(?:-|to)\s*" + _PCT + r"\s*\(?(?:standard\s+)?variable\)?\s*(?:purchase\s+)?APR", re.I),
    # "a variable APR of 18.49%-27.99%" / "variable APR will be 18.24% to 28.24%"
    re.compile(r"variable APR (?:of|will be|is)\s*" + _PCT + r"\s*(?:-|to)\s*" + _PCT, re.I),
]
# "your variable APR will be 18.99%, 24.99% or 28.99%"
_APR_LIST_PATTERN = re.compile(
    r"variable APR (?:of|will be|is)\s*((?:\d{1,2}\.\d{1,2}\s?%\s*,\s*)+\d{1,2}\.\d{1,2}\s?%?\s*,?\s*or\s*\d{1,2}\.\d{1,2}\s?%)",
    re.I)

_FEE_PATTERNS = [
    # "The annual fee for the Gold Card is $325"
    re.compile(r"annual fee (?:for [^.$]{0,90}?)?is \$(\d{1,3}(?:,\d{3})?)", re.I),
    # "Annual fee $395" / "Annual fee: $95"
    re.compile(r"annual fee:?\s*\$(\d{1,3}(?:,\d{3})?)", re.I),
    # "$95 annual fee" / "$0 annual fee"
    re.compile(r"\$(\d{1,3}(?:,\d{3})?) annual fee", re.I),
]
# "no annual fee" used as a statement about this card, not a navigation link
# to a category page ("No Annual Fee (14)", "No Annual Fee page", "...cards").
_NO_FEE_PATTERN = re.compile(
    r"\bno annual fee\b(?!\s*(?:\(\d+\)|page|cards?\b|credit cards?\b|0%))", re.I)

_REWARDS_PATTERNS = [
    re.compile(r"unlimited (\d(?:\.\d{1,2})?)% cash (?:back|rewards)", re.I),
    re.compile(r"(\d(?:\.\d{1,2})?)% cash (?:back|rewards) on (?:all|every) purchases?", re.I),
    re.compile(r"(\d(?:\.\d{1,2})?)% (?:or more )?on (?:all|every) purchases?", re.I),
]
# Only flat-rate cards count: "1% on all OTHER purchases" is the base rate of a
# category card and would understate the flat cash-back benchmark.


def _normalize(text: str) -> str:
    """Flatten whitespace and dashes, and drop formula tooltips that some
    issuers embed inside the rate (e.g. 'Min. of (7.00+11.49) and 29.99')."""
    t = text.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-").replace("\xa0", " ")
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"Min\. of \([^)]{0,40}\) and \d{1,2}\.\d{1,2}\s*", "", t)
    t = re.sub(r"(\d)\s+%", r"\1%", t)
    return t


def _snippet(text: str, start: int, end: int, pad: int = 90) -> str:
    return text[max(0, start - pad):min(len(text), end + pad)].strip()


def _extract_apr(text: str):
    """Return (low, high, evidence) for the standard purchase APR, or (None, None, None)."""
    candidates = []
    for pat in _APR_RANGE_PATTERNS:
        for m in pat.finditer(text):
            candidates.append((m.start(), float(m.group(1)), float(m.group(2)), _snippet(text, m.start(), m.end())))
    for m in _APR_LIST_PATTERN.finditer(text):
        nums = [float(x) for x in re.findall(r"\d{1,2}\.\d{1,2}", m.group(1))]
        if len(nums) >= 2:
            candidates.append((m.start(), min(nums), max(nums), _snippet(text, m.start(), m.end())))
    for _, lo, hi, ev in sorted(candidates, key=lambda c: c[0]):
        # plausible revolving purchase APR; rejects intro rates and garbage
        if 8.0 <= lo <= hi <= 36.0 and (hi - lo) <= 20.0:
            return lo, hi, ev
    return None, None, None


def _extract_annual_fee(text: str, tier: str):
    """Return (fee, evidence, problem). The fee must fall inside the card's tier band."""
    lo, hi = TIER_FEE_BANDS[tier]
    seen_out_of_band = None
    for pat in _FEE_PATTERNS:
        for m in pat.finditer(text):
            fee = float(m.group(1).replace(",", ""))
            if lo <= fee <= hi:
                return fee, _snippet(text, m.start(), m.end()), None
            if fee > 0 and seen_out_of_band is None:
                seen_out_of_band = fee
    if lo == 0:
        m = _NO_FEE_PATTERN.search(text)
        if m:
            return 0.0, _snippet(text, m.start(), m.end()), None
    if seen_out_of_band is not None:
        return None, None, (f"page shows a ${seen_out_of_band:,.0f} annual fee, outside the "
                            f"${lo:,.0f}-${hi:,.0f} band expected for this card; needs review")
    return None, None, None


def _extract_rewards(text: str):
    for pat in _REWARDS_PATTERNS:
        m = pat.search(text)
        if m:
            rate = float(m.group(1))
            if 0.5 <= rate <= 6.0:
                return rate, _snippet(text, m.start(), m.end())
    return None, None


def extract_card_pricing(raw_text: str, tier: str) -> dict:
    """Pull headline pricing out of a product page. Pure function, no network."""
    text = _normalize(raw_text)
    apr_lo, apr_hi, apr_ev = _extract_apr(text)
    fee, fee_ev, fee_problem = _extract_annual_fee(text, tier)
    rewards, rewards_ev = _extract_rewards(text)
    evidence = {}
    if apr_ev:
        evidence["purchase_apr"] = apr_ev
    if fee_ev:
        evidence["annual_fee"] = fee_ev
    if rewards_ev:
        evidence["base_rewards_rate"] = rewards_ev
    return {
        "purchase_apr_low": apr_lo,
        "purchase_apr_high": apr_hi,
        "annual_fee": fee,
        "base_rewards_rate": rewards,
        "evidence": evidence,
        "problem": fee_problem,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Storage — every observation is kept, so past benchmarks stay auditable
# ─────────────────────────────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


REFRESH_JOB = "market.refresh"
REFRESH_KEY = "market.refresh"

_refresh_lock = threading.Lock()


def is_refreshing() -> bool:
    """True while a refresh is waiting in the job queue or running."""
    return _refresh_lock.locked() or jobs.is_active(REFRESH_KEY)


def request_refresh() -> bool:
    """Queue a refresh unless one is already waiting or running. Returns whether one was queued."""
    _, created = jobs.enqueue(REFRESH_JOB, dedupe_key=REFRESH_KEY)
    return created


def refresh_market_data(fetch: Callable = fetch_page, delay: float = POLITE_DELAY,
                        cards: Optional[list] = None) -> dict:
    """Fetch every competitor page once and store the observations.

    Safe to call from a background thread; a second call while one is running
    returns immediately. Returns a summary of the run.
    """
    if not _refresh_lock.acquire(blocking=False):
        return {"started": False, "reason": "a refresh is already running"}
    run_id = uuid.uuid4().hex
    rows = []
    try:
        cards = cards if cards is not None else COMPETITOR_CARDS
        last_host = None
        for card in cards:
            host = card["url"].split("/")[2]
            if delay and last_host is not None:
                # longer pause when hitting the same site twice in a row
                time.sleep(delay * (2 if host == last_host else 1))
            last_host = host

            text, error = fetch(card["url"])
            data = {"purchase_apr_low": None, "purchase_apr_high": None, "annual_fee": None,
                    "base_rewards_rate": None, "evidence": {}, "problem": None}
            if not error:
                data = extract_card_pricing(text, card["tier"])
            has_apr = data["purchase_apr_low"] is not None
            has_fee = data["annual_fee"] is not None
            if error:
                status = "failed"
            elif has_apr and has_fee:
                status = "ok"
            elif has_apr or has_fee:
                status = "partial"
                error = data["problem"] or ("purchase APR not shown in the page text" if not has_apr
                                             else "annual fee not shown in the page text")
            else:
                status = "failed"
                error = data["problem"] or "page loaded but no pricing terms could be read from it"
            rows.append(dict(
                id=uuid.uuid4().hex, run_id=run_id, card_key=card["key"], issuer=card["issuer"],
                card_name=card["name"], tier=card["tier"], source_url=card["url"], fetched_at=_now(),
                status=status, error=error or "", purchase_apr_low=data["purchase_apr_low"],
                purchase_apr_high=data["purchase_apr_high"], annual_fee=data["annual_fee"],
                base_rewards_rate=data["base_rewards_rate"], evidence=data["evidence"] or {},
            ))
            log.info("market fetch %s: %s %s", card["key"], status, error or "")

        if rows:
            with tx() as conn:
                conn.execute(insert(market_pricing), rows)
    finally:
        _refresh_lock.release()

    counts = {"ok": 0, "partial": 0, "failed": 0}
    for r in rows:
        counts[r["status"]] += 1
    return {"started": True, "run_id": run_id, "cards": len(rows), **counts}


def latest_observations() -> list:
    """Most recent attempt per card, in the configured order."""
    latest = (select(market_pricing.c.card_key, func.max(market_pricing.c.fetched_at).label("latest"))
              .group_by(market_pricing.c.card_key).subquery())
    with tx() as conn:
        rows = all_rows(conn.execute(select(market_pricing).join(
            latest, (latest.c.card_key == market_pricing.c.card_key)
            & (latest.c.latest == market_pricing.c.fetched_at))))
    by_key = {}
    for row in rows:
        row["evidence"] = row.get("evidence") or {}
        by_key[row["card_key"]] = row
    return [by_key[c["key"]] for c in COMPETITOR_CARDS if c["key"] in by_key]


def last_run_at() -> Optional[str]:
    with tx() as conn:
        latest = conn.execute(select(func.max(market_pricing.c.fetched_at))).scalar()
    return latest.isoformat() if latest else None


def needs_refresh() -> bool:
    last = last_run_at()
    if not last:
        return True
    return _now() - datetime.fromisoformat(last) > timedelta(hours=STALE_AFTER_HOURS)


# ─────────────────────────────────────────────────────────────────────────────
# Turning observations into tier benchmarks
# ─────────────────────────────────────────────────────────────────────────────

def _fmt_pct(v: float) -> float:
    return round(float(v), 2)


def build_live_tiers(static_tiers: dict, observations: Optional[list] = None,
                     now: Optional[datetime] = None):
    """Overlay fresh competitor observations on the static tier table.

    Returns (tiers, source). `tiers` has the same shape as the static table.
    `source` explains, tier by tier, which benchmarks are live and which fell
    back to the static table, and lists the cards and pages behind them.
    """
    now = now or _now()
    observations = latest_observations() if observations is None else observations
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    fresh = [o for o in observations
             if o["status"] in ("ok", "partial") and datetime.fromisoformat(o["fetched_at"]) >= cutoff]

    tiers = copy.deepcopy(static_tiers)
    per_tier = {}
    any_live = False
    for tier, spec in tiers.items():
        obs = [o for o in fresh if o["tier"] == tier]
        apr = [o for o in obs if o["purchase_apr_low"] is not None]
        fees = [o for o in obs if o["annual_fee"] is not None]
        rewards = [o for o in obs if o["base_rewards_rate"] is not None]
        info = {"purchase_apr": "static", "comparables": "static", "cash_back": "static",
                "cards_used": [o["card_name"] for o in obs]}

        if len(apr) >= MIN_CARDS_PER_TIER:
            spec["purchase_apr_typical"] = (
                _fmt_pct(min(o["purchase_apr_low"] for o in apr)),
                _fmt_pct(max(o["purchase_apr_high"] for o in apr)),
            )
            info["purchase_apr"] = f"live ({len(apr)} cards)"
            any_live = True

        if fees:
            # live-verified cards lead, with their fee as read from the page
            labels = []
            for o in sorted(fees, key=lambda o: o["purchase_apr_low"] is None):
                labels.append(o["card_name"] if o["annual_fee"] == 0
                              else f"{o['card_name']} (${o['annual_fee']:,.0f})")
            live_names = {o["card_name"] for o in fees}
            for label in spec["comparables"]:
                if not any(label.startswith(n) for n in live_names):
                    labels.append(label)
            spec["comparables"] = labels
            info["comparables"] = f"live ({len(fees)} cards)"
            any_live = True

        if tier == "no_fee" and len(rewards) >= MIN_CARDS_PER_TIER:
            spec["cash_back_typical"] = (
                _fmt_pct(min(o["base_rewards_rate"] for o in rewards)),
                _fmt_pct(max(o["base_rewards_rate"] for o in rewards)),
            )
            info["cash_back"] = f"live ({len(rewards)} cards)"
            any_live = True

        per_tier[tier] = info

    newest = max((o["fetched_at"] for o in fresh), default=None)
    source = {
        "mode": "live" if any_live else "static",
        "as_of": newest,
        "last_attempt": max((o["fetched_at"] for o in observations), default=None),
        "cards_read": len(fresh),
        "cards_configured": len(COMPETITOR_CARDS),
        "per_tier": per_tier,
        "note": (
            "Market benchmarks are read from competitors' public product pages by fixed "
            "pattern matching (no model). Each value is stored with the page text it came "
            "from. Tiers with fewer than "
            f"{MIN_CARDS_PER_TIER} readable cards fall back to the static table. Published "
            "rates are offer ranges, not the rates issuers actually book."
        ),
    }
    return tiers, source
