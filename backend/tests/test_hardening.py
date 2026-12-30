"""Each test here is one way in that an independent security review found, and that must stay closed."""
import io
import time
import zipfile
from types import SimpleNamespace

import pytest

from backend.tests.support import ADMIN, COMPLIANCE, GOOD_PASSWORD, LEGAL, SUBMITTER, add_user, drain_jobs

CARD = {"issuer": "New Bank", "card_name": "New Card", "tier": "no_fee",
        "marketing_url": "https://www.newbank.example/cards/new"}


# ── One request must not be able to stop the service ────────────────────────

def test_a_document_built_to_stall_the_pricing_check_is_given_up_on(client, auth, monkeypatch):
    from backend.app.pricing import optimizer
    monkeypatch.setattr(optimizer, "EXTRACTION_SECONDS", 0.4)
    # Each of these makes one of the patterns take time that grows with the square of the length:
    # minutes for the first two, before there was a limit.
    answers = []
    for text in ("Overlimit" + " " * 150_000 + "x", "in good standing " * 20_000 + "x", "9" * 150_000 + "%"):
        started = time.monotonic()
        reply = client.post("/api/revenue/analyze", headers=auth(SUBMITTER), json={"text": text})
        assert time.monotonic() - started < 3, "the check has to stop at its time limit"
        answers.append(reply.status_code)
        if reply.status_code == 422:
            assert "could not be read from this document in time" in reply.json()["detail"]
    assert answers[:2] == [422, 422] and answers[2] in (200, 422)
    # An ordinary disclosure is unaffected, and so is the next request.
    ordinary = "Annual Percentage Rate (APR) for Purchases 19.24% to 27.24%. Annual Membership Fee None."
    reply = client.post("/api/revenue/analyze", headers=auth(SUBMITTER), json={"text": ordinary})
    assert reply.status_code == 200 and reply.json()["extracted_terms"]["purchase_apr_low"] == 19.24


def test_the_pricing_check_refuses_text_longer_than_a_document_may_be(client, auth):
    reply = client.post("/api/revenue/analyze", headers=auth(SUBMITTER), json={"text": "a" * 400_001})
    assert reply.status_code == 422


def test_a_request_is_cut_off_at_the_size_limit_even_when_it_does_not_say_how_long_it_is(client):
    megabyte = b" " * (1024 * 1024)

    def endless():
        for _ in range(27):
            yield megabyte

    # No Content-Length is sent for a streamed body, so only counting what arrives can stop it.
    reply = client.post("/api/auth/login", content=endless(), headers={"Content-Type": "application/json"})
    assert reply.status_code == 413 and "25 MB" in reply.json()["detail"]


def _word_file(xml_megabytes: int) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", b"<w:t>" + b"A" * (xml_megabytes * 1024 * 1024) + b"</w:t>")
    return buffer.getvalue()


def test_a_word_file_that_unpacks_to_far_more_than_it_weighs_is_refused_unopened(client, auth, monkeypatch):
    from backend.app.documents import extraction
    monkeypatch.setattr(extraction.subprocess, "run", lambda *a, **k: pytest.fail("the file must not reach the reader"))
    bomb = _word_file(13)
    assert len(bomb) < 100 * 1024                      # tiny on the wire
    reply = client.post("/api/submissions", headers=auth(SUBMITTER), data={"title": "Bomb", "regulations": "udaap"},
                        files={"file": ("offer.docx", bomb, "application/octet-stream")})
    assert reply.status_code == 413 and "too large to read once unpacked" in reply.json()["detail"]
    not_a_zip = client.post("/api/submissions", headers=auth(SUBMITTER), data={"title": "Junk", "regulations": "udaap"},
                            files={"file": ("offer.docx", b"PK\x03\x04 not really", "application/octet-stream")})
    assert not_a_zip.status_code == 400


def test_a_page_sent_a_byte_at_a_time_is_given_up_on(monkeypatch):
    from backend.app.platform import http
    clock = [1000.0]
    monkeypatch.setattr(http, "time", SimpleNamespace(monotonic=lambda: clock[0],
                                                      sleep=lambda seconds: clock.__setitem__(0, clock[0] + seconds)))
    asked = []

    class Dripping:
        status_code, headers, is_redirect, is_permanent_redirect = 200, {}, False, False

        def iter_content(self, size):
            while True:
                clock[0] += 20                           # always inside the 25-second wait for the next byte
                yield b"x"

        def close(self):
            pass

    monkeypatch.setattr(http.requests.Session, "request", lambda self, *args, **kwargs: asked.append(1) or Dripping())
    with pytest.raises(http.FetchError) as caught:
        http.fetch("https://slow.example/page", timeout=25)
    assert caught.value.kind == "timeout" and "too slowly" in caught.value.message
    assert len(asked) == 1 and clock[0] - 1000.0 <= 25 * http.TOTAL_TIMEOUT_FACTOR + 25     # no second try past the limit


def test_an_address_that_reaches_a_private_network_through_a_gateway_is_not_fetched(web):
    from backend.app.platform import http
    web.dns["translated.example"] = "64:ff9b::a00:1"          # 10.0.0.1 behind an address translator
    with pytest.raises(http.FetchError) as caught:
        http.check_url("https://translated.example/")
    assert caught.value.kind == "refused"


def test_an_organisation_can_watch_only_so_many_pages(client, auth, monkeypatch):
    from backend.app.regulations import monitor
    already = len(client.get("/api/reg-monitor/watches", headers=auth(COMPLIANCE)).json()["watches"])
    monkeypatch.setattr(monitor, "MAX_WATCHES", already + 2)
    answers = [client.post("/api/reg-monitor/watches", headers=auth(COMPLIANCE), json={
        "url": f"https://www.example.com/rule-{n}", "name": f"Rule {n}", "regulation": "udaap"}).status_code for n in range(3)]
    assert answers == [200, 200, 400]


# ── What one organisation does must not reach another ───────────────────────

def test_only_the_service_operator_changes_the_shared_competitor_list_once_there_are_several_organisations(client, auth, monkeypatch):
    from backend.app.market import api as market_api
    from backend.app.market import sources
    admin = auth(ADMIN)
    builtin = next(row["card_key"] for row in sources.list_sources() if row["is_builtin"])
    assert client.post("/api/market/sources", json=CARD, headers=admin).status_code == 200      # one organisation: its own list

    add_user("boss@otherbank.example", role="admin", company="Other Bank")
    theirs = auth("boss@otherbank.example", GOOD_PASSWORD)
    for headers in (theirs, admin):                                        # neither is the operator
        assert client.post("/api/market/sources", json={**CARD, "card_name": "Second"}, headers=headers).status_code == 403
        paused = client.post(f"/api/market/sources/{builtin}/active", json={"is_active": False}, headers=headers)
        assert paused.status_code == 403 and "service operator" in paused.json()["detail"]
    assert sources.get_source(builtin)["is_active"]

    monkeypatch.setattr(market_api, "get_settings", lambda: SimpleNamespace(admin_email=ADMIN))
    assert client.post(f"/api/market/sources/{builtin}/active", json={"is_active": False}, headers=admin).status_code == 200
    assert client.post(f"/api/market/sources/{builtin}/active", json={"is_active": True}, headers=theirs).status_code == 403


# ── A submitter sees their own documents, wherever they look ────────────────

def test_a_submitter_gets_counts_and_pricing_checks_for_their_own_documents_only(client, auth, submit):
    add_user("second.submitter@company.com", role="submitter")
    colleague = auth("second.submitter@company.com", GOOD_PASSWORD)
    mine = submit(title="Mine: spring email")
    submit(email="second.submitter@company.com", title="Colleague: autumn letter")

    counts = client.get("/api/analytics", headers=colleague).json()
    assert counts["total_submissions"] == 1
    assert [row["title"] for row in counts["recent_submissions"]] == ["Colleague: autumn letter"]
    assert client.get("/api/analytics", headers=auth(COMPLIANCE)).json()["total_submissions"] == 2

    assert client.post("/api/revenue/analyze", headers=colleague, json={"submission_id": mine}).status_code == 403
    assert client.post("/api/revenue/analyze", headers=auth(SUBMITTER), json={"submission_id": mine}).status_code == 200
    assert client.post("/api/revenue/analyze", headers=auth(COMPLIANCE), json={"submission_id": mine}).status_code == 200


# ── Decisions ───────────────────────────────────────────────────────────────

def test_a_document_cannot_be_decided_before_it_has_been_analysed(client, auth, llm):
    made = client.post("/api/submissions", headers=auth(SUBMITTER),
                       data={"title": "Too early", "text": "0% intro APR.", "regulations": "udaap", "run_conflict": "false"})
    sid = made.json()["id"]
    early = client.post(f"/api/submissions/{sid}/review", headers=auth(COMPLIANCE), json={"decision": "approved"})
    assert early.status_code == 409 and "not been analysed" in early.json()["detail"]
    drain_jobs()
    assert client.get(f"/api/submissions/{sid}", headers=auth(COMPLIANCE)).json()["submission"]["status"] == "pending"   # the analysis still ran
    assert client.post(f"/api/submissions/{sid}/review", headers=auth(COMPLIANCE), json={"decision": "approved"}).status_code == 200


def test_deciding_your_own_document_is_recorded_and_can_be_forbidden(client, auth, submit, monkeypatch):
    from backend.app.compliance import api as compliance_api
    own = submit(email=COMPLIANCE, title="My own offer")
    assert client.post(f"/api/submissions/{own}/review", headers=auth(COMPLIANCE), json={"decision": "approved"}).status_code == 200
    entries = client.get("/api/audit-log", headers=auth(ADMIN)).json()["entries"]
    assert next(e for e in entries if e["action"] == "review_decision")["detail"] == "approved (own submission)"

    monkeypatch.setattr(compliance_api, "get_settings", lambda: SimpleNamespace(second_person_review=True))
    again = submit(email=COMPLIANCE, title="My second offer")
    refused = client.post(f"/api/submissions/{again}/review", headers=auth(COMPLIANCE), json={"decision": "approved"})
    assert refused.status_code == 403 and "someone else has to decide" in refused.json()["detail"]
    assert client.post(f"/api/submissions/{again}/review", headers=auth(LEGAL), json={"decision": "approved"}).status_code == 200


# ── Sessions and addresses ──────────────────────────────────────────────────

def test_signing_out_ends_the_session_itself(client, auth):
    headers = auth(COMPLIANCE)
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401      # the same token, kept by someone, is dead


def test_the_callers_address_is_always_a_real_address(monkeypatch):
    from backend.app.platform import limits

    def request(host, **headers):
        return SimpleNamespace(client=SimpleNamespace(host=host), headers=headers)

    monkeypatch.setattr("backend.app.platform.config.get_settings", lambda: SimpleNamespace(client_ip_header=""))
    assert limits.client_ip(request("203.0.113.9")) == "203.0.113.9"
    assert limits.client_ip(request("=cmd|x")) == ""                              # what a forged header can contain
    assert limits.client_ip(request("203.0.113.9", **{"cf-connecting-ip": "198.51.100.7"})) == "203.0.113.9"

    monkeypatch.setattr("backend.app.platform.config.get_settings", lambda: SimpleNamespace(client_ip_header="cf-connecting-ip"))
    assert limits.client_ip(request("203.0.113.9", **{"cf-connecting-ip": "198.51.100.7"})) == "198.51.100.7"
    assert limits.client_ip(request("203.0.113.9", **{"cf-connecting-ip": "not an address"})) == "203.0.113.9"


def test_adding_a_person_records_the_role_they_were_given(client, auth):
    made = client.post("/api/auth/users", headers=auth(ADMIN), json={
        "email": "new.reviewer@company.com", "name": "New Reviewer", "role": "legal", "department": "", "password": GOOD_PASSWORD})
    assert made.status_code == 200, made.text
    entries = client.get("/api/audit-log", headers=auth(ADMIN)).json()["entries"]
    assert next(e for e in entries if e["action"] == "create_user")["detail"] == "new.reviewer@company.com as legal"
