"""Results of an analysis (findings, conflicts) and the review decisions on them."""
from typing import Optional

from sqlalchemy import and_, case, delete, func, insert, select, update

from backend.app.platform.db import all_rows, new_id, now, tx
from backend.app.platform.schema import conflicts, findings, reviews, submissions, users

SEVERITY_ORDER = ("high", "medium", "low")


def _by_severity(table):
    return case({level: rank for rank, level in enumerate(SEVERITY_ORDER)}, value=table.c.severity, else_=3)


def save_results(submission_id: str, found: list, conflicting: list) -> None:
    """Replace a submission's findings and conflicts in one transaction."""
    with tx() as conn:
        conn.execute(delete(findings).where(findings.c.submission_id == submission_id))
        conn.execute(delete(conflicts).where(conflicts.c.submission_id == submission_id))
        for position, f in enumerate(found):
            conn.execute(insert(findings).values(
                id=new_id(), submission_id=submission_id, position=position,
                regulation=str(f.get("regulation", ""))[:200], severity=str(f.get("severity", "low"))[:16],
                issue=f.get("issue", ""), detail=f.get("detail", ""),
                regulatory_citation=f.get("regulatory_citation", ""), excerpt=f.get("excerpt", ""),
                recommendation=f.get("recommendation", ""),
                suggested_wording=str(f.get("suggested_wording") or ""), is_false_positive=False))
        for position, c in enumerate(conflicting):
            conn.execute(insert(conflicts).values(
                id=new_id(), submission_id=submission_id, position=position,
                severity=str(c.get("severity", "low"))[:16], category=str(c.get("category", ""))[:64],
                title=c.get("title", ""), new_doc_says=c.get("new_document_says", ""),
                prior_says=c.get("prior_communication_says", ""), prior_source=c.get("prior_source", ""),
                explanation=c.get("explanation", ""), recommendation=c.get("recommendation", ""),
                is_false_positive=False))


def get_findings(submission_id: str) -> list:
    with tx() as conn:
        return all_rows(conn.execute(select(findings).where(findings.c.submission_id == submission_id)
                                     .order_by(_by_severity(findings), findings.c.position)))


def get_conflicts(submission_id: str) -> list:
    with tx() as conn:
        return all_rows(conn.execute(select(conflicts).where(conflicts.c.submission_id == submission_id)
                                     .order_by(_by_severity(conflicts), conflicts.c.position)))


def overall_risk(found: list) -> str:
    levels = {f["severity"] for f in found}
    return next((level for level in SEVERITY_ORDER if level in levels), "pass")


def result_summaries(org_id: str) -> dict:
    """Per submission: open findings by severity, open conflicts and the overall risk.
    "Open" leaves out anything a reviewer marked as a false positive."""
    mine = submissions.c.org_id == org_id
    with tx() as conn:
        by_severity = conn.execute(
            select(findings.c.submission_id, findings.c.severity, func.count())
            .join(submissions, submissions.c.id == findings.c.submission_id)
            .where(mine, findings.c.is_false_positive.is_(False))
            .group_by(findings.c.submission_id, findings.c.severity)).all()
        conflict_counts = dict(conn.execute(
            select(conflicts.c.submission_id, func.count())
            .join(submissions, submissions.c.id == conflicts.c.submission_id)
            .where(mine, conflicts.c.is_false_positive.is_(False))
            .group_by(conflicts.c.submission_id)).all())
    counts: dict = {}
    for submission_id, severity, number in by_severity:
        counts.setdefault(submission_id, {})[severity] = number
    out = {}
    for submission_id in set(counts) | set(conflict_counts):
        found = counts.get(submission_id, {})
        out[submission_id] = {
            "finding_counts": {level: found.get(level, 0) for level in (*SEVERITY_ORDER, "pass")},
            "conflict_count": conflict_counts.get(submission_id, 0),
            "overall_risk": next((level for level in SEVERITY_ORDER if found.get(level)), "pass"),
        }
    return out


_NO_RESULTS = {"finding_counts": {"high": 0, "medium": 0, "low": 0, "pass": 0}, "conflict_count": 0}


def with_result_summary(rows: list, org_id: str) -> list:
    """Add the result summary to each submission row. A submission that has not been
    analysed (still running, or failed) has no overall risk."""
    summaries = result_summaries(org_id)
    for row in rows:
        analysed = row["status"] not in ("analyzing", "failed")
        row.update(summaries.get(row["id"]) or {**_NO_RESULTS, "overall_risk": "pass" if analysed else None})
        if not analysed:
            row["overall_risk"] = None
    return rows


def mark_false_positive(item_id: str, kind: str, reviewer_id: str, org_id: str) -> bool:
    """Flag a finding or a conflict. Only rows of the reviewer's organisation are
    touched; returns False when there is no such row."""
    table = findings if kind == "findings" else conflicts
    owned = table.c.submission_id.in_(select(submissions.c.id).where(submissions.c.org_id == org_id))
    values: dict = {"is_false_positive": True}
    if kind == "findings":
        values.update(reviewed_by=reviewer_id, reviewed_at=now())
    with tx() as conn:
        return conn.execute(update(table).where(table.c.id == item_id, owned).values(**values)).rowcount > 0


def create_review(submission_id: str, reviewer_id: str, decision: str, notes: str = "") -> str:
    review_id = new_id()
    with tx() as conn:
        conn.execute(insert(reviews).values(id=review_id, submission_id=submission_id, reviewer_id=reviewer_id,
                                            decision=decision, notes=notes, reviewed_at=now()))
        conn.execute(update(submissions).where(submissions.c.id == submission_id).values(
            status=decision, reviewed_at=now(), reviewed_by=reviewer_id))
    return review_id


def get_reviews(submission_id: str) -> list:
    with tx() as conn:
        return all_rows(conn.execute(
            select(reviews, users.c.name.label("reviewer_name"))
            .join(users, users.c.id == reviews.c.reviewer_id, isouter=True)
            .where(reviews.c.submission_id == submission_id).order_by(reviews.c.reviewed_at.desc())))


def get_analytics(org_id: str, submitted_by: Optional[str] = None) -> dict:
    """Counts for the dashboard. With `submitted_by`, only that person's documents."""
    mine = submissions.c.org_id == org_id
    if submitted_by:
        mine = and_(mine, submissions.c.submitted_by == submitted_by)
    with tx() as conn:
        by_status = dict(conn.execute(
            select(submissions.c.status, func.count()).where(mine).group_by(submissions.c.status)).all())
        ids = conn.execute(select(submissions.c.id).where(mine)).scalars().all()
        open_findings = conn.execute(
            select(findings.c.submission_id, findings.c.severity)
            .join(submissions, submissions.c.id == findings.c.submission_id)
            .where(mine, findings.c.is_false_positive.is_(False)).distinct()).all()
        top = conn.execute(
            select(findings.c.regulation, findings.c.severity, func.count().label("cnt"))
            .join(submissions, submissions.c.id == findings.c.submission_id)
            .where(mine, findings.c.is_false_positive.is_(False))
            .group_by(findings.c.regulation, findings.c.severity)
            .order_by(func.count().desc(), findings.c.regulation).limit(10)).all()
        conflict_count = conn.execute(
            select(func.count()).select_from(conflicts)
            .join(submissions, submissions.c.id == conflicts.c.submission_id)
            .where(mine, conflicts.c.is_false_positive.is_(False))).scalar()
        recent = all_rows(conn.execute(
            select(submissions.c.id, submissions.c.title, submissions.c.status, submissions.c.submitted_at)
            .where(mine).order_by(submissions.c.submitted_at.desc()).limit(5)))

    levels: dict = {}
    for submission_id, severity in open_findings:
        levels.setdefault(submission_id, set()).add(severity)
    by_risk: dict = {}
    for submission_id in ids:
        risk = next((level for level in SEVERITY_ORDER if level in levels.get(submission_id, ())), "pass")
        by_risk[risk] = by_risk.get(risk, 0) + 1
    return {
        "total_submissions": len(ids),
        "by_status": by_status,
        "by_risk": by_risk,
        "top_regulations": [{"regulation": r, "severity": s, "cnt": n} for r, s, n in top],
        "total_conflicts": conflict_count,
        "recent_submissions": recent,
        "pending": by_status.get("pending", 0) + by_status.get("in_review", 0),
    }
