"""One-time import of the data written by the previous version of the app.

That version kept everything in one SQLite file (compliance.db) plus JSON files for
the knowledge base and company memory, all in the data directory. This copies them
into the current database. The old files are only read, never changed, so the
previous version can be put back at any time.

Rows that already exist are skipped, so running it again is harmless; a marker in
app_meta records that it has finished.
"""
import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy import insert, select

from backend.app.platform import schema
from backend.app.platform.config import get_settings
from backend.app.platform.db import CleanString, CleanText, new_id, now, tx

log = logging.getLogger("complyline.legacy_import")

MARKER = "legacy_import"
_KB_COLLECTIONS = ("regulations", "policies", "agreements")
_MEMORY_TYPES = ("marketing", "policy", "disclosure", "script", "settlement", "agreement", "other")


def _time(value, required: bool = False) -> Optional[datetime]:
    if value:
        try:
            return datetime.fromisoformat(str(value))
        except ValueError:
            pass
    return now() if required else None


def _fit(table, values: dict) -> dict:
    """Make a row acceptable to the stricter new schema: no missing required text.
    (Over-long values and NUL characters are handled by the column types.)"""
    out = {}
    for column in table.columns:
        if column.name not in values:
            continue
        value = values[column.name]
        if value is None and not column.nullable and isinstance(column.type, (CleanString, CleanText)):
            value = ""
        out[column.name] = value
    return out


def _read_table(conn: sqlite3.Connection, name: str) -> list:
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    if not exists:
        return []
    return [dict(row) for row in conn.execute(f"SELECT * FROM {name} ORDER BY rowid")]  # noqa: S608 (fixed names)


def _read_json_store(path: Path) -> dict:
    file = path / "docs.json"
    if not file.exists():
        return {}
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        log.warning("could not read %s, skipping it", file)
        return {}


def already_done() -> bool:
    with tx() as conn:
        return conn.execute(select(schema.app_meta.c.key).where(schema.app_meta.c.key == MARKER)).first() is not None


def run() -> Optional[dict]:
    """Import the old data if there is any and it has not been imported yet."""
    settings = get_settings()
    legacy_db = settings.legacy_sqlite_path
    kb_dir, memory_dir = settings.data_dir / "json_db", settings.data_dir / "company_db"
    if not (legacy_db.exists() or kb_dir.exists() or memory_dir.exists()):
        return None
    if already_done():
        return None

    tables: dict = {}
    if legacy_db.exists():
        source = sqlite3.connect(f"file:{legacy_db}?mode=ro", uri=True)
        source.row_factory = sqlite3.Row
        try:
            for name in ("users", "submissions", "findings", "conflicts", "reviews", "audit_log", "notifications",
                         "reg_watches", "market_pricing"):
                tables[name] = _read_table(source, name)
        finally:
            source.close()
    kb = {name: _read_json_store(kb_dir / name) for name in _KB_COLLECTIONS}
    memory = {name: _read_json_store(memory_dir / f"cm_{name}") for name in _MEMORY_TYPES}

    counts = _write(tables, kb, memory)
    log.warning("imported data from the previous version", extra={"imported": counts})
    return counts


def _write(tables: dict, kb: dict, memory: dict) -> dict:
    counts: dict = {}
    with tx() as conn:
        def existing(column) -> set:
            return set(conn.execute(select(column)).scalars())

        def add(table, rows: list) -> None:
            rows = [_fit(table, row) for row in rows]
            for start in range(0, len(rows), 500):
                conn.execute(insert(table), rows[start:start + 500])
            counts[table.name] = counts.get(table.name, 0) + len(rows)

        # Organisations: every company name the old data mentions.
        orgs = dict(conn.execute(select(schema.organisations.c.name, schema.organisations.c.id)).all())
        new_orgs = []
        for table, column in (("users", "company"), ("submissions", "company"), ("reg_watches", "company")):
            for row in tables.get(table, []):
                name = (row.get(column) or "Default").strip()[:200] or "Default"
                if name not in orgs:
                    orgs[name] = new_id()
                    new_orgs.append({"id": orgs[name], "name": name, "created_at": now()})
        add(schema.organisations, new_orgs)

        def org_of(row: dict) -> str:
            return orgs[(row.get("company") or "Default").strip()[:200] or "Default"]

        # Accounts. Old password hashes are carried over and upgraded at the next sign-in.
        # An old account whose email already exists here is the same person: its
        # submissions and reviews are attached to the existing account, not dropped.
        current = conn.execute(select(schema.users.c.id, schema.users.c.email, schema.users.c.org_id)).all()
        id_by_email = {row.email.lower(): row.id for row in current}
        user_org: dict = {row.id: row.org_id for row in current}
        user_map: dict = {row.id: row.id for row in current}       # old id -> id in this database
        rows = []
        for row in tables.get("users", []):
            email = (row.get("email") or "").strip().lower()
            if not email or row["id"] in user_map:
                continue
            if email in id_by_email:
                user_map[row["id"]] = id_by_email[email]
                continue
            id_by_email[email] = user_map[row["id"]] = row["id"]
            user_org[row["id"]] = org_of(row)
            rows.append(dict(
                id=row["id"], org_id=org_of(row), email=email, name=row.get("name") or email,
                role=row.get("role") or "submitter", department=row.get("department") or "",
                password_hash=row.get("password_hash") or "", salt=row.get("salt") or "",
                created_at=_time(row.get("created_at"), True), last_login=_time(row.get("last_login")),
                is_active=bool(row.get("is_active", 1)),
                must_change_password=bool(row.get("must_change_password", 0)),
                token_version=int(row.get("token_version") or 0)))
        add(schema.users, rows)

        def person(old_id):
            return user_map.get(old_id)

        # Submissions and their results.
        submission_ids = existing(schema.submissions.c.id)
        submission_org: dict = dict(conn.execute(select(schema.submissions.c.id, schema.submissions.c.org_id)).all())
        rows = []
        for row in tables.get("submissions", []):
            if row["id"] in submission_ids or person(row.get("submitted_by")) is None:
                continue
            submission_ids.add(row["id"])
            # A submission belongs to the organisation of the person who submitted it.
            submission_org[row["id"]] = user_org[person(row["submitted_by"])]
            try:
                regulations = json.loads(row.get("regulations") or "[]")
            except ValueError:
                regulations = []
            rows.append(dict(
                id=row["id"], org_id=submission_org[row["id"]], title=row.get("title") or "Untitled",
                document_text=row.get("document_text") or "", document_name=row.get("document_name") or "",
                doc_type=row.get("doc_type") or "marketing", product=row.get("product") or "general",
                channel=row.get("channel") or "general", submitted_by=person(row["submitted_by"]),
                # An analysis that was running when the old version stopped cannot be resumed.
                status="failed" if row.get("status") == "analyzing" else (row.get("status") or "pending"),
                priority=row.get("priority") or "normal",
                regulations=regulations if isinstance(regulations, list) else [],
                run_conflict=bool(row.get("run_conflict", 1)), submitted_at=_time(row.get("submitted_at"), True),
                reviewed_at=_time(row.get("reviewed_at")), reviewed_by=person(row.get("reviewed_by")),
                analysis_error=("The analysis was interrupted by an upgrade. Please submit the document again."
                                if row.get("status") == "analyzing" else row.get("analysis_error") or "")))
        add(schema.submissions, rows)

        def children(name: str, table, build) -> None:
            seen, position, out = existing(table.c.id), {}, []
            for row in tables.get(name, []):
                parent = row.get("submission_id")
                if row["id"] in seen or parent not in submission_ids:
                    continue
                seen.add(row["id"])
                built = build(row, position.get(parent, -1) + 1)
                if built is not None:
                    position[parent] = position.get(parent, -1) + 1
                    out.append(built)
            add(table, out)

        children("findings", schema.findings, lambda row, position: dict(
            id=row["id"], submission_id=row["submission_id"], position=position,
            regulation=row.get("regulation") or "", severity=row.get("severity") or "low",
            issue=row.get("issue") or "", detail=row.get("detail") or "",
            regulatory_citation=row.get("regulatory_citation") or "", excerpt=row.get("excerpt") or "",
            recommendation=row.get("recommendation") or "", is_false_positive=bool(row.get("is_false_positive")),
            reviewed_by=person(row.get("reviewed_by")), reviewed_at=_time(row.get("reviewed_at"))))
        children("conflicts", schema.conflicts, lambda row, position: dict(
            id=row["id"], submission_id=row["submission_id"], position=position,
            severity=row.get("severity") or "low", category=row.get("category") or "",
            title=row.get("title") or "", new_doc_says=row.get("new_doc_says") or "",
            prior_says=row.get("prior_says") or "", prior_source=row.get("prior_source") or "",
            explanation=row.get("explanation") or "", recommendation=row.get("recommendation") or "",
            is_false_positive=bool(row.get("is_false_positive"))))
        children("reviews", schema.reviews, lambda row, position: dict(
            id=row["id"], submission_id=row["submission_id"], reviewer_id=person(row.get("reviewer_id")),
            decision=row.get("decision") or "", notes=row.get("notes") or "",
            reviewed_at=_time(row.get("reviewed_at"), True)) if person(row.get("reviewer_id")) else None)

        # Watched regulator pages.
        seen, rows, watch_org = existing(schema.reg_watches.c.id), [], {}
        for row in tables.get("reg_watches", []):
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            watch_org[row["id"]] = org_of(row)
            rows.append(dict(
                id=row["id"], org_id=org_of(row), regulation=row.get("regulation") or "general",
                source_url=row.get("source_url") or "", source_name=row.get("source_name") or "",
                last_content_hash=row.get("last_content_hash") or "", last_checked=_time(row.get("last_checked")),
                created_by=person(row.get("created_by")) or row.get("created_by") or "system",
                is_active=bool(row.get("is_active", 1)),
                created_at=_time(row.get("created_at"), True)))
        add(schema.reg_watches, rows)

        # The audit trail and notifications. An entry with no account behind it (a failed
        # sign-in, a monitor entry) is given to the organisation when there is only one.
        only_org = next(iter(set(orgs.values()))) if len(set(orgs.values())) == 1 else None
        seen, rows = existing(schema.audit_log.c.id), []
        for row in tables.get("audit_log", []):
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            org_id = (user_org.get(person(row.get("user_id"))) or watch_org.get(row.get("entity_id"))
                      or submission_org.get(row.get("entity_id")) or only_org)
            rows.append(dict(
                id=row["id"], org_id=org_id, user_id=person(row.get("user_id")) or row.get("user_id"),
                user_email=row.get("user_email"),
                action=row.get("action") or "", entity_type=row.get("entity_type") or "",
                entity_id=row.get("entity_id") or "", detail=row.get("detail") or "",
                ip_address=row.get("ip_address") or "", timestamp=_time(row.get("timestamp"), True)))
        add(schema.audit_log, rows)

        seen, rows = existing(schema.notifications.c.id), []
        for row in tables.get("notifications", []):
            owner = person(row.get("user_id"))
            if row["id"] in seen or owner is None:
                continue
            seen.add(row["id"])
            rows.append(dict(
                id=row["id"], org_id=user_org[owner], user_id=owner, type=row.get("type") or "",
                title=row.get("title") or "", message=row.get("message") or "", link=row.get("link") or "",
                is_read=bool(row.get("is_read")), created_at=_time(row.get("created_at"), True)))
        add(schema.notifications, rows)

        # Competitor pricing observations (the same for every organisation).
        seen, rows = existing(schema.market_pricing.c.id), []
        for row in tables.get("market_pricing", []):
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            try:
                evidence = json.loads(row.get("evidence") or "{}")
            except ValueError:
                evidence = {}
            rows.append({**{key: row.get(key) for key in (
                "id", "run_id", "card_key", "issuer", "card_name", "tier", "source_url", "status",
                "purchase_apr_low", "purchase_apr_high", "annual_fee", "base_rewards_rate")},
                "error": row.get("error") or "", "fetched_at": _time(row.get("fetched_at"), True),
                "evidence": evidence if isinstance(evidence, dict) else {}})
        add(schema.market_pricing, rows)

        # Reference text. The old version kept one shared copy for everyone: the
        # regulations go to every organisation, the company documents to the largest one.
        org_sizes: dict = {}
        for org_id in user_org.values():
            org_sizes[org_id] = org_sizes.get(org_id, 0) + 1
        all_orgs = sorted(set(orgs.values()), key=lambda o: -org_sizes.get(o, 0))
        chunk = schema.library_chunks
        have = set(conn.execute(select(chunk.c.org_id, chunk.c.library, chunk.c.collection, chunk.c.chunk_key)).all())
        rows = []

        def library_rows(org_id: str, library: str, collection: str, store: dict) -> None:
            for key, entry in store.items():
                if not isinstance(entry, dict) or not entry.get("text"):
                    continue
                key = str(key)[:400]
                if (org_id, library, collection, key) in have:
                    continue
                have.add((org_id, library, collection, key))
                meta = entry.get("metadata") or {}
                rows.append(dict(
                    org_id=org_id, library=library, collection=collection, chunk_key=key,
                    source=str(meta.get("source") or ""), text=entry["text"],
                    chunk_idx=int(meta.get("chunk_idx") or 0), regulation=str(meta.get("regulation") or ""),
                    product=str(meta.get("product") or ""), doc_type=str(meta.get("doc_type") or ""),
                    doc_date=str(meta.get("date") or ""), version=str(meta.get("version") or ""),
                    tags=str(meta.get("tags") or ""), section=str(meta.get("section") or ""),
                    url=str(meta.get("url") or ""), created_at=_time(meta.get("indexed_at"), True)))

        for org_id in all_orgs:
            for collection, store in kb.items():
                library_rows(org_id, "regulations", collection, store)
        if all_orgs:
            for doc_type, store in memory.items():
                library_rows(all_orgs[0], "memory", doc_type, store)
        add(chunk, rows)

        conn.execute(insert(schema.app_meta).values(key=MARKER, value=json.dumps(counts), updated_at=now()))
    return counts


# ── Moving from the SQLite file to Postgres ─────────────────────────────────

COPY_MARKER = "sqlite_copy"
# Rows that only make sense on the machine that wrote them.
_NOT_COPIED = ("jobs", "worker_heartbeats", "login_attempts", "schedules")


def copy_from_sqlite_file() -> Optional[dict]:
    """When the service is switched from its SQLite file to Postgres, bring the data along.

    Runs once, and only into an empty database: if the Postgres database already has
    accounts, the two are not mixed. The SQLite file is only read.
    """
    from sqlalchemy import create_engine, func

    from backend.app.platform.db import metadata

    settings = get_settings()
    source_file = settings.data_dir / "complyline.db"
    if settings.is_sqlite or not source_file.exists():
        return None
    with tx() as conn:
        if conn.execute(select(schema.app_meta.c.key).where(schema.app_meta.c.key == COPY_MARKER)).first():
            return None
        if conn.execute(select(func.count()).select_from(schema.users)).scalar():
            log.warning("found %s but this database already has accounts: not copying it", source_file)
            return None

    source = create_engine(f"sqlite:///file:{source_file}?mode=ro&uri=true")
    counts: dict = {}
    try:
        with source.connect() as old, tx() as conn:
            present = set(old.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'").scalars())
            for table in metadata.sorted_tables:           # parents before the rows that point at them
                if table.name in _NOT_COPIED or table.name not in present:
                    continue
                # Numbered keys are handed out again by Postgres, in the same order.
                serial = [c.name for c in table.primary_key.columns if c.autoincrement is True]
                query = select(table).order_by(*table.primary_key.columns)
                rows = [{k: v for k, v in row._mapping.items() if k not in serial} for row in old.execute(query)]
                for start in range(0, len(rows), 500):
                    conn.execute(insert(table), rows[start:start + 500])
                counts[table.name] = len(rows)
            conn.execute(insert(schema.app_meta).values(key=COPY_MARKER, value=json.dumps(counts), updated_at=now()))
    finally:
        source.dispose()
    log.warning("copied the data from the SQLite file into Postgres", extra={"copied": counts})
    return counts
