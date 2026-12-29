"""Storage for offers and for an organisation's own approved wording."""
from typing import Optional

from sqlalchemy import delete, insert, select, update

from backend.app.platform.db import all_rows, new_id, now, one_row, tx
from backend.app.platform.schema import offer_wordings, offers, submissions, users

_OFFER = (select(offers, users.c.name.label("created_by_name"), submissions.c.status.label("submission_status"),
                 submissions.c.reviewed_at.label("reviewed_at"), submissions.c.reviewed_by.label("reviewed_by"))
          .join(users, users.c.id == offers.c.created_by, isouter=True)
          .join(submissions, submissions.c.id == offers.c.submission_id, isouter=True))


def create(org_id: str, user_id: str, name: str, data: dict, template_version: str, rules_version: str) -> str:
    offer_id = new_id()
    with tx() as conn:
        conn.execute(insert(offers).values(
            id=offer_id, org_id=org_id, name=name, created_by=user_id, status="draft", data=data,
            template_version=template_version, rules_version=rules_version, created_at=now(), updated_at=now()))
    return offer_id


def get(offer_id: str, org_id: str) -> Optional[dict]:
    with tx() as conn:
        return one_row(conn.execute(_OFFER.where(offers.c.id == offer_id, offers.c.org_id == org_id)))


def list_for(org_id: str, created_by: Optional[str] = None) -> list:
    query = _OFFER.where(offers.c.org_id == org_id).order_by(offers.c.updated_at.desc())
    if created_by:
        query = query.where(offers.c.created_by == created_by)
    with tx() as conn:
        return all_rows(conn.execute(query))


def save(offer_id: str, org_id: str, **values) -> None:
    with tx() as conn:
        conn.execute(update(offers).where(offers.c.id == offer_id, offers.c.org_id == org_id)
                     .values(updated_at=now(), **values))


def remove(offer_id: str, org_id: str) -> None:
    with tx() as conn:
        conn.execute(delete(offers).where(offers.c.id == offer_id, offers.c.org_id == org_id))


def wordings(org_id: str) -> list:
    with tx() as conn:
        return all_rows(conn.execute(
            select(offer_wordings, users.c.name.label("created_by_name"))
            .join(users, users.c.id == offer_wordings.c.created_by, isouter=True)
            .where(offer_wordings.c.org_id == org_id).order_by(offer_wordings.c.created_at)))


def add_wording(org_id: str, user_id: str, block_key: str, text: str) -> str:
    wording_id = new_id()
    with tx() as conn:
        conn.execute(insert(offer_wordings).values(id=wording_id, org_id=org_id, block_key=block_key, text=text,
                                                   created_by=user_id, created_at=now()))
    return wording_id


def remove_wording(wording_id: str, org_id: str) -> bool:
    with tx() as conn:
        return conn.execute(delete(offer_wordings).where(offer_wordings.c.id == wording_id,
                                                         offer_wordings.c.org_id == org_id)).rowcount > 0
