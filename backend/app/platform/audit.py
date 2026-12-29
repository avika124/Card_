"""The audit trail (append-only) and in-app notifications."""
import hashlib
import json
import threading
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.exc import IntegrityError

from backend.app.platform import tenancy
from backend.app.platform.db import all_rows, new_id, now, tx
from backend.app.platform.schema import audit_log, notifications, users

SYSTEM_USER = "system"
SYSTEM_CHAIN = "system"          # entries that belong to no organisation (a sign-in for an unknown address)
GENESIS = "0" * 64               # what the first entry of a chain points back to
_one_writer = threading.Lock()     # SQLite has no advisory locks; one process writes one entry at a time
_SEALED = ("id", "chain", "seq", "prev_hash", "user_id", "user_email", "action", "entity_type", "entity_id",
           "detail", "ip_address", "timestamp")


def _fit(value: Optional[str], length: int) -> str:
    """The value as the column will hold it, so the seal is computed over what is stored."""
    return str(value or "").replace("\x00", "")[:length]


def _stamp(value) -> str:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def seal(entry: dict) -> str:
    """The hash of one entry: its own content and the hash of the entry before it."""
    content = [_stamp(entry[key]) if key == "timestamp" else entry[key] for key in _SEALED]
    return hashlib.sha256(json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def log_action(user_id: Optional[str], user_email: Optional[str], action: str, entity_type: str = "",
               entity_id: str = "", detail: str = "", ip: str = "", org_id: Optional[str] = None) -> None:
    """Record who did what. The organisation is taken from the user unless given.

    Each entry is sealed into its organisation's chain. The log is written in the system
    scope: the chain's last entry has to be read whoever is asking.
    """
    entry = {"id": new_id(), "user_id": user_id, "user_email": _fit(user_email, 320) if user_email else None,
             "action": _fit(action, 64), "entity_type": _fit(entity_type, 64), "entity_id": _fit(entity_id, 200),
             "detail": _fit(detail, 4000), "ip_address": _fit(ip, 64)}
    with tenancy.scoped(None):
        for attempt in range(6):
            try:
                with _one_writer, tx() as conn:
                    if org_id is None and user_id and user_id != SYSTEM_USER:
                        org_id = conn.execute(select(users.c.org_id).where(users.c.id == user_id)).scalar()
                    chain = org_id or SYSTEM_CHAIN
                    if conn.dialect.name == "postgresql":      # one writer per chain at a time
                        conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"audit:{chain}"})
                    last = conn.execute(select(audit_log.c.seq, audit_log.c.entry_hash).where(
                        audit_log.c.chain == chain).order_by(audit_log.c.seq.desc()).limit(1)).first()
                    entry.update(chain=chain, seq=(last.seq if last else 0) + 1,
                                 prev_hash=last.entry_hash if last else GENESIS, timestamp=now())
                    conn.execute(insert(audit_log).values(org_id=org_id, entry_hash=seal(entry), **entry))
                return
            except IntegrityError:
                # Two processes took the same place in the chain (possible on SQLite): take the next one.
                if attempt == 5:
                    raise


def get_audit_log(org_id: str, limit: int = 100, since: Optional[datetime] = None) -> list:
    limit = max(1, min(int(limit), 100_000))
    query = select(audit_log).where(audit_log.c.org_id == org_id)
    if since is not None:
        query = query.where(audit_log.c.timestamp >= since)
    with tx() as conn:
        return all_rows(conn.execute(query.order_by(audit_log.c.timestamp.desc(), audit_log.c.seq.desc()).limit(limit)))


def verify_chain(org_id: str) -> dict:
    """Recompute every seal of an organisation's chain and report the first one that does not hold.

    A changed entry fails its own hash; a removed or inserted one breaks the numbering or the
    link from the next entry. The head hash identifies the whole log as it stands: kept
    somewhere outside this system, it shows later that nothing before it was rewritten.
    """
    problem, expected_prev, expected_seq, head, count, first_at, last_at = None, GENESIS, 1, None, 0, None, None
    with tx() as conn:
        unsealed = conn.execute(select(func.count()).select_from(audit_log).where(
            audit_log.c.org_id == org_id, audit_log.c.seq.is_(None))).scalar()
        rows = conn.execution_options(yield_per=2000).execute(
            select(audit_log).where(audit_log.c.chain == org_id).order_by(audit_log.c.seq))
        for row in rows:
            entry = dict(row._mapping)
            count += 1
            first_at = first_at or entry["timestamp"]
            last_at = entry["timestamp"]
            if problem is None:
                if entry["seq"] != expected_seq:
                    problem = {"seq": expected_seq, "kind": "missing",
                               "detail": f"Entry {expected_seq} is missing: the next one found is {entry['seq']}."}
                elif entry["prev_hash"] != expected_prev:
                    problem = {"seq": entry["seq"], "kind": "broken_link",
                               "detail": f"Entry {entry['seq']} does not follow the entry before it."}
                elif seal(entry) != entry["entry_hash"]:
                    problem = {"seq": entry["seq"], "kind": "changed",
                               "detail": f"Entry {entry['seq']} was changed after it was written."}
            expected_seq, expected_prev, head = entry["seq"] + 1, entry["entry_hash"], entry["entry_hash"]
    return {"intact": problem is None, "sealed_entries": count, "unsealed_entries": unsealed, "problem": problem,
            "head_hash": head, "first_sealed_at": _stamp(first_at) if first_at else None,
            "last_sealed_at": _stamp(last_at) if last_at else None, "checked_at": _stamp(now())}


def create_notification(org_id: str, user_id: str, ntype: str, title: str, message: str, link: str = "") -> None:
    with tx() as conn:
        conn.execute(insert(notifications).values(
            id=new_id(), org_id=org_id, user_id=user_id, type=ntype, title=title, message=message,
            link=link or "", is_read=False, created_at=now()))


def notify_roles(org_id: str, roles: tuple, ntype: str, title: str, message: str, link: str = "") -> int:
    """Notify every active user of the organisation who holds one of the roles."""
    with tx() as conn:
        ids = conn.execute(select(users.c.id).where(
            users.c.org_id == org_id, users.c.role.in_(roles), users.c.is_active.is_(True))).scalars().all()
        for user_id in ids:
            conn.execute(insert(notifications).values(
                id=new_id(), org_id=org_id, user_id=user_id, type=ntype, title=title, message=message,
                link=link or "", is_read=False, created_at=now()))
    return len(ids)


def get_notifications(user_id: str, unread_only: bool = False) -> list:
    query = select(notifications).where(notifications.c.user_id == user_id)
    if unread_only:
        query = query.where(notifications.c.is_read.is_(False))
    with tx() as conn:
        return all_rows(conn.execute(query.order_by(notifications.c.created_at.desc()).limit(50)))


def mark_notifications_read(user_id: str) -> None:
    with tx() as conn:
        conn.execute(update(notifications).where(notifications.c.user_id == user_id).values(is_read=True))
