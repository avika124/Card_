"""The daily read of every card on the source list.

For each card: fetch its public page, find and fetch its rates-and-fees page, keep an
exact copy of both, read every priced term and every clause, check the values, store
them, and record what changed since the last read. Then take the day's statistics and
tell reviewers about the changes.

Nothing here calls a model. A value that fails a check is stored as "held" with the
reason, shown on the data health screen, and kept out of every statistic.
"""
from __future__ import annotations

import io
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Optional
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from sqlalchemy import insert

from backend.app.identity.repo import REVIEWER_ROLES, list_orgs
from backend.app.market import disclosure, monitor, repo, sources, wording
from backend.app.market.disclosure import TERMS
from backend.app.platform.audit import SYSTEM_USER, log_action, notify_roles
from backend.app.platform.db import new_id, now, tx
from backend.app.platform.http import FetchError, fetch
from backend.app.platform.schema import market_pricing

log = logging.getLogger("complyline.market")

RUN_BUDGET_SECONDS = 20 * 60     # cards not reached in this time are recorded as not read
MAX_PDF_PAGES = 12
MAX_TERMS_LINKS = 2              # candidate rates-and-fees links followed per card

# Link text issuers use for the rates-and-fees page, best first.
_TERMS_LINKS = [
    re.compile(r"pricing\s*(?:&|and)\s*terms|important credit terms|rates\s*(?:&|and)\s*fees", re.I),
    re.compile(r"rates,? fees|interest rates and (?:interest )?charges|terms\s*(?:&|and)\s*conditions", re.I),
]

# The most a value may move between two reads before it is held for a second read to confirm.
_MAX_STEP = {"percent": 5.0, "months": 9.0, "days": 5.0}


@dataclass
class Doc:
    url: str
    text: str = ""
    links: list = field(default_factory=list)      # (link text, absolute address)
    error: str = ""


def read_document(url: str) -> Doc:
    """Fetch a web page or a PDF and return its text and, for a page, its links."""
    try:
        page = fetch(url, headers=monitor.HEADERS, timeout=monitor.FETCH_TIMEOUT,
                     max_bytes=monitor.MAX_PAGE_BYTES, retries=1)
    except FetchError as error:
        return Doc(url, error=error.message)

    if page.body[:5] == b"%PDF-" or "application/pdf" in page.content_type.lower():
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(page.body))
            text = " ".join((sheet.extract_text() or "") for sheet in reader.pages[:MAX_PDF_PAGES])
        except Exception as error:      # a damaged or protected file
            return Doc(page.url, error=f"the PDF could not be read ({type(error).__name__})")
        if len(text) < 200:
            return Doc(page.url, error="the PDF has no readable text")
        return Doc(page.url, text=text)

    try:
        soup = BeautifulSoup(page.body.decode("utf-8", errors="replace"), "html.parser")
        links = [(anchor.get_text(" ", strip=True)[:120], urljoin(page.url, anchor["href"]))
                 for anchor in soup.find_all("a", href=True)]
        for tag in soup.find_all(["script", "style", "noscript", "template"]):
            tag.decompose()
        text = soup.get_text(" ", strip=True)
    except Exception as error:          # malformed markup
        return Doc(page.url, error=f"the page could not be parsed ({type(error).__name__})")
    if len(text) < 500:
        return Doc(page.url, links=links,
                   error="page returned almost no text (JavaScript-rendered, redirected or blocking)")
    return Doc(page.url, text=text, links=links)


def _site(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return ".".join(host.split(".")[-2:])


def terms_links(doc: Doc) -> list:
    """Addresses on a card's page that look like its rates-and-fees page, best first.

    Only links to the issuer's own site are followed.
    """
    found = []
    for rank, pattern in enumerate(_TERMS_LINKS):
        for label, href in doc.links:
            if not href.lower().startswith("https://") or _site(href) != _site(doc.url):
                continue
            href = href.split("#")[0]
            if href.rstrip("/") == doc.url.rstrip("/"):
                continue
            same_page = [address for _, address in found if address.split("?")[0] == href.split("?")[0]]
            if pattern.search(label) and not same_page:
                found.append((rank, href))
    return [href for _, href in sorted(found, key=lambda item: item[0])][:MAX_TERMS_LINKS]


def _fresh(row: dict) -> bool:
    """Whether a stored figure is recent enough to stay in use."""
    return datetime.fromisoformat(str(row["fetched_at"])) >= now() - timedelta(days=repo.MAX_AGE_DAYS)


def _interleave(cards: list) -> list:
    """Order the cards so that two requests to the same site are as far apart as possible."""
    by_site = {}
    for card in cards:
        by_site.setdefault(_site(card["marketing_url"]), []).append(card)
    out = []
    while any(by_site.values()):
        for queue in by_site.values():
            if queue:
                out.append(queue.pop(0))
    return out


class _Pacer:
    """Waits between requests, and longer between two requests to the same site."""

    def __init__(self, delay: float):
        self.delay, self.last = delay, None

    def wait(self, url: str) -> None:
        site = _site(url)
        if self.delay and self.last is not None:
            time.sleep(self.delay * (2 if site == self.last else 1))
        self.last = site


def show(term: str, value: float) -> str:
    """A value as a person reads it."""
    unit = TERMS[term][1]
    if unit == "percent":
        return f"{value:g}%"
    if unit == "usd":
        return "none" if value == 0 else f"${value:,.2f}".replace(".00", "")
    if unit == "share":
        return "applies" if value else "none"
    return f"{value:g} {unit}"


def check_values(tier: str, values: dict, last_ok: dict, last_held: dict) -> tuple:
    """Split what was read into values to use and values to hold back.

    `values` is {term: value}. `last_ok` and `last_held` are the card's previous accepted
    and held values. Returns ({term: value}, {term: reason}).
    """
    held = {}
    for term, value in values.items():
        _, _, _, low, high = TERMS[term]
        if not low <= value <= high:
            held[term] = f"read as {show(term, value)}, outside the plausible {show(term, low)} to {show(term, high)}"
    for prefix in ("purchase_apr", "bt_apr"):
        low, high = values.get(f"{prefix}_low"), values.get(f"{prefix}_high")
        if low is not None and high is not None and low > high:
            held[f"{prefix}_low"] = held[f"{prefix}_high"] = "the lowest rate read is above the highest"
    fee = values.get("annual_fee")
    if fee is not None and "annual_fee" not in held:
        band_low, band_high = monitor.TIER_FEE_BANDS[tier]
        if not band_low <= fee <= band_high:
            held["annual_fee"] = (f"read as {show('annual_fee', fee)}, which does not fit this card's tier "
                                  f"(${band_low:,} to ${band_high:,})")
    for term, value in values.items():
        if term in held or term not in last_ok:
            continue
        before, unit = last_ok[term], TERMS[term][1]
        step = abs(value - before)
        limit = max(20.0, 0.5 * before) if unit == "usd" else _MAX_STEP.get(unit)
        if limit is not None and step > limit and last_held.get(term) != value:
            held[term] = (f"changed from {show(term, before)} to {show(term, value)} since the last read; "
                          "held until a second read confirms it")
    return {term: value for term, value in values.items() if term not in held}, held


def _read_card(run_id: str, source: dict, read: Callable, pacer: _Pacer, prior_ok: dict, prior_held: dict) -> dict:
    key, tier = source["card_key"], source["tier"]
    stamp = now()

    pacer.wait(source["marketing_url"])
    marketing = read(source["marketing_url"])
    repo.save_page(run_id, key, "marketing", source["marketing_url"], marketing.text or None, marketing.error)
    headline = monitor.extract_card_pricing(marketing.text, tier) if marketing.text else None

    # The rates-and-fees table: on a page named by the administrator, on the card's own page,
    # or behind a link on the card's page.
    table, table_url, table_text, table_problem = None, "", None, ""
    if source["terms_url"]:
        candidates = [source["terms_url"]]
    elif marketing.text and disclosure.read(marketing.text) is not None:
        table, table_url, table_text = disclosure.read(marketing.text), marketing.url, marketing.text
        candidates = []
    else:
        candidates = terms_links(marketing)
        if not candidates:
            table_problem = ("the card's page could not be read" if not marketing.text
                             else "no link to a rates and fees page was found on the card's page")
    for address in candidates:
        pacer.wait(address)
        doc = read(address)
        if doc.error.startswith("blocked") and pacer.delay:
            time.sleep(pacer.delay * 4)         # some sites refuse the odd request; ask once more, later
            doc = read(address)
        table_url = address
        if doc.error:
            table_problem = doc.error
            continue
        table_text = doc.text
        table = disclosure.read(doc.text)
        if table is not None:
            table_problem = ""
            break
        table_problem = "that page has no rates and fees table that could be read (it may be filled in by scripts)"
    if table is not None and not table.terms:
        table_problem = "a rates and fees table was found but no values could be read from it"
    repo.save_page(run_id, key, "terms", table_url, table_text, table_problem)

    # What was read, and where from. The table wins over the card's page for the same term.
    read_values = {}
    if headline:
        for term in ("purchase_apr_low", "purchase_apr_high", "annual_fee", "base_rewards_rate"):
            if headline.get(term) is not None:
                evidence = headline["evidence"].get("purchase_apr" if term.startswith("purchase_apr") else term, "")
                read_values[term] = (float(headline[term]), evidence, "marketing", marketing.url)
    if table is not None:
        for term, (value, evidence) in table.terms.items():
            read_values[term] = (value, evidence, "terms", table_url)

    # A day on which the table cannot be read must not swap its figures for the card page's
    # headline ones (the two can differ slightly): the last table figure stays in use until it
    # is too old to trust.
    prior = prior_ok.get(key, {})
    kept = {term: row for term, row in prior.items() if row["source_kind"] == "terms" and _fresh(row)}
    if table is None:
        read_values = {term: item for term, item in read_values.items() if term not in kept}

    last_ok = {term: row["value"] for term, row in prior.items()}
    last_held = {term: row["value"] for term, row in prior_held.get(key, {}).items()
                 if term not in prior or row["fetched_at"] > prior[term]["fetched_at"]}
    accepted, held = check_values(tier, {term: item[0] for term, item in read_values.items()}, last_ok, last_held)
    repo.save_terms([{
        "id": new_id(), "run_id": run_id, "card_key": key, "issuer": source["issuer"],
        "card_name": source["card_name"], "tier": tier, "term": term, "value": value, "evidence": evidence[:1000],
        "source_kind": kind, "source_url": address, "status": "held" if term in held else "ok",
        "held_reason": held.get(term, ""), "fetched_at": stamp,
    } for term, (value, evidence, kind, address) in read_values.items()])

    changes = [{"kind": "price", "subject": term, "old_value": show(term, last_ok[term]),
                "new_value": show(term, value), "source_url": read_values[term][3]}
               for term, value in accepted.items()
               # A figure is compared only with the last one read from the same kind of page.
               if term in last_ok and prior[term]["source_kind"] == read_values[term][2]
               and abs(last_ok[term] - value) > 1e-9]
    clauses = 0
    if table is not None:
        found = wording.clauses_from_rows(table.rows)
        clauses += len(found)
        changes += [dict(change, kind="wording", source_url=table_url)
                    for change in repo.replace_clauses(source, "terms", table_url, found)]
    if marketing.text:
        found = wording.clauses_from_marketing(marketing.text)
        clauses += len(found)
        changes += [dict(change, kind="wording", source_url=marketing.url)
                    for change in repo.replace_clauses(source, "marketing", marketing.url, found)]
    repo.save_changes([{
        "id": new_id(), "run_id": run_id, "detected_at": stamp, "card_key": key, "issuer": source["issuer"],
        "card_name": source["card_name"], **change} for change in changes])

    # The pricing check reads its benchmarks from this table, so both screens rest on the same read.
    in_use = {**({term: row["value"] for term, row in kept.items()} if table is None else {}), **accepted}
    has_apr, has_fee = "purchase_apr_low" in in_use, "annual_fee" in in_use
    if has_apr and has_fee:
        status, problem = "ok", ""
    elif has_apr or has_fee:
        status = "partial"
        problem = (headline or {}).get("problem") or ("purchase APR could not be read" if not has_apr
                                                      else "annual fee could not be read")
    else:
        status = "failed"
        problem = marketing.error or (headline or {}).get("problem") or "no pricing terms could be read for this card"
    wording_of = {**({term: row["evidence"] for term, row in kept.items()} if table is None else {}),
                  **{term: read_values[term][1] for term in accepted}}
    evidence = {name: wording_of[term] for name, term in (
        ("purchase_apr", "purchase_apr_low"), ("annual_fee", "annual_fee"), ("base_rewards_rate", "base_rewards_rate"))
        if wording_of.get(term)}
    with tx() as conn:
        conn.execute(insert(market_pricing).values(
            id=uuid.uuid4().hex, run_id=run_id, card_key=key, issuer=source["issuer"], card_name=source["card_name"],
            tier=tier, source_url=source["marketing_url"], fetched_at=stamp, status=status, error=problem,
            purchase_apr_low=in_use.get("purchase_apr_low"), purchase_apr_high=in_use.get("purchase_apr_high"),
            annual_fee=in_use.get("annual_fee"), base_rewards_rate=in_use.get("base_rewards_rate"),
            evidence=evidence))
    log.info("market read %s: %s, %d values, %d held, %d clauses", key, status, len(accepted), len(held), clauses)
    return {"status": status, "values": len(accepted), "held": len(held), "clauses": clauses,
            "table": table is not None, "changes": changes}


def _not_reached(run_id: str, source: dict) -> None:
    with tx() as conn:
        conn.execute(insert(market_pricing).values(
            id=uuid.uuid4().hex, run_id=run_id, card_key=source["card_key"], issuer=source["issuer"],
            card_name=source["card_name"], tier=source["tier"], source_url=source["marketing_url"], fetched_at=now(),
            status="failed", error="the run ran out of time before reaching this card", evidence={}))


def _announce(changes: list) -> None:
    """Tell every organisation's reviewers what competitors changed."""
    if not changes:
        return
    lines = []
    for change in changes[:4]:
        subject = (TERMS[change["subject"]][0] if change["kind"] == "price"
                   else wording.CLAUSE_TYPES[change["subject"]][0])
        lines.append(f"{change['card_name']}: {subject} {change['old_value']} → {change['new_value']}"
                     if change["kind"] == "price" else f"{change['card_name']}: reworded “{subject}”")
    more = f" and {len(changes) - 4} more" if len(changes) > 4 else ""
    title = "1 competitor change" if len(changes) == 1 else f"{len(changes)} competitor changes"
    for org in list_orgs():
        notify_roles(org["id"], REVIEWER_ROLES, "market_change", title, "; ".join(lines) + more + ".",
                     link="/market/pricing")
        log_action(SYSTEM_USER, "monitor@system", "market_change_detected", "market", "", "; ".join(lines) + more,
                   org_id=org["id"])


def run(read: Callable = read_document, delay: float = monitor.POLITE_DELAY, cards: Optional[list] = None) -> dict:
    """Read every active card once. A second call while one is running returns at once."""
    if not monitor._refresh_lock.acquire(blocking=False):
        return {"started": False, "reason": "a refresh is already running"}
    run_id = uuid.uuid4().hex
    results, changes = [], []
    try:
        cards = cards if cards is not None else sources.list_sources(active_only=True)
        prior_ok, prior_held = {}, {}
        for row in repo.latest_terms("ok", max_age_days=None):
            prior_ok.setdefault(row["card_key"], {})[row["term"]] = row
        for row in repo.latest_terms("held", max_age_days=3):
            prior_held.setdefault(row["card_key"], {})[row["term"]] = row
        pacer, deadline = _Pacer(delay), time.monotonic() + RUN_BUDGET_SECONDS
        for source in _interleave(cards):
            if time.monotonic() > deadline:
                _not_reached(run_id, source)
                results.append({"status": "failed", "values": 0, "held": 0, "clauses": 0, "table": False})
                continue
            try:
                result = _read_card(run_id, source, read, pacer, prior_ok, prior_held)
            except Exception:           # one card must never stop the others
                log.exception("market read failed for %s", source["card_key"])
                _not_reached(run_id, source)
                result = {"status": "failed", "values": 0, "held": 0, "clauses": 0, "table": False, "changes": []}
            results.append(result)
            changes += [dict(change, card_name=source["card_name"]) for change in result.get("changes", [])]
        repo.snapshot_stats({source["card_key"] for source in sources.list_sources(active_only=True)})
        _announce(changes)
    finally:
        monitor._refresh_lock.release()

    counts = {"ok": 0, "partial": 0, "failed": 0}
    for result in results:
        counts[result["status"]] += 1
    return {"started": True, "run_id": run_id, "cards": len(results), **counts,
            "tables": sum(result["table"] for result in results),
            "values": sum(result["values"] for result in results),
            "held": sum(result["held"] for result in results),
            "clauses": sum(result["clauses"] for result in results), "changes": len(changes)}
