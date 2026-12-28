"""The parts added with the new foundations: the job queue and schedules, the AI
client, health checks, and the separation of each organisation's data."""
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from backend.tests.support import ADMIN, COMPLIANCE, GOOD_PASSWORD, SUBMITTER, add_user, drain_jobs

REG_TEXT = ("Creditors must disclose the annual percentage rate clearly and conspicuously in every "
            "advertisement that states a triggering term. ") * 12


def _login(client, email, password=GOOD_PASSWORD):
    reply = client.post("/api/auth/login", json={"email": email, "password": password})
    assert reply.status_code == 200, reply.text
    return {"Authorization": f"Bearer {reply.json()['token']}"}


# ── Health ──────────────────────────────────────────────────────────────────

def test_health_checks_need_no_sign_in(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ok", "database": "ok"}


def test_operations_page_is_for_admins_and_lists_the_daily_schedules(client, auth):
    assert client.get("/api/admin/operations", headers=auth(COMPLIANCE)).status_code == 403
    ops = client.get("/api/admin/operations", headers=auth(ADMIN)).json()
    assert {s["name"]: s["kind"] for s in ops["schedules"]} == {
        "market-pricing-daily": "market.refresh", "regulations-daily": "regulations.check_all"}
    assert all(s["enabled"] and s["next_run_at"] for s in ops["schedules"])
    assert ops["failed_jobs"] == [] and ops["queue"].get("queued", 0) == 0


# ── Job queue ───────────────────────────────────────────────────────────────

@pytest.fixture
def queue(database, monkeypatch):
    from backend.app.platform import jobs
    monkeypatch.setattr(jobs, "HANDLERS", dict(jobs.HANDLERS))   # registrations made here do not leak
    return jobs


def test_a_job_runs_once_and_keeps_its_result(queue):
    seen = []

    @queue.register("test.echo")
    def echo(payload):
        seen.append(payload)
        return {"echo": payload["n"]}

    job_id, created = queue.enqueue("test.echo", {"n": 7})
    assert created and queue.get_job(job_id)["status"] == "queued"
    assert queue.run_pending() == 1 and queue.run_pending() == 0
    job = queue.get_job(job_id)
    assert seen == [{"n": 7}] and job["status"] == "succeeded" and job["result"] == {"echo": 7}


def test_the_same_work_is_not_queued_twice(queue):
    queue.register("test.noop")(lambda payload: None)
    first, created = queue.enqueue("test.noop", dedupe_key="only-one")
    again, created_again = queue.enqueue("test.noop", dedupe_key="only-one")
    assert created and not created_again and again == first and queue.is_active("only-one")
    queue.run_pending()
    assert not queue.is_active("only-one")
    assert queue.enqueue("test.noop", dedupe_key="only-one")[1] is True   # allowed again once finished


def test_a_failing_job_is_retried_later_then_given_up(queue):
    from backend.app.platform.db import tx
    from backend.app.platform.schema import jobs as jobs_table
    gave_up = []

    @queue.register("test.flaky", max_attempts=2, on_give_up=lambda payload, message: gave_up.append(message))
    def flaky(payload):
        raise RuntimeError("upstream is down")

    job_id, _ = queue.enqueue("test.flaky")
    queue.run_pending()
    job = queue.get_job(job_id)
    assert job["status"] == "queued" and job["attempts"] == 1 and "upstream is down" in job["last_error"]
    assert queue.run_pending() == 0 and gave_up == []          # waiting for its retry time

    with tx() as conn:                                          # the retry time arrives
        conn.execute(update(jobs_table).values(run_after=queue.now() - timedelta(seconds=1)))
    queue.run_pending()
    job = queue.get_job(job_id)
    assert job["status"] == "failed" and job["attempts"] == 2
    assert gave_up == ["RuntimeError: upstream is down"]


def test_a_permanent_failure_is_not_retried(queue):
    @queue.register("test.bad", max_attempts=5)
    def bad(payload):
        raise queue.PermanentJobError("the input can never work")

    job_id, _ = queue.enqueue("test.bad")
    queue.run_pending()
    job = queue.get_job(job_id)
    assert job["status"] == "failed" and job["attempts"] == 1 and job["last_error"] == "the input can never work"


def test_a_job_whose_worker_died_is_picked_up_again(queue):
    from backend.app.platform.db import tx
    from backend.app.platform.schema import jobs as jobs_table
    ran = []
    queue.register("test.slow", max_attempts=2)(lambda payload: ran.append(1))
    job_id, _ = queue.enqueue("test.slow")
    assert queue.claim("worker-that-dies")["id"] == job_id
    assert queue.recover_stale() == 0                           # only just started: leave it alone
    with tx() as conn:
        conn.execute(update(jobs_table).values(locked_at=queue.now() - timedelta(minutes=10)))
    assert queue.recover_stale() == 1 and queue.get_job(job_id)["status"] == "queued"
    queue.run_pending()
    assert ran == [1] and queue.get_job(job_id)["status"] == "succeeded"


def test_two_workers_never_take_the_same_job(queue):
    queue.register("test.noop")(lambda payload: None)
    queue.enqueue("test.noop")
    assert queue.claim("a") is not None and queue.claim("b") is None


def test_a_due_schedule_queues_its_job_exactly_once(queue):
    from backend.app.platform.db import tx
    from backend.app.platform.schema import schedules
    queue.ensure_schedules()
    queue.ensure_schedules()                                    # safe to repeat
    assert len(queue.list_schedules()) == 2 and queue.tick_schedules() == 0   # nothing due yet

    with tx() as conn:
        conn.execute(update(schedules).where(schedules.c.name == "market-pricing-daily")
                     .values(next_run_at=queue.now() - timedelta(minutes=5)))
    assert queue.tick_schedules() == 1 and queue.tick_schedules() == 0
    assert [job["kind"] for job in queue.list_jobs(status="queued")] == ["market.refresh"]
    with tx() as conn:
        following = conn.execute(select(schedules.c.next_run_at).where(
            schedules.c.name == "market-pricing-daily")).scalar()
    assert timedelta(hours=23) < following - queue.now() < timedelta(hours=25)


def test_the_embedded_worker_stands_aside_for_a_separate_worker(queue, monkeypatch):
    from backend.tests.support import reload_settings
    monkeypatch.setenv("EMBEDDED_WORKER", "auto")
    reload_settings()
    embedded = queue.Worker(kind="embedded")
    assert embedded._standing_aside() is False
    queue.beat("worker-1", "worker")
    assert embedded._standing_aside() is True and queue.Worker(kind="worker")._standing_aside() is False
    monkeypatch.undo()
    reload_settings()


# ── Analysis as a background job ────────────────────────────────────────────

def test_a_submission_waits_as_a_job_until_the_worker_runs_it(client, auth, llm):
    data = {"title": "Queued", "text": "0% intro APR. Terms apply.", "regulations": "udaap", "run_conflict": "false"}
    sid = client.post("/api/submissions", data=data, headers=auth(SUBMITTER)).json()["id"]
    waiting = client.get(f"/api/submissions/{sid}/status", headers=auth(SUBMITTER)).json()
    assert waiting["status"] == "analyzing" and waiting["done"] is False and llm.calls == []
    assert drain_jobs() == 1 and drain_jobs() == 0
    done = client.get(f"/api/submissions/{sid}/status", headers=auth(SUBMITTER)).json()
    assert done["done"] is True and done["finding_count"] == 3 and done["overall_risk"] == "high"


def test_a_cut_off_reply_fails_the_submission_with_a_clear_reason(client, auth, llm):
    llm.stop_reason = "max_tokens"
    data = {"title": "Long", "text": "0% intro APR.", "regulations": "udaap", "run_conflict": "false"}
    sid = client.post("/api/submissions", data=data, headers=auth(SUBMITTER)).json()["id"]
    drain_jobs()
    status = client.get(f"/api/submissions/{sid}/status", headers=auth(SUBMITTER)).json()
    assert status["status"] == "failed" and "cut off" in status["error"]
    ops = client.get("/api/admin/operations", headers=auth(ADMIN)).json()
    assert [job["kind"] for job in ops["failed_jobs"]] == ["compliance.analyze_submission"]


# ── AI client ───────────────────────────────────────────────────────────────

def _ask():
    from backend.app.compliance.service import COMPLIANCE_SCHEMA
    from backend.app.platform import llm as client
    return client.complete_json(purpose="test", system="s", user="u", schema=COMPLIANCE_SCHEMA)


def _usage_log():
    from backend.app.platform.db import all_rows, tx
    from backend.app.platform.schema import llm_calls
    with tx() as conn:
        return all_rows(conn.execute(select(llm_calls).order_by(llm_calls.c.created_at)))


def test_ai_calls_ask_for_a_fixed_shape_and_are_logged_with_their_cost(database, llm):
    assert _ask()["overall_risk"] == "high"
    sent = llm.calls[0]
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert "temperature" not in sent and "thinking" not in sent
    [entry] = _usage_log()
    assert entry["status"] == "ok" and entry["purpose"] == "test" and entry["input_tokens"] > 0


def test_a_model_that_refuses_the_schema_is_asked_in_the_prompt_instead(database, llm, monkeypatch):
    import anthropic
    import httpx

    from backend.app.platform import llm as client
    monkeypatch.setattr(client, "_schema_unsupported", set())
    refusal = anthropic.BadRequestError(
        "output_config.format: json_schema is not supported for this model",
        response=httpx.Response(400, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")), body=None)
    real = llm._create

    def create(**kwargs):
        if "output_config" in kwargs:
            llm.calls.append(kwargs)
            raise refusal
        return real(**kwargs)

    monkeypatch.setattr(llm, "_create", create)
    assert _ask()["overall_risk"] == "high"
    assert ["output_config" in call for call in llm.calls] == [True, False]
    assert _ask() and "output_config" not in llm.calls[-1] and len(llm.calls) == 3    # remembered


@pytest.mark.parametrize("stop_reason, words", [
    ("max_tokens", "cut off"), ("refusal", "declined"), ("schema_enforcement_failed", "expected format")])
def test_an_unusable_reply_is_an_error_not_a_result(database, llm, stop_reason, words):
    from backend.app.platform.llm import LLMError
    llm.stop_reason = stop_reason
    with pytest.raises(LLMError, match=words):
        _ask()
    assert _usage_log()[-1]["status"] == "error"
    assert len(llm.calls) == (2 if stop_reason == "schema_enforcement_failed" else 1)   # that one is resent once


def test_a_rejected_api_key_is_reported_plainly(database, llm):
    import anthropic
    import httpx

    from backend.app.platform.llm import LLMError
    llm.error = anthropic.AuthenticationError(
        "invalid x-api-key",
        response=httpx.Response(401, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")), body=None)
    with pytest.raises(LLMError, match="rejected the server's API key"):
        _ask()


# ── Each organisation's data stays its own ──────────────────────────────────

def test_reference_text_and_company_memory_are_separate_per_organisation(client, auth):
    add_user("ops@other.example", role="compliance", company="Other Bank")
    ours, theirs = auth(COMPLIANCE), _login(client, "ops@other.example")

    client.post("/api/kb/ingest", data={"source": "Reg Z notes", "regulation": "tila", "text": REG_TEXT}, headers=ours)
    client.post("/api/memory/documents", data={"source": "Spring flyer", "text": REG_TEXT}, headers=ours)
    assert client.get("/api/kb/stats", headers=ours).json()["total_chunks"] > 0
    assert client.get("/api/memory/stats", headers=ours).json()["total"] > 0

    assert client.get("/api/kb/stats", headers=theirs).json()["total_chunks"] == 0
    assert client.get("/api/kb/sources", headers=theirs).json()["sources"] == []
    assert client.get("/api/kb/retrieve", params={"q": "annual percentage rate"}, headers=theirs).json()["results"] == []
    assert client.get("/api/memory/stats", headers=theirs).json()["total"] == 0
    assert client.get("/api/memory/documents", headers=theirs).json()["documents"] == []

    # Deleting by name from another organisation removes nothing of ours.
    assert client.delete("/api/kb/sources/Reg Z notes", headers=theirs).json()["chunks_removed"] == 0
    assert client.get("/api/kb/stats", headers=ours).json()["total_chunks"] > 0


def test_the_audit_trail_shows_only_the_readers_own_organisation(client, auth, submit):
    add_user("ops@other.example", role="compliance", company="Other Bank")
    submit()
    theirs = _login(client, "ops@other.example")
    ours = client.get("/api/audit-log", headers=auth(COMPLIANCE)).json()["entries"]
    seen_by_them = client.get("/api/audit-log", headers=theirs).json()["entries"]
    assert any(entry["action"] == "submit" for entry in ours)
    assert all(entry["user_email"] == "ops@other.example" for entry in seen_by_them)


# ── When the database is briefly unavailable ────────────────────────────────

def test_a_job_outcome_is_recorded_once_the_database_is_back(queue, monkeypatch):
    from sqlalchemy.exc import OperationalError
    queue.register("test.noop")(lambda payload: {"done": True})
    job_id, _ = queue.enqueue("test.noop")
    job = queue.claim("w")

    real_tx, failures = queue.tx, [2]

    def flaky_tx():
        if failures[0] > 0:
            failures[0] -= 1
            raise OperationalError("UPDATE jobs", {}, Exception("connection refused"))
        return real_tx()

    monkeypatch.setattr(queue, "tx", flaky_tx)
    assert queue.run_job(job) == "succeeded"
    monkeypatch.undo()
    assert queue.get_job(job_id)["status"] == "succeeded"


def test_a_database_outage_is_reported_as_temporarily_unavailable(client, auth, monkeypatch):
    from sqlalchemy.exc import OperationalError

    from backend.app.platform import api
    headers = auth(COMPLIANCE)

    def down(*args, **kwargs):
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    monkeypatch.setattr(api.audit, "get_audit_log", down)
    reply = client.get("/api/audit-log", headers=headers)
    assert reply.status_code == 503 and "temporarily unavailable" in reply.json()["detail"]
    assert "connection refused" not in reply.text


def test_an_unexpected_error_is_logged_and_hidden_from_the_caller(llm, monkeypatch):
    from fastapi.testclient import TestClient

    from backend.app.platform import api
    from backend.tests.support import DEMO_PASSWORD, make_app, reset_state
    reset_state()
    with TestClient(make_app(), raise_server_exceptions=False) as client:
        token = client.post("/api/auth/login", json={"email": COMPLIANCE, "password": DEMO_PASSWORD}).json()["token"]
        monkeypatch.setattr(api.audit, "get_audit_log", lambda *a, **k: 1 / 0)
        reply = client.get("/api/audit-log", headers={"Authorization": f"Bearer {token}"})
    assert reply.status_code == 500 and reply.json() == {
        "detail": "Something went wrong on the server. The error has been logged."}
