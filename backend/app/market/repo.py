"""Reading and writing the market data: saved pages, priced terms, the wording library,
daily statistics and detected changes."""
from __future__ import annotations

import hashlib
import statistics
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import delete, func, insert, select, update

from backend.app.market import wording
from backend.app.market.disclosure import TERMS
from backend.app.platform.db import all_rows, new_id, now, tx
from backend.app.platform.schema import (
    market_changes,
    market_clauses,
    market_page_copies,
    market_pages,
    market_stats_daily,
    market_terms,
)

MAX_AGE_DAYS = 14           # a value or clause not seen for this long is no longer used
MAX_COPY_CHARS = 300_000    # the stored copy of one page


# ── Pages ────────────────────────────────────────────────────────────────────

def save_page(run_id: str, card_key: str, kind: str, url: str, text: Optional[str], error: str = "") -> None:
    """Record one fetch. The text is stored once per distinct content, under its fingerprint."""
    content_hash = None
    with tx() as conn:
        if text:
            copy = text[:MAX_COPY_CHARS]
            content_hash = hashlib.sha256(copy.encode("utf-8", "replace")).hexdigest()
            if conn.execute(select(market_page_copies.c.content_hash)
                            .where(market_page_copies.c.content_hash == content_hash)).first() is None:
                conn.execute(insert(market_page_copies).values(content_hash=content_hash, text=copy, first_seen_at=now()))
        conn.execute(insert(market_pages).values(
            id=new_id(), run_id=run_id, card_key=card_key, kind=kind, url=url, fetched_at=now(),
            status="ok" if text and not error else "failed", error=(error or "")[:2000],
            content_hash=content_hash))


def latest_pages() -> dict:
    """{(card_key, kind): page row} for the most recent fetch of each page."""
    latest = (select(market_pages.c.card_key, market_pages.c.kind, func.max(market_pages.c.fetched_at).label("latest"))
              .group_by(market_pages.c.card_key, market_pages.c.kind).subquery())
    with tx() as conn:
        rows = all_rows(conn.execute(select(market_pages).join(
            latest, (latest.c.card_key == market_pages.c.card_key) & (latest.c.kind == market_pages.c.kind)
            & (latest.c.latest == market_pages.c.fetched_at))))
    return {(row["card_key"], row["kind"]): row for row in rows}


# ── Priced terms ─────────────────────────────────────────────────────────────

def latest_terms(status: str = "ok", max_age_days: Optional[int] = MAX_AGE_DAYS) -> list:
    """The most recent value of each term for each card, with the given status."""
    conditions = [market_terms.c.status == status]
    if max_age_days is not None:
        conditions.append(market_terms.c.fetched_at >= now() - timedelta(days=max_age_days))
    latest = (select(market_terms.c.card_key, market_terms.c.term, func.max(market_terms.c.fetched_at).label("latest"))
              .where(*conditions).group_by(market_terms.c.card_key, market_terms.c.term).subquery())
    with tx() as conn:
        return all_rows(conn.execute(select(market_terms).join(
            latest, (latest.c.card_key == market_terms.c.card_key) & (latest.c.term == market_terms.c.term)
            & (latest.c.latest == market_terms.c.fetched_at)).where(market_terms.c.status == status)))


def save_terms(rows: list) -> None:
    if rows:
        with tx() as conn:
            conn.execute(insert(market_terms), rows)


def held_terms() -> list:
    """Values held back in the most recent run that read each card."""
    newest = (select(market_terms.c.card_key, func.max(market_terms.c.fetched_at).label("latest"))
              .group_by(market_terms.c.card_key).subquery())
    with tx() as conn:
        return all_rows(conn.execute(
            select(market_terms).join(newest, (newest.c.card_key == market_terms.c.card_key)
                                      & (newest.c.latest == market_terms.c.fetched_at))
            .where(market_terms.c.status == "held").order_by(market_terms.c.card_name, market_terms.c.term)))


# ── Statistics ───────────────────────────────────────────────────────────────

def summarise(values: list) -> list:
    """Median, average and range for each term, per tier and across all tiers.

    `values` are term rows (one per card and term). A flag such as "has a penalty APR" is
    summarised as the share of cards.
    """
    buckets: dict = {}
    for row in values:
        if row["term"] not in TERMS:
            continue
        for tier in (row["tier"], "all"):
            buckets.setdefault((tier, row["term"]), []).append(float(row["value"]))
    out = []
    for (tier, term), numbers in buckets.items():
        out.append({"tier": tier, "term": term, "cards": len(numbers),
                    "median": round(statistics.median(numbers), 4), "mean": round(statistics.fmean(numbers), 4),
                    "low": min(numbers), "high": max(numbers)})
    order = list(TERMS)
    out.sort(key=lambda stat: (stat["tier"], order.index(stat["term"])))
    return out


def snapshot_stats(active_keys: set, today: Optional[date] = None) -> int:
    """Store today's statistics, replacing any taken earlier today."""
    today = today or now().date()
    stats = summarise([row for row in latest_terms() if row["card_key"] in active_keys])
    with tx() as conn:
        conn.execute(delete(market_stats_daily).where(market_stats_daily.c.observed_on == today))
        if stats:
            conn.execute(insert(market_stats_daily), [
                {"observed_on": today, "tier": s["tier"], "term": s["term"], "cards": s["cards"], "median": s["median"],
                 "mean": s["mean"], "low": s["low"], "high": s["high"], "updated_at": now()} for s in stats])
    return len(stats)


def history(term: str, tier: str = "all", days: int = 365) -> list:
    with tx() as conn:
        return all_rows(conn.execute(
            select(market_stats_daily.c.observed_on, market_stats_daily.c.cards, market_stats_daily.c.median,
                   market_stats_daily.c.mean, market_stats_daily.c.low, market_stats_daily.c.high)
            .where(market_stats_daily.c.term == term, market_stats_daily.c.tier == tier,
                   market_stats_daily.c.observed_on >= now().date() - timedelta(days=days))
            .order_by(market_stats_daily.c.observed_on)))


def history_days() -> int:
    with tx() as conn:
        return conn.execute(select(func.count(func.distinct(market_stats_daily.c.observed_on)))).scalar() or 0


# ── Wording ──────────────────────────────────────────────────────────────────

def current_clauses(clause_type: Optional[str] = None, source_kind: Optional[str] = None,
                    card_key: Optional[str] = None) -> list:
    query = select(market_clauses).where(
        market_clauses.c.is_current.is_(True),
        market_clauses.c.last_seen_at >= now() - timedelta(days=MAX_AGE_DAYS))
    if clause_type:
        query = query.where(market_clauses.c.clause_type == clause_type)
    if source_kind:
        query = query.where(market_clauses.c.source_kind == source_kind)
    if card_key:
        query = query.where(market_clauses.c.card_key == card_key)
    with tx() as conn:
        return all_rows(conn.execute(query.order_by(market_clauses.c.issuer, market_clauses.c.card_name)))


def replace_clauses(source: dict, source_kind: str, source_url: str, clauses: list) -> list:
    """Store what a page says now, and return the wording changes since it was last read.

    `clauses` are (clause_type, sentence). A clause seen before keeps its first-seen date;
    one that is no longer on the page stops being current.
    """
    key = source["card_key"]
    before = current_clauses(source_kind=source_kind, card_key=key)
    seen = {}
    for clause_type, sentence in clauses:
        seen.setdefault((clause_type, wording.pattern_hash(sentence)), sentence)
    with tx() as conn:
        existing = {(row.clause_type, row.pattern_hash): row.id for row in conn.execute(
            select(market_clauses.c.id, market_clauses.c.clause_type, market_clauses.c.pattern_hash)
            .where(market_clauses.c.card_key == key, market_clauses.c.source_kind == source_kind))}
        for (clause_type, digest), sentence in seen.items():
            if (clause_type, digest) in existing:
                conn.execute(update(market_clauses).where(market_clauses.c.id == existing[(clause_type, digest)]).values(
                    text=sentence, issuer=source["issuer"], card_name=source["card_name"], source_url=source_url,
                    is_current=True, last_seen_at=now()))
            else:
                conn.execute(insert(market_clauses).values(
                    id=new_id(), card_key=key, issuer=source["issuer"], card_name=source["card_name"],
                    clause_type=clause_type, text=sentence, pattern=wording.pattern(sentence), pattern_hash=digest,
                    source_kind=source_kind, source_url=source_url, is_current=True,
                    first_seen_at=now(), last_seen_at=now()))
        gone = [row_id for pair, row_id in existing.items() if pair not in seen]
        if gone:
            conn.execute(update(market_clauses).where(market_clauses.c.id.in_(gone)).values(is_current=False))

    # A change is a clause type whose wording differs from last time. The first read is a baseline.
    changes = []
    old_by_type, new_by_type = {}, {}
    for row in before:
        old_by_type.setdefault(row["clause_type"], {})[row["pattern_hash"]] = row["text"]
    for (clause_type, digest), sentence in seen.items():
        new_by_type.setdefault(clause_type, {})[digest] = sentence
    for clause_type in sorted(set(old_by_type) & set(new_by_type)):
        old, new = old_by_type[clause_type], new_by_type[clause_type]
        removed = [text for digest, text in old.items() if digest not in new]
        added = [text for digest, text in new.items() if digest not in old]
        if removed and added:
            changes.append({"subject": clause_type, "old_value": removed[0], "new_value": added[0]})
    return changes


# ── Changes ──────────────────────────────────────────────────────────────────

def save_changes(rows: list) -> None:
    if rows:
        with tx() as conn:
            conn.execute(insert(market_changes), rows)


def recent_changes(days: int = 7, limit: int = 200) -> list:
    with tx() as conn:
        return all_rows(conn.execute(
            select(market_changes).where(market_changes.c.detected_at >= now() - timedelta(days=days))
            .order_by(market_changes.c.detected_at.desc()).limit(limit)))


def last_run_at() -> Optional[datetime]:
    with tx() as conn:
        return conn.execute(select(func.max(market_pages.c.fetched_at))).scalar()
