"""The audit trail (append-only) and in-app notifications."""
from typing import Optional

from sqlalchemy import insert, select, update

from backend.app.platform.db import all_rows, new_id, now, tx
from backend.app.platform.schema import audit_log, notifications, users

SYSTEM_USER = "system"


def log_action(user_id: Optional[str], user_email: Optional[str], action: str, entity_type: str = "",
               entity_id: str = "", detail: str = "", ip: str = "", org_id: Optional[str] = None) -> None:
    """Record who did what. The organisation is taken from the user unless given."""
    with tx() as conn:
        if org_id is None and user_id and user_id != SYSTEM_USER:
            org_id = conn.execute(select(users.c.org_id).where(users.c.id == user_id)).scalar()
        conn.execute(insert(audit_log).values(
            id=new_id(), org_id=org_id, user_id=user_id, user_email=user_email, action=action,
            entity_type=entity_type, entity_id=str(entity_id or "")[:200], detail=str(detail or "")[:4000],
            ip_address=ip or "", timestamp=now()))


def get_audit_log(org_id: str, limit: int = 100) -> list:
    limit = max(1, min(int(limit), 5000))
    with tx() as conn:
        return all_rows(conn.execute(
            select(audit_log).where(audit_log.c.org_id == org_id)
            .order_by(audit_log.c.timestamp.desc()).limit(limit)))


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
