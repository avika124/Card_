"""Upgrading an installation: data written by the previous version of the app, and
data in the SQLite file when the service is switched to Postgres, must come along."""
import hashlib
import json
import os
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.tests.support import DEMO_PASSWORD, GOOD_PASSWORD, make_app, reset_state, stored_password_hash

OLD_TABLES = """
CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT, name TEXT, role TEXT, company TEXT, department TEXT,
  password_hash TEXT, salt TEXT, created_at TEXT, last_login TEXT, is_active INTEGER DEFAULT 1);
CREATE TABLE submissions (id TEXT PRIMARY KEY, title TEXT, document_text TEXT, document_name TEXT, doc_type TEXT,
  product TEXT, channel TEXT, submitted_by TEXT, company TEXT, status TEXT, priority TEXT, regulations TEXT,
  run_conflict INTEGER, submitted_at TEXT, reviewed_at TEXT, reviewed_by TEXT, analysis_error TEXT);
CREATE TABLE findings (id TEXT PRIMARY KEY, submission_id TEXT, regulation TEXT, severity TEXT, issue TEXT,
  detail TEXT, regulatory_citation TEXT, excerpt TEXT, recommendation TEXT, is_false_positive INTEGER,
  reviewed_by TEXT, reviewed_at TEXT);
CREATE TABLE reviews (id TEXT PRIMARY KEY, submission_id TEXT, reviewer_id TEXT, decision TEXT, notes TEXT,
  reviewed_at TEXT);
CREATE TABLE audit_log (id TEXT PRIMARY KEY, user_id TEXT, user_email TEXT, action TEXT, entity_type TEXT,
  entity_id TEXT, detail TEXT, ip_address TEXT, timestamp TEXT);
CREATE TABLE reg_watches (id TEXT PRIMARY KEY, company TEXT, regulation TEXT, source_url TEXT, source_name TEXT,
  last_content_hash TEXT, last_checked TEXT, created_by TEXT, is_active INTEGER, created_at TEXT);
"""
WHEN = "2026-07-01T09:30:00"


def _old_hash(password, salt="0123456789abcdef"):
    return hashlib.sha256(f"{salt}{password}".encode()).hexdigest(), salt


def _write_old_installation(data_dir: Path):
    db = sqlite3.connect(data_dir / "compliance.db")
    db.executescript(OLD_TABLES)
    for uid, email, role, company, password in (
            ("u1", "compliance@company.com", "compliance", "Acme Financial", DEMO_PASSWORD),
            ("u2", "maria@acme.example", "submitter", "Acme Financial", GOOD_PASSWORD),
            ("u3", "ops@other.example", "compliance", "Other Bank", GOOD_PASSWORD)):
        digest, salt = _old_hash(password)
        db.execute("INSERT INTO users VALUES (?,?,?,?,?,?,?,?,?,?,1)",
                   (uid, email, email.split("@")[0], role, company, "", digest, salt, WHEN, None))
    for sid, title, status in (("s1", "Spring flyer", "approved"), ("s2", "Stuck upload", "analyzing")):
        db.execute("INSERT INTO submissions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (sid, title, "0% intro\x00 APR", "Pasted Text", "marketing", "general", "general", "u2",
                    "Acme Financial", status, "normal", '["udaap", "tila"]', 0, WHEN, None, None, ""))
    for fid, severity in (("f1", "low"), ("f2", "high")):
        db.execute("INSERT INTO findings VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (fid, "s1", "UDAAP", severity, f"{severity} issue", "d", "c", "e", "r", 0, None, None))
    db.execute("INSERT INTO reviews VALUES ('r1','s1','u1','approved','looks fine',?)", (WHEN,))
    db.execute("INSERT INTO audit_log VALUES ('a1','u2','maria@acme.example','submit','submission','s1','Spring flyer','',?)",
               (WHEN,))
    db.execute("INSERT INTO audit_log VALUES ('a2','u3','ops@other.example','login','user','u3','','',?)", (WHEN,))
    db.execute("INSERT INTO reg_watches VALUES ('w1','Other Bank','tila','https://www.consumerfinance.gov/x','Reg Z',"
               "'v2:abc',?, 'u3', 1, ?)", (WHEN, WHEN))
    db.commit()
    db.close()

    def store(path, entries):
        path.mkdir(parents=True)
        (path / "docs.json").write_text(json.dumps(entries))

    store(data_dir / "json_db" / "regulations", {
        "Reg Z_0_aaaa1111": {"text": "Creditors must\x00 disclose the APR.", "metadata": {
            "source": "Reg Z", "regulation": "tila", "doc_type": "regulation", "chunk_idx": 0, "url": "https://x"}}})
    store(data_dir / "company_db" / "cm_marketing", {
        "cm_Spring flyer_0_bbbb2222": {"text": "No annual fee, ever.", "metadata": {
            "source": "Spring flyer", "doc_type": "marketing", "product": "general", "chunk_idx": 0}}})


def _login(client, email, password=GOOD_PASSWORD):
    reply = client.post("/api/auth/login", json={"email": email, "password": password})
    assert reply.status_code == 200, reply.text
    return {"Authorization": f"Bearer {reply.json()['token']}"}, reply.json()["user"]


def test_data_from_the_previous_version_is_carried_over_once(llm):
    reset_state()
    data_dir = Path(os.environ["DATA_DIR"])
    _write_old_installation(data_dir)
    before = (data_dir / "compliance.db").read_bytes()

    for _start in (1, 2):                     # a restart must not import anything twice
        with TestClient(make_app()) as client:
            maria, user = _login(client, "maria@acme.example")
            assert user["company"] == "Acme Financial" and user["must_change_password"] is False

            mine = {s["title"]: s for s in client.get("/api/submissions", headers=maria).json()["submissions"]}
            assert set(mine) == {"Spring flyer", "Stuck upload"}
            assert mine["Spring flyer"]["regulations"] == ["udaap", "tila"]
            # An analysis that was running when the old version stopped cannot finish: say so.
            assert mine["Stuck upload"]["status"] == "failed"
            status = client.get(f"/api/submissions/{mine['Stuck upload']['id']}/status", headers=maria).json()
            assert "interrupted" in status["error"]

            detail = client.get("/api/submissions/s1", headers=maria).json()
            # Old PDF extractions left NUL characters in the text, which Postgres refuses.
            assert detail["submission"]["document_text"] == "0% intro APR"
            assert [f["severity"] for f in detail["findings"]] == ["high", "low"]
            assert [r["decision"] for r in detail["reviews"]] == ["approved"]

            # Reference text goes to every organisation; company documents only to the main one.
            other, _ = _login(client, "ops@other.example")
            assert client.get("/api/kb/stats", headers=maria).json()["total_chunks"] == 1
            assert client.get("/api/kb/stats", headers=other).json()["total_chunks"] == 1
            assert client.get("/api/memory/stats", headers=maria).json()["total"] == 1
            assert client.get("/api/memory/stats", headers=other).json()["total"] == 0
            assert client.get("/api/submissions", headers=other).json()["submissions"] == []
            assert [w["source_name"] for w in client.get("/api/reg-monitor/watches", headers=other).json()["watches"]] \
                == ["Reg Z"]
            their_log = client.get("/api/audit-log", headers=other).json()["entries"]
            assert {entry["user_email"] for entry in their_log} == {"ops@other.example"}

            # Passwords stored the old way are re-stored the current way at the first sign-in.
            assert stored_password_hash("maria@acme.example").startswith("$argon2")

    assert (data_dir / "compliance.db").read_bytes() == before      # the old file is only read


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="needs Postgres as the destination")
def test_switching_from_the_sqlite_file_to_postgres_brings_the_data_along(llm, monkeypatch):
    from backend.tests.support import add_user, reload_settings

    # 1. The service runs on its SQLite file for a while.
    monkeypatch.delenv("DATABASE_URL")
    reset_state()
    with TestClient(make_app()) as client:
        add_user("maria@acme.example", role="compliance")
        maria, _ = _login(client, "maria@acme.example")
        client.post("/api/memory/documents", data={"source": "Flyer", "text": "No annual fee, ever. " * 20},
                    headers=maria)
        chunks = client.get("/api/memory/stats", headers=maria).json()["total"]
        assert chunks > 0

    # 2. DATABASE_URL now points at an empty Postgres.
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    reload_settings()
    from sqlalchemy import inspect, text

    from backend.app.platform import db
    names = [n for n in inspect(db.get_engine()).get_table_names() if n != "alembic_version"]
    with db.get_engine().begin() as conn:
        conn.execute(text("TRUNCATE TABLE " + ", ".join(f'"{n}"' for n in names) + " CASCADE"))
    for start in (1, 2):
        with TestClient(make_app()) as client:
            maria, _ = _login(client, "maria@acme.example")
            assert client.get("/api/memory/stats", headers=maria).json()["total"] == chunks
            # New rows still get fresh numbered keys after the copy.
            added = client.post("/api/memory/documents", headers=maria,
                                data={"source": f"Later {start}", "text": "A newer flyer. " * 20})
            assert added.status_code == 200
            chunks = client.get("/api/memory/stats", headers=maria).json()["total"]
    monkeypatch.undo()
    reload_settings()


def test_an_old_account_whose_email_already_exists_keeps_its_records(llm):
    """The same person, already created here (for example from ADMIN_EMAIL), must not lose
    the submissions and reviews recorded under their old account."""
    reset_state()
    data_dir = Path(os.environ["DATA_DIR"])
    with TestClient(make_app()):                       # first start, before the old data is in place
        from backend.tests.support import add_user
        add_user("Maria@Acme.example".lower(), role="submitter")
    _write_old_installation(data_dir)                  # the old data carries maria@acme.example as user "u2"
    with TestClient(make_app()) as client:
        maria, user = _login(client, "maria@acme.example")
        titles = {s["title"] for s in client.get("/api/submissions", headers=maria).json()["submissions"]}
        assert titles == {"Spring flyer", "Stuck upload"} and user["id"] != "u2"


def test_an_older_version_still_starts_on_a_database_a_newer_one_upgraded():
    """A rollback: the database is at a revision this code has never heard of."""
    from sqlalchemy import text

    from backend.app.platform import db
    from backend.tests.support import make_app, prepare_database
    prepare_database()
    with db.tx() as conn:
        real = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        conn.execute(text("UPDATE alembic_version SET version_num = '9999'"))
    try:
        from fastapi.testclient import TestClient
        with TestClient(make_app()) as client:
            assert client.get("/readyz").json() == {"status": "ok", "database": "ok"}
            assert client.post("/api/auth/login", json={"email": "admin@company.com",
                                                        "password": "password123"}).status_code == 200
    finally:
        with db.tx() as conn:
            # Put back the revision the database is really at, whichever migration is newest.
            conn.execute(text("UPDATE alembic_version SET version_num = :real"), {"real": real})
