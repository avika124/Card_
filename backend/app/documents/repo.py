"""Submitted documents."""
from datetime import timedelta
from typing import Optional

from sqlalchemy import insert, select, update

from backend.app.platform.db import all_rows, new_id, now, one_row, tx
from backend.app.platform.schema import organisations, submissions, users

_SUBMISSION = (
    select(submissions, organisations.c.name.label("company"), users.c.name.label("submitter_name"),
           users.c.email.label("submitter_email"))
    .join(organisations, organisations.c.id == submissions.c.org_id)
    .join(users, users.c.id == submissions.c.submitted_by, isouter=True)
)


def create_submission(*, org_id: str, title: str, document_text: str, document_name: str, doc_type: str,
                      product: str, channel: str, submitted_by: str, regulations: list, run_conflict: bool = True,
                      priority: str = "normal", status: str = "pending") -> str:
    submission_id = new_id()
    with tx() as conn:
        conn.execute(insert(submissions).values(
            id=submission_id, org_id=org_id, title=title, document_text=document_text,
            document_name=document_name, doc_type=doc_type, product=product, channel=channel,
            submitted_by=submitted_by, status=status, priority=priority, regulations=list(regulations),
            run_conflict=run_conflict, submitted_at=now(), analysis_error=""))
    return submission_id


_LIST_COLUMNS = [column for column in submissions.c if column.name != "document_text"]


def get_submissions(org_id: str, status: Optional[str] = None, submitted_by: Optional[str] = None,
                    with_text: bool = True) -> list:
    """Submissions, newest first. Lists pass with_text=False: the document text can be
    hundreds of kilobytes per row and no list shows it."""
    query = _SUBMISSION if with_text else (
        select(*_LIST_COLUMNS, organisations.c.name.label("company"), users.c.name.label("submitter_name"),
               users.c.email.label("submitter_email"))
        .join(organisations, organisations.c.id == submissions.c.org_id)
        .join(users, users.c.id == submissions.c.submitted_by, isouter=True))
    query = query.where(submissions.c.org_id == org_id)
    if status:
        query = query.where(submissions.c.status == status)
    if submitted_by:
        query = query.where(submissions.c.submitted_by == submitted_by)
    with tx() as conn:
        return all_rows(conn.execute(query.order_by(submissions.c.submitted_at.desc())))


def get_submission(submission_id: str, org_id: Optional[str] = None) -> Optional[dict]:
    """One submission. Pass org_id to get None for a submission of another organisation."""
    query = _SUBMISSION.where(submissions.c.id == submission_id)
    if org_id is not None:
        query = query.where(submissions.c.org_id == org_id)
    with tx() as conn:
        return one_row(conn.execute(query))


def update_submission_status(submission_id: str, status: str, reviewed_by: Optional[str] = None,
                             analysis_error: Optional[str] = None) -> None:
    values: dict = {"status": status}
    if reviewed_by:
        values.update(reviewed_at=now(), reviewed_by=reviewed_by)
    if analysis_error is not None:
        values["analysis_error"] = analysis_error
    with tx() as conn:
        conn.execute(update(submissions).where(submissions.c.id == submission_id).values(**values))


def waiting_for_analysis(older_than_seconds: int = 0) -> list:
    """(id, org_id) of every submission still waiting for its analysis."""
    cutoff = now() - timedelta(seconds=older_than_seconds)
    with tx() as conn:
        return [tuple(row) for row in conn.execute(
            select(submissions.c.id, submissions.c.org_id)
            .where(submissions.c.status == "analyzing", submissions.c.submitted_at <= cutoff))]
