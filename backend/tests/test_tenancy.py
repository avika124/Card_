"""Organisations are kept apart twice: by the application's own filters, and, on Postgres,
by the database, which hides another organisation's rows from any query that forgot one."""
import os
import re

import pytest

from backend.tests.support import ADMIN, COMPLIANCE, SUBMITTER, add_user, drain_jobs

MARK = "ZEBRAQUARTZ"
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
POSTGRES = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="row-level security exists only on Postgres")


def _headers(client, email):
    from backend.tests.support import GOOD_PASSWORD
    reply = client.post("/api/auth/login", json={"email": email, "password": GOOD_PASSWORD})
    assert reply.status_code == 200, reply.text
    return {"Authorization": f"Bearer {reply.json()['token']}"}


def _routes(client):
    """Every route of the API, from its own description: (method, path)."""
    paths = client.app.openapi()["paths"]
    return sorted((method.upper(), path) for path, methods in paths.items() for method in methods
                  if path.startswith("/api") and method in ("get", "post", "delete"))


def _seed_first_organisation(client, auth, submit):
    """Give the first organisation something in every store, each piece carrying MARK."""
    reviewer, writer = auth(COMPLIANCE), auth(SUBMITTER)
    submit(title=f"{MARK} spring campaign", text=f"Get 0% intro APR on the best card. {MARK} terms apply.")
    assert client.post("/api/kb/ingest", headers=reviewer, data={
        "source": f"{MARK} notes", "regulation": "tila", "text": f"{MARK} " + "Regulation Z requires clear disclosure. " * 20,
    }).status_code == 200
    assert client.post("/api/memory/documents", headers=reviewer, data={
        "source": f"{MARK} mailer", "doc_type": "marketing", "text": f"{MARK} " + "Our earlier mailer promised no annual fee. " * 20,
    }).status_code == 200
    assert client.post("/api/reg-monitor/watches", headers=reviewer, json={
        "url": "https://www.consumerfinance.gov/rules-policy/", "name": f"{MARK} page", "regulation": "udaap"}).status_code == 200
    offer = client.post("/api/offers", headers=writer, json={"name": f"{MARK} card", "tier": "no_fee", "card_type": "cash_back"})
    assert offer.status_code == 200, offer.text
    assert client.post("/api/offers/wordings", headers=reviewer, json={
        "block_key": "t_grace", "text": f"{MARK}: you have {{grace_days}} days to pay in full and avoid interest."}).status_code == 200
    assert client.post(f"/api/offers/{offer.json()['offer']['id']}/submit", headers=writer).status_code == 200
    drain_jobs()
    add_user(f"{MARK.lower()}@company.com", role="submitter")


def _everything_visible(client, headers, routes):
    """The body of every route that takes no id, as this user sees it."""
    seen = {}
    for method, path in routes:
        if method == "GET" and "{" not in path:
            reply = client.get(path, headers=headers)
            seen[path] = (reply.status_code, reply.text)
    return seen


def test_a_second_organisation_finds_nothing_of_the_first_on_any_route(client, auth, submit):
    _seed_first_organisation(client, auth, submit)
    routes = _routes(client)
    assert len(routes) > 60

    ours = {email: _everything_visible(client, auth(email), routes) for email in (ADMIN, COMPLIANCE, SUBMITTER)}
    our_text = " ".join(body for seen in ours.values() for _, body in seen.values())
    assert our_text.count(MARK) > 15, "the first organisation must be able to see its own data"
    our_ids = set(_UUID.findall(our_text))
    assert len(our_ids) > 15
    # Routes whose answer changes by itself (clocks, heartbeats) cannot be compared before and after.
    again = _everything_visible(client, auth(ADMIN), routes)
    steady = [path for path, answer in ours[ADMIN].items() if again[path] == answer]
    assert len(steady) > 20

    add_user("admin@other-bank.example", role="admin", company="Other Bank")
    add_user("writer@other-bank.example", role="submitter", company="Other Bank")
    for email in ("admin@other-bank.example", "writer@other-bank.example"):
        theirs = _headers(client, email)
        # 1. Nothing of ours on any list, search, report or export.
        for path, (_status, body) in _everything_visible(client, theirs, routes).items():
            assert MARK not in body and MARK.lower() not in body, f"{email} sees our data on {path}"
            leaked = our_ids & set(_UUID.findall(body))
            assert not leaked, f"{email} sees our ids on {path}: {sorted(leaked)[:3]}"
        assert client.get("/api/kb/retrieve?q=regulation z requires clear disclosure", headers=theirs).json()["results"] == []
        assert client.get("/api/memory/documents?doc_type=marketing", headers=theirs).json()["documents"] == []
        # 2. Asking for one of our records, by its id or its name, never succeeds, whatever the route.
        for method, path in routes:
            if "{" not in path:
                continue
            for ours_key in sorted(our_ids) + [f"{MARK} notes", f"{MARK} mailer"]:
                url = re.sub(r"\{[^}]+\}", ours_key, path)
                reply = client.request(method, url, headers=theirs, **({"json": {}} if method == "POST" else {}))
                assert MARK not in reply.text, f"{email}: {method} {url} shows our data"
                # Removing something by a name that is not theirs is allowed to answer "nothing removed";
                # step 3 checks that nothing of ours was.
                if method != "DELETE":
                    assert reply.status_code >= 400, f"{email}: {method} {url} answered {reply.status_code}"

    # 3. And none of those attempts changed or removed anything of ours.
    after = _everything_visible(client, auth(ADMIN), routes)
    for path in steady:
        if path in ("/api/audit-log", "/api/analytics/export/audit-log", "/api/notifications"):
            continue
        assert after[path] == ours[ADMIN][path], f"{path} changed"
    assert MARK in after["/api/submissions"][1] and MARK in after["/api/offers"][1]


def test_a_request_is_bound_to_its_users_organisation_and_sign_in_to_none(client, auth, monkeypatch):
    from backend.app.identity import api as identity_api
    from backend.app.platform import audit, tenancy
    seen = []
    real_log, real_lookup = audit.get_audit_log, identity_api.get_user_by_email
    monkeypatch.setattr(audit, "get_audit_log", lambda *a, **k: seen.append(tenancy.current()) or real_log(*a, **k))
    monkeypatch.setattr(identity_api, "get_user_by_email",
                        lambda email: seen.append(tenancy.current()) or real_lookup(email))

    ours = client.get("/api/auth/me", headers=auth(COMPLIANCE)).json()["org_id"]
    add_user("admin@other-bank.example", role="admin", company="Other Bank")
    theirs_headers = _headers(client, "admin@other-bank.example")
    theirs = client.get("/api/auth/me", headers=theirs_headers).json()["org_id"]
    seen.clear()

    client.get("/api/audit-log", headers=auth(COMPLIANCE))
    client.get("/api/audit-log", headers=theirs_headers)
    client.get("/api/audit-log", headers=auth(COMPLIANCE))
    client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x" * 12})
    assert seen == [ours, theirs, ours, tenancy.SYSTEM]
    assert tenancy.current() == tenancy.SYSTEM          # nothing leaks out of a finished request


def test_a_background_job_is_bound_to_the_organisation_it_was_queued_for(client, auth, submit, monkeypatch):
    from backend.app.platform import llm as model
    from backend.app.platform import tenancy
    seen = []
    real = model.complete_json
    monkeypatch.setattr(model, "complete_json", lambda **k: seen.append(tenancy.current()) or real(**k))
    submit()
    ours = client.get("/api/auth/me", headers=auth(COMPLIANCE)).json()["org_id"]
    assert seen and set(seen) == {ours}


@POSTGRES
def test_the_database_itself_hides_other_organisations_rows(client, auth, submit):
    """Deliberately unfiltered queries, as a forgotten filter would be."""
    from sqlalchemy import insert, select, text, update

    from backend.app.platform import db, schema, tenancy
    from backend.app.platform.db import new_id, now, tx
    assert db.isolation_status()["enforced"], db.isolation_status()

    _seed_first_organisation(client, auth, submit)
    add_user("admin@other-bank.example", role="admin", company="Other Bank")
    theirs_headers = _headers(client, "admin@other-bank.example")
    assert client.post("/api/submissions", data={"title": "Their campaign", "text": "A plain offer letter. " * 5,
                                                 "regulations": "udaap", "run_conflict": "false"},
                       headers=theirs_headers).status_code == 200
    drain_jobs()
    ours = client.get("/api/auth/me", headers=auth(COMPLIANCE)).json()["org_id"]
    theirs = client.get("/api/auth/me", headers=theirs_headers).json()["org_id"]

    by_org = ("users", "submissions", "notifications", "reg_watches", "library_chunks", "offers", "offer_wordings")
    with tenancy.scoped(None), tx() as conn:        # the system scope sees both
        everything = {name: conn.execute(text(f"SELECT count(*) FROM {name}")).scalar() for name in by_org}
        assert conn.execute(text("SELECT count(DISTINCT org_id) FROM submissions")).scalar() == 2
    with tenancy.scoped(theirs), tx() as conn:
        for name in by_org:
            owners = set(conn.execute(text(f"SELECT org_id FROM {name}")).scalars())
            assert owners <= {theirs}, f"{name} shows another organisation's rows"
            assert conn.execute(text(f"SELECT count(*) FROM {name}")).scalar() < everything[name]
        # Rows that belong to a submission follow it.
        assert conn.execute(text("SELECT count(*) FROM findings f JOIN submissions s ON s.id = f.submission_id "
                                 "WHERE s.org_id <> :me"), {"me": theirs}).scalar() == 0
        visible = conn.execute(text("SELECT count(*) FROM findings")).scalar()
        assert set(conn.execute(text("SELECT org_id FROM audit_log")).scalars()) <= {theirs}
        # Changing or removing our rows touches nothing...
        assert conn.execute(update(schema.submissions).values(title="taken over")).rowcount == 1
        assert conn.execute(text("DELETE FROM offers")).rowcount == 0
    with tenancy.scoped(None), tx() as conn:
        assert conn.execute(text("SELECT count(*) FROM findings")).scalar() > visible
        titles = dict(conn.execute(select(schema.submissions.c.org_id, schema.submissions.c.title)).all())
        assert titles[theirs] == "taken over" and MARK in titles[ours]
    # ...and a row cannot be written into, or moved to, another organisation.
    for statement in (
        insert(schema.reg_watches).values(id=new_id(), org_id=ours, regulation="udaap", source_url="https://x.example/",
                                          source_name="planted", last_content_hash="", created_by="x", is_active=True,
                                          created_at=now()),
        update(schema.submissions).values(org_id=ours),
    ):
        with pytest.raises(Exception, match="row-level security"), tenancy.scoped(theirs), tx() as conn:
            conn.execute(statement)

    # A connection that names no organisation works in the system scope, like the schedules do.
    # (That is what lets the previous version keep serving while this one is being rolled out.)
    raw = db.get_engine().raw_connection()
    try:
        cursor = raw.cursor()
        role = db.get_settings().database_role
        if role:
            cursor.execute(f"SET ROLE {role}")
        cursor.execute("SELECT count(DISTINCT org_id) FROM submissions")
        assert cursor.fetchone()[0] == 2
    finally:
        raw.rollback()
        raw.close()


@POSTGRES
def test_turning_isolation_off_is_reported(client, monkeypatch):
    from backend.app.platform import db
    from backend.tests.support import reload_settings
    assert db.isolation_status()["mode"] == "database"
    monkeypatch.setenv("TENANT_ISOLATION", "off")
    reload_settings()
    try:
        status = db.isolation_status()
        assert not status["enforced"] and "TENANT_ISOLATION" in status["detail"]
    finally:
        monkeypatch.undo()
        reload_settings()
