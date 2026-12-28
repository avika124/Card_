"""Regulatory change monitor.

Watches regulator pages for changes in their text. A change is reported to the
organisation's compliance staff; so is a page that could not be read, because a
monitoring gap must never be silent.
"""
import hashlib
import logging
import re
import time
from typing import Optional

from bs4 import BeautifulSoup
from sqlalchemy import insert, select, update

from backend.app.identity.repo import REVIEWER_ROLES, list_orgs
from backend.app.platform.audit import SYSTEM_USER, log_action, notify_roles
from backend.app.platform.db import all_rows, new_id, now, tx
from backend.app.platform.http import FetchError, fetch
from backend.app.platform.schema import reg_watches, users

log = logging.getLogger("complyline.regulations")

POLITE_DELAY_SECONDS = 1.5

HEADERS = {"User-Agent": "Mozilla/5.0 ComplianceMonitorBot/3.0"}

# ── Default regulatory sources to watch ───────────────────────────────────────

DEFAULT_WATCHES = [
    ("udaap",       "https://www.consumerfinance.gov/compliance/supervisory-guidance/unfair-deceptive-abusive-acts-or-practices-udaaps/", "CFPB UDAAP Guidance"),
    ("tila",        "https://www.consumerfinance.gov/rules-policy/regulations/1026/", "CFPB Regulation Z"),
    ("ecoa",        "https://www.consumerfinance.gov/rules-policy/regulations/1002/", "CFPB Regulation B"),
    ("fcra",        "https://www.consumerfinance.gov/rules-policy/regulations/1022/", "CFPB Regulation V"),
    ("collections", "https://www.consumerfinance.gov/rules-policy/regulations/1006/", "CFPB Regulation F"),
    ("scra",        "https://www.consumerfinance.gov/consumer-tools/military-financial-relief/", "CFPB SCRA Guide"),
    ("sr117",       "https://www.federalreserve.gov/supervisionreg/srletters/sr1107.htm", "Fed SR 11-7"),
    ("bsa",         "https://bsaaml.ffiec.gov/manual/Introduction/01", "FFIEC BSA/AML Manual"),
    ("pci",         "https://www.pcisecuritystandards.org/standards/pci-dss/", "PCI DSS Standards"),
    ("general",     "https://www.consumerfinance.gov/rules-policy/final-rules/", "CFPB Final Rules"),
    ("general",     "https://www.fdic.gov/news/financial-institution-letters/", "FDIC FIL Letters"),
    ("general",     "https://www.occ.gov/news-issuances/bulletins/", "OCC Bulletins"),
]


def _fetch_text(url: str, retries: int = 2):
    """Fetch a page and extract its main text.

    Returns (text, error). error is None on success. A network/HTTP failure, or
    a 200 that yields almost no text (JavaScript-rendered page or a bot block),
    returns a non-None error string so the caller can surface it instead of
    silently treating a broken fetch as "nothing changed".
    """
    try:
        fetched = fetch(url, headers=HEADERS, timeout=25, retries=retries)
    except FetchError as e:
        return "", e.message

    try:
        soup = BeautifulSoup(fetched.text(), "html.parser")
        for tag in soup.find_all(["script", "style", "nav", "footer", "aside", "header"]):
            tag.decompose()
        main = soup.find("main") or soup.find("article") or soup.body or soup
        text = main.get_text(separator="\n", strip=True)[:50000]
    except Exception as e:
        return "", f"parse failed: {e}"

    if len(text.strip()) < 200:
        return text, ("returned almost no text — the page is likely JavaScript-rendered "
                      "or blocking the monitor; content cannot be tracked reliably")
    return text, None


# Volatile fragments that change without the underlying rule changing. Stripping
# them before hashing stops cosmetic edits (a footer date, a "last reviewed"
# line) from firing false "regulatory change" alerts.
_VOLATILE_PATTERNS = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),                          # 2026-01-31
    re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b"),                    # 1/31/2026
    re.compile(r"\b(?:january|february|march|april|may|june|july|august|"
               r"september|october|november|december)\s+\d{1,2},?\s+\d{4}\b", re.I),
    re.compile(r"\b(?:page )?last (?:updated|reviewed|modified)[^\n]*", re.I),
]


def _normalize(text: str) -> str:
    """Canonicalize page text for change detection: lowercase, drop dates and
    'last updated' lines, collapse whitespace. Substantive rule changes survive
    this; cosmetic churn does not."""
    t = text.lower()
    for pat in _VOLATILE_PATTERNS:
        t = pat.sub("", t)
    return re.sub(r"\s+", " ", t).strip()


# Bump when the hashing scheme changes. A stored hash without this prefix was
# computed by an older scheme, so it cannot be compared to a new one — the
# caller re-baselines instead of alerting, so a scheme change never fires a
# spurious "regulatory change" alert across every watched source at once.
_HASH_SCHEME = "v2"


def _hash(text: str) -> str:
    return f"{_HASH_SCHEME}:" + hashlib.md5(_normalize(text).encode(), usedforsecurity=False).hexdigest()


# ── Storage ─────────────────────────────────────────────────────────────────

def add_watch(org_id: str, regulation: str, source_url: str, source_name: str, created_by: str) -> str:
    watch_id = new_id()
    with tx() as conn:
        conn.execute(insert(reg_watches).values(
            id=watch_id, org_id=org_id, regulation=regulation, source_url=source_url, source_name=source_name,
            last_content_hash="", created_by=created_by, is_active=True, created_at=now()))
    return watch_id


def get_watches(org_id: str) -> list:
    with tx() as conn:
        return all_rows(conn.execute(
            select(reg_watches).where(reg_watches.c.org_id == org_id, reg_watches.c.is_active.is_(True))
            .order_by(reg_watches.c.regulation, reg_watches.c.source_name)))


def _record_check(watch_id: str, content_hash: str) -> None:
    with tx() as conn:
        conn.execute(update(reg_watches).where(reg_watches.c.id == watch_id).values(
            last_content_hash=content_hash, last_checked=now()))


def seed_default_watches(org_id: str) -> None:
    """Add the standard regulator pages this organisation does not watch yet."""
    with tx() as conn:
        admin_id = conn.execute(select(users.c.id).where(
            users.c.org_id == org_id, users.c.role == "admin").limit(1)).scalar()
    watched = {watch["source_url"] for watch in get_watches(org_id)}
    for regulation, url, name in DEFAULT_WATCHES:
        if url not in watched:
            add_watch(org_id, regulation, url, name, admin_id or SYSTEM_USER)


# ── Checking ────────────────────────────────────────────────────────────────

def check_watch(watch: dict) -> str:
    """Check one watched page. Returns 'changed' | 'unchanged' | 'baseline' | 'error'."""
    url, regulation, name = watch["source_url"], watch["regulation"], watch["source_name"]
    text, error = _fetch_text(url)
    if error:
        notify_roles(watch["org_id"], REVIEWER_ROLES, "reg_monitor_error",
                     f"⚠️ Monitoring gap — {regulation.upper()}",
                     f"Could not check {name}: {error}. This source is NOT being monitored until it is "
                     "reachable again — verify it manually.", link=url)
        log_action(SYSTEM_USER, "monitor@system", "regulatory_monitor_fetch_error", "reg_watch", watch["id"],
                   f"{name}: {error}", org_id=watch["org_id"])
        return "error"

    new_hash = _hash(text)   # _hash normalizes first, so cosmetic churn is ignored
    old_hash = watch.get("last_content_hash") or ""
    _record_check(watch["id"], new_hash)
    # A first check, or a hash from an older scheme that cannot be compared: record
    # a baseline without alerting.
    if not old_hash or not old_hash.startswith(f"{_HASH_SCHEME}:"):
        return "baseline"
    if new_hash == old_hash:
        return "unchanged"

    notify_roles(watch["org_id"], REVIEWER_ROLES, "reg_change",
                 f"⚠️ Regulatory Change Detected — {regulation.upper()}",
                 f"Changes detected on {name}. Review your approved materials for compliance with updated "
                 f"{regulation.upper()} guidance.", link=url)
    log_action(SYSTEM_USER, "monitor@system", "regulatory_change_detected", "reg_watch", watch["id"],
               f"{name} changed", org_id=watch["org_id"])
    return "changed"


def run_once(org_id: Optional[str] = None) -> dict:
    """Check every watched page of one organisation, or of all of them."""
    results = {"checked": 0, "changed": 0, "errors": 0}
    for org in ([org_id] if org_id else [org["id"] for org in list_orgs()]):
        watches = get_watches(org)
        if not watches:
            seed_default_watches(org)
            watches = get_watches(org)
        for watch in watches:
            try:
                status = check_watch(watch)
            except Exception:
                log.exception("could not check %s", watch["source_url"])
                status = "error"
            if status == "error":
                results["errors"] += 1
            else:
                results["checked"] += 1
                results["changed"] += status == "changed"
            time.sleep(POLITE_DELAY_SECONDS)   # be polite to the regulators' servers
    log.info("regulatory check finished", extra=results)
    return results
