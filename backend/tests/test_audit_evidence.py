"""The audit log is sealed and append-only, and the evidence pack can be checked without us."""
import io
import json
import subprocess
import sys
import threading
import zipfile

import pytest
from sqlalchemy import text

from backend.tests.support import ADMIN, COMPLIANCE, SUBMITTER, add_user


def _system():
    from backend.app.platform import tenancy
    return tenancy.scoped(None)


def _org(client, auth, email=COMPLIANCE):
    return client.get("/api/auth/me", headers=auth(email)).json()["org_id"]


def _tamper(statement, **params):
    """Change the log behind the application's back, as someone with direct database access could:
    switch the protection off, make the change, switch it back on."""
    from backend.app.platform.db import tx
    with _system(), tx() as conn:
        if conn.dialect.name == "postgresql":
            # Two protections to remove: the trigger, and row-level security, which gives no one
            # the right to change or remove a row.
            conn.execute(text("ALTER TABLE audit_log DISABLE TRIGGER USER"))
            conn.execute(text("ALTER TABLE audit_log NO FORCE ROW LEVEL SECURITY"))
            assert conn.execute(text(statement), params).rowcount >= 1
            conn.execute(text("ALTER TABLE audit_log FORCE ROW LEVEL SECURITY"))
            conn.execute(text("ALTER TABLE audit_log ENABLE TRIGGER USER"))
        else:
            triggers = conn.execute(text("SELECT sql FROM sqlite_master WHERE type = 'trigger' "
                                         "AND tbl_name = 'audit_log'")).scalars().all()
            assert len(triggers) == 2
            for name in ("audit_log_no_update", "audit_log_no_delete"):
                conn.execute(text(f"DROP TRIGGER {name}"))
            conn.execute(text(statement), params)
            for trigger in triggers:
                conn.execute(text(trigger))


def test_every_action_is_sealed_into_its_organisations_chain(client, auth, submit):
    from backend.app.platform import audit
    submit()
    add_user("admin@other-bank.example", role="admin", company="Other Bank")
    from backend.tests.support import GOOD_PASSWORD
    assert client.post("/api/auth/login", json={"email": "admin@other-bank.example",
                                                "password": GOOD_PASSWORD}).status_code == 200
    client.post("/api/auth/login", json={"email": "nobody@nowhere.example", "password": "wrong-password"})

    result = client.get("/api/audit-log/verify", headers=auth(COMPLIANCE)).json()
    assert result["intact"] and result["problem"] is None
    assert result["sealed_entries"] >= 3 and result["unsealed_entries"] == 0 and len(result["head_hash"]) == 64

    entries = client.get("/api/audit-log?limit=500", headers=auth(COMPLIANCE)).json()["entries"]
    numbers = sorted(entry["seq"] for entry in entries)
    assert numbers == list(range(1, len(entries) + 1))
    by_number = {entry["seq"]: entry for entry in entries}
    assert by_number[1]["prev_hash"] == audit.GENESIS
    for number in numbers[1:]:
        assert by_number[number]["prev_hash"] == by_number[number - 1]["entry_hash"]
    # Each organisation has a chain of its own, and so do entries that belong to none.
    from backend.app.platform.db import tx
    with _system(), tx() as conn:
        chains = dict(conn.execute(text("SELECT chain, count(*) FROM audit_log GROUP BY chain")).all())
    assert len(chains) == 3 and chains["system"] == 1 and chains[_org(client, auth)] == len(entries)


def test_the_database_refuses_to_change_or_remove_an_entry(client, auth, submit):
    from backend.app.platform.db import tx
    submit()
    org = _org(client, auth)
    before = client.get("/api/audit-log/verify", headers=auth(COMPLIANCE)).json()
    from backend.app.platform import tenancy
    for scope in (None, org):
        for statement in ("UPDATE audit_log SET detail = 'rewritten'", "DELETE FROM audit_log"):
            try:
                with tenancy.scoped(scope), tx() as conn:
                    touched = conn.execute(text(statement)).rowcount
            except Exception as error:
                assert "append-only" in str(error)          # the trigger refused it
            else:
                assert touched == 0                         # row-level security let it reach no row
    after = client.get("/api/audit-log/verify", headers=auth(COMPLIANCE)).json()
    assert after["intact"] and after["head_hash"] == before["head_hash"]
    assert after["sealed_entries"] == before["sealed_entries"]


def test_the_trigger_alone_refuses_a_change(client, auth, submit):
    """With row-level security out of the way (SQLite has none), the trigger still says no."""
    from backend.app.platform.db import tx
    submit()
    with pytest.raises(Exception, match="append-only"), _system(), tx() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("ALTER TABLE audit_log NO FORCE ROW LEVEL SECURITY"))
        conn.execute(text("DELETE FROM audit_log"))
    assert client.get("/api/audit-log/verify", headers=auth(COMPLIANCE)).json()["intact"]


@pytest.mark.parametrize("statement, kind", [
    ("UPDATE audit_log SET detail = 'nothing to see' WHERE chain = :org AND seq = 2", "changed"),
    ("UPDATE audit_log SET user_email = 'someone.else@company.com' WHERE chain = :org AND seq = 2", "changed"),
    ("DELETE FROM audit_log WHERE chain = :org AND seq = 2", "missing"),
    ("UPDATE audit_log SET seq = seq + 100 WHERE chain = :org AND seq >= 2", "missing"),
])
def test_a_change_made_behind_the_applications_back_is_found(client, auth, submit, statement, kind):
    submit()
    org = _org(client, auth)
    before = client.get("/api/audit-log/verify", headers=auth(COMPLIANCE)).json()
    assert before["intact"] and before["sealed_entries"] >= 3
    _tamper(statement, org=org)
    after = client.get("/api/audit-log/verify", headers=auth(COMPLIANCE)).json()
    assert not after["intact"] and after["problem"]["kind"] == kind and after["problem"]["seq"] == 2


def test_an_entry_rewritten_with_a_recomputed_hash_breaks_the_next_link(client, auth, submit):
    """Recomputing the hash of a changed entry does not help: the next entry still points at the old one."""
    from backend.app.platform import audit
    from backend.app.platform.db import one_row, tx
    submit()
    org = _org(client, auth)
    with _system(), tx() as conn:
        entry = one_row(conn.execute(text("SELECT * FROM audit_log WHERE chain = :org AND seq = 2"), {"org": org}))
    entry["detail"] = "rewritten carefully"
    _tamper("UPDATE audit_log SET detail = :detail, entry_hash = :hash WHERE chain = :org AND seq = 2",
            org=org, detail=entry["detail"], hash=audit.seal(entry))
    after = client.get("/api/audit-log/verify", headers=auth(COMPLIANCE)).json()
    assert not after["intact"] and after["problem"] == {
        "seq": 3, "kind": "broken_link", "detail": "Entry 3 does not follow the entry before it."}


def test_entries_written_at_the_same_moment_still_form_one_chain(client, auth):
    from backend.app.platform import audit
    org = _org(client, auth)
    user = client.get("/api/auth/me", headers=auth(COMPLIANCE)).json()
    before = audit.verify_chain(org)["sealed_entries"]
    errors = []

    def write(worker):
        try:
            for step in range(8):
                audit.log_action(user["id"], user["email"], "test_action", "test", f"{worker}-{step}")
        except Exception as error:      # pragma: no cover - reported below
            errors.append(error)
    threads = [threading.Thread(target=write, args=(worker,)) for worker in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    result = audit.verify_chain(org)
    assert result["intact"] and result["sealed_entries"] == before + 48


def test_entries_from_before_sealing_are_counted_not_failed(client, auth):
    from backend.app.platform import audit
    from backend.app.platform.db import new_id, now, tx
    org = _org(client, auth)
    with _system(), tx() as conn:
        conn.execute(text("INSERT INTO audit_log (id, org_id, action, entity_type, entity_id, detail, ip_address, "
                          "timestamp) VALUES (:id, :org, 'login', '', '', '', '', :at)"),
                     {"id": new_id(), "org": org, "at": now()})
    result = audit.verify_chain(org)
    assert result["intact"] and result["unsealed_entries"] == 1


def test_another_organisation_and_submitters_cannot_check_or_read_our_log(client, auth, submit):
    submit()
    assert client.get("/api/audit-log/verify", headers=auth(SUBMITTER)).status_code == 403
    add_user("admin@other-bank.example", role="admin", company="Other Bank")
    from backend.tests.support import GOOD_PASSWORD
    token = client.post("/api/auth/login", json={"email": "admin@other-bank.example",
                                                 "password": GOOD_PASSWORD}).json()["token"]
    theirs = client.get("/api/audit-log/verify", headers={"Authorization": f"Bearer {token}"}).json()
    ours = client.get("/api/audit-log/verify", headers=auth(COMPLIANCE)).json()
    assert theirs["sealed_entries"] == 1 and ours["sealed_entries"] >= 3 and theirs["head_hash"] != ours["head_hash"]


# ── The evidence pack ───────────────────────────────────────────────────────

def _pack(client, headers, **params):
    reply = client.get("/api/admin/evidence-pack", headers=headers, params=params)
    assert reply.status_code == 200, reply.text
    assert reply.headers["content-type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(reply.content))
    return {name: archive.read(name).decode() for name in archive.namelist()}


def test_the_evidence_pack_holds_the_log_the_people_and_the_settings(client, auth, submit, tmp_path):
    submit(title="Autumn mailer")
    add_user("admin@other-bank.example", role="admin", company="Other Bank")
    files = _pack(client, auth(ADMIN))
    assert set(files) == {"README.txt", "audit-log.csv", "audit-log.jsonl", "audit-chain.json", "verify_audit_log.py",
                          "access-review.csv", "security-settings.json", "library-sources.csv", "accuracy-check.json"}
    assert "Acme Financial" in files["README.txt"] and "intact" in files["README.txt"]
    chain = json.loads(files["audit-chain.json"])
    assert chain["intact"] and chain["head_hash"] in files["README.txt"]
    # The export is itself on the record, and in the pack.
    assert "evidence_pack_exported" in files["audit-log.csv"]
    lines = [json.loads(line) for line in files["audit-log.jsonl"].splitlines()]
    assert len(lines) == chain["sealed_entries"] and {line["chain"] for line in lines} == {chain_id(client, auth)}
    # Who has access: everyone in this organisation and nobody else.
    review = files["access-review.csv"]
    for email in (ADMIN, COMPLIANCE, SUBMITTER):
        assert email in review
    assert "other-bank" not in "".join(files.values())
    settings = json.loads(files["security-settings.json"])
    assert settings["passwords"]["minimum_length"] == 12 and settings["sign_in"]["session_length_hours"] == 12
    assert settings["audit_log"]["append_only"] and "organisation_separation" in settings
    # No secret of any kind.
    everything = "".join(files.values())
    import os
    assert os.environ["SECRET_KEY"] not in everything and "argon2" not in everything and "password_hash" not in everything

    # The check that ships in the pack works on its own, and catches a changed line.
    for name in ("verify_audit_log.py", "audit-log.jsonl"):
        (tmp_path / name).write_text(files[name], encoding="utf-8")
    run = subprocess.run([sys.executable, "-I", str(tmp_path / "verify_audit_log.py"), str(tmp_path / "audit-log.jsonl")],
                         capture_output=True, text=True)
    assert run.returncode == 0 and "unbroken chain" in run.stdout and chain["head_hash"] in run.stdout
    changed = files["audit-log.jsonl"].replace("Autumn mailer", "Winter mailer")
    assert changed != files["audit-log.jsonl"]
    (tmp_path / "audit-log.jsonl").write_text(changed, encoding="utf-8")
    run = subprocess.run([sys.executable, "-I", str(tmp_path / "verify_audit_log.py"), str(tmp_path / "audit-log.jsonl")],
                         capture_output=True, text=True)
    assert run.returncode == 1 and "FAILED" in run.stdout
    dropped = "\n".join(files["audit-log.jsonl"].splitlines()[:1] + files["audit-log.jsonl"].splitlines()[2:]) + "\n"
    (tmp_path / "audit-log.jsonl").write_text(dropped, encoding="utf-8")
    run = subprocess.run([sys.executable, "-I", str(tmp_path / "verify_audit_log.py"), str(tmp_path / "audit-log.jsonl")],
                         capture_output=True, text=True)
    assert run.returncode == 1 and "missing" in run.stdout


def chain_id(client, auth):
    return _org(client, auth)


def test_a_cell_that_looks_like_a_formula_cannot_run_in_a_spreadsheet(client, auth):
    assert client.post("/api/auth/users", headers=auth(ADMIN), json={
        "email": "formula@company.com", "name": "=HYPERLINK(\"http://evil.example\")", "role": "submitter",
        "password": "a long enough passphrase 42"}).status_code == 200
    review = _pack(client, auth(ADMIN))["access-review.csv"]
    assert "'=HYPERLINK" in review and ",=HYPERLINK" not in review


def test_only_an_administrator_gets_the_pack_and_the_security_overview(client, auth):
    for email in (COMPLIANCE, SUBMITTER):
        assert client.get("/api/admin/evidence-pack", headers=auth(email)).status_code == 403
        assert client.get("/api/admin/security", headers=auth(email)).status_code == 403
    assert client.get("/api/admin/evidence-pack").status_code == 401
    overview = client.get("/api/admin/security", headers=auth(ADMIN)).json()
    assert overview["audit_chain"]["intact"] and overview["sso"]["configured"] is False
    separation = overview["settings"]["organisation_separation"]
    assert separation["mode"] in ("database", "application") and separation["detail"]
