"""Behaviour of the document workflow as the frontend sees it:
sign-in, submit, analysis, review, notifications, audit and analytics."""
from backend.tests.support import ADMIN, COMPLIANCE, GOOD_PASSWORD, LEGAL, SUBMITTER, add_user, drain_jobs

# ── Sign-in and users ───────────────────────────────────────────────────────

def test_login_returns_token_and_a_user_without_secrets(client):
    resp = client.post("/api/auth/login", json={"email": COMPLIANCE, "password": "password123"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token"]
    user = body["user"]
    assert user["email"] == COMPLIANCE and user["role"] == "compliance"
    assert user["company"] == "Acme Financial" and user["name"]
    assert "password_hash" not in user and "salt" not in user


def test_wrong_password_and_unknown_user_are_rejected_the_same_way(client):
    wrong = client.post("/api/auth/login", json={"email": COMPLIANCE, "password": "nope"})
    unknown = client.post("/api/auth/login", json={"email": "ghost@company.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"]


def test_requests_without_a_valid_session_get_401(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/submissions", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_me_returns_the_signed_in_user(client, auth):
    me = client.get("/api/auth/me", headers=auth(LEGAL)).json()
    assert me["email"] == LEGAL and me["role"] == "legal" and "password_hash" not in me


def test_only_admin_can_add_users_and_the_new_user_can_sign_in(client, auth):
    new = {"email": "new.reviewer@company.com", "name": "New Reviewer", "role": "compliance",
           "department": "Risk", "password": "a-long-enough-passphrase"}
    assert client.post("/api/auth/users", json=new, headers=auth(COMPLIANCE)).status_code == 403
    created = client.post("/api/auth/users", json=new, headers=auth(ADMIN))
    assert created.status_code == 200 and created.json()["id"]

    users = client.get("/api/auth/users", headers=auth(ADMIN)).json()["users"]
    assert len(users) == 5
    assert all("password_hash" not in u and "salt" not in u for u in users)
    listed = next(u for u in users if u["email"] == new["email"])
    assert listed["role"] == "compliance" and listed["is_active"]

    login = client.post("/api/auth/login", json={"email": new["email"], "password": new["password"]})
    assert login.status_code == 200
    assert login.json()["user"]["must_change_password"] is True      # the admin chose it, so it must be replaced


def test_duplicate_email_is_refused(client, auth):
    dup = {"email": LEGAL, "name": "Dup", "role": "legal", "department": "", "password": "a-long-enough-passphrase"}
    assert client.post("/api/auth/users", json=dup, headers=auth(ADMIN)).status_code == 400


# ── Submitting and analysis ─────────────────────────────────────────────────

def test_submit_returns_at_once_then_analysis_fills_in_findings(client, auth, llm):
    resp = client.post("/api/submissions", headers=auth(SUBMITTER), data={
        "title": "Spring campaign", "text": "Get 0% intro APR. Terms apply.",
        "regulations": "udaap,tila", "run_conflict": "false", "product": "freedom", "priority": "high"})
    assert resp.status_code == 200
    sid = resp.json()["id"]
    assert resp.json()["status"] == "analyzing"
    drain_jobs()

    status = client.get(f"/api/submissions/{sid}/status", headers=auth(SUBMITTER)).json()
    assert status == {"id": sid, "status": "pending", "done": True,
                      "finding_count": 3, "conflict_count": 0, "overall_risk": "high"}

    detail = client.get(f"/api/submissions/{sid}", headers=auth(SUBMITTER)).json()
    assert set(detail) == {"submission", "findings", "conflicts", "reviews"}
    sub = detail["submission"]
    assert sub["title"] == "Spring campaign" and sub["status"] == "pending"
    assert sub["document_name"] == "Pasted Text" and sub["product"] == "freedom" and sub["priority"] == "high"
    assert sub["submitter_name"] == "Marketing Manager" and sub["submitted_at"][:2] == "20"
    assert [f["severity"] for f in detail["findings"]] == ["high", "medium", "low"]
    first = detail["findings"][0]
    assert first["issue"] == "APR missing" and first["regulatory_citation"] == "12 CFR 1026.16(b)"
    assert first["excerpt"] == "0% intro" and first["recommendation"] == "r2" and not first["is_false_positive"]
    # Replacement wording is a draft from the model: kept when given, empty when not.
    assert first["suggested_wording"] == "0% intro APR for 12 months, then [standard purchase APR]"
    assert [f["suggested_wording"] for f in detail["findings"][1:]] == ["", ""]
    assert detail["conflicts"] == [] and detail["reviews"] == []

    assert llm.kinds == ["compliance"]
    prompt = llm.calls[0]["system"] if isinstance(llm.calls[0]["system"], str) else str(llm.calls[0]["system"])
    assert "UDAAP" in prompt and "TILA / Reg Z / CARD Act" in prompt and "ECOA" not in prompt


def test_submit_validates_title_regulations_and_content(client, auth):
    headers = auth(SUBMITTER)
    no_regs = client.post("/api/submissions", headers=headers, data={"title": "T", "text": "x", "regulations": " , "})
    blank_title = client.post("/api/submissions", headers=headers, data={"title": "  ", "text": "x", "regulations": "udaap"})
    empty = client.post("/api/submissions", headers=headers, data={"title": "T", "text": "   ", "regulations": "udaap"})
    assert no_regs.status_code == blank_title.status_code == empty.status_code == 400


def test_uploaded_text_file_is_read(client, auth):
    resp = client.post("/api/submissions", headers=auth(SUBMITTER),
                       data={"title": "Upload", "regulations": "udaap", "run_conflict": "false"},
                       files={"file": ("flyer.txt", b"Earn 5% cash back. No annual fee.", "text/plain")})
    assert resp.status_code == 200
    drain_jobs()
    sub = client.get(f"/api/submissions/{resp.json()['id']}", headers=auth(SUBMITTER)).json()["submission"]
    assert sub["document_name"] == "flyer.txt" and "5% cash back" in sub["document_text"]


def test_unsupported_upload_type_is_refused(client, auth):
    resp = client.post("/api/submissions", headers=auth(SUBMITTER),
                       data={"title": "Upload", "regulations": "udaap"},
                       files={"file": ("tool.exe", b"MZ\x00\x00", "application/octet-stream")})
    assert resp.status_code == 400


def test_failed_analysis_is_recorded_on_the_submission(client, auth, llm, submit):
    llm.error = RuntimeError("model overloaded")
    sid = submit()
    status = client.get(f"/api/submissions/{sid}/status", headers=auth(SUBMITTER)).json()
    assert status["status"] == "failed" and status["done"] is True and status["error"]
    assert "finding_count" not in status


def test_cut_off_ai_reply_fails_the_analysis_instead_of_saving_half_of_it(client, auth, llm, submit):
    llm.raw = '{"overall_risk": "high", "summary": "cut", "findings": [{"regulation": "UDAAP", "severity": "hi'
    llm.stop_reason = "max_tokens"
    sid = submit()
    status = client.get(f"/api/submissions/{sid}/status", headers=auth(SUBMITTER)).json()
    assert status["status"] == "failed" and status["error"]
    assert client.get(f"/api/submissions/{sid}", headers=auth(SUBMITTER)).json()["findings"] == []


def test_conflict_check_is_skipped_when_memory_is_empty_and_runs_when_it_is_not(client, auth, llm, submit):
    sid = submit(run_conflict="true")
    assert llm.kinds == ["compliance"]          # nothing to compare against: no second AI call
    assert client.get(f"/api/submissions/{sid}", headers=auth(SUBMITTER)).json()["conflicts"] == []

    added = client.post("/api/memory/documents", headers=auth(COMPLIANCE), data={
        "source": "agreement-2025", "doc_type": "agreement",
        "text": "The annual fee for this card is $95. The intro APR is 0% for 12 months on purchases. " * 4})
    assert added.status_code == 200 and added.json()["chunks_added"] >= 1

    llm.calls.clear()
    sid2 = submit(run_conflict="true", title="Second")
    assert llm.kinds == ["compliance", "conflict"]
    conflict_prompt = llm.calls[1]["messages"][0]["content"]
    assert "annual fee for this card is $95" in conflict_prompt and "Acme Financial" in conflict_prompt

    detail = client.get(f"/api/submissions/{sid2}", headers=auth(SUBMITTER)).json()
    conflict = detail["conflicts"][0]
    assert conflict["title"] == "Annual fee differs" and conflict["severity"] == "medium"
    assert conflict["new_doc_says"] == "$0 annual fee" and conflict["prior_says"] == "$95 annual fee"
    assert conflict["prior_source"] == "agreement-2025" and conflict["category"] == "rate_fee"
    status = client.get(f"/api/submissions/{sid2}/status", headers=auth(SUBMITTER)).json()
    assert status["conflict_count"] == 1


# ── Who can see what ────────────────────────────────────────────────────────

def test_submitters_see_only_their_own_work_and_reviewers_see_everything(client, auth, submit):
    add_user("second.marketer@company.com", role="submitter")
    other = client.post("/api/auth/login", json={"email": "second.marketer@company.com",
                                                 "password": GOOD_PASSWORD}).json()
    other_headers = {"Authorization": f"Bearer {other['token']}"}

    mine = submit(SUBMITTER, title="Mine")
    reviewers = submit(COMPLIANCE, title="From compliance")

    listed = client.get("/api/submissions", headers=auth(SUBMITTER)).json()["submissions"]
    assert [s["id"] for s in listed] == [mine]
    assert client.get("/api/submissions", headers=other_headers).json()["submissions"] == []
    assert client.get(f"/api/submissions/{mine}", headers=other_headers).status_code == 403
    assert client.get(f"/api/submissions/{mine}/status", headers=other_headers).status_code == 403
    assert client.get(f"/api/submissions/{mine}/docx", headers=other_headers).status_code == 403

    everything = client.get("/api/submissions", headers=auth(LEGAL)).json()["submissions"]
    assert {s["id"] for s in everything} == {mine, reviewers}
    assert everything[0]["id"] == reviewers                      # newest first
    assert everything[0]["submitter_name"] == "Compliance Officer"
    only_mine = client.get("/api/submissions?mine=true", headers=auth(COMPLIANCE)).json()["submissions"]
    assert [s["id"] for s in only_mine] == [reviewers]
    pending = client.get("/api/submissions?status=pending", headers=auth(LEGAL)).json()["submissions"]
    assert len(pending) == 2
    assert client.get("/api/submissions?status=approved", headers=auth(LEGAL)).json()["submissions"] == []
    assert client.get("/api/submissions/does-not-exist", headers=auth(LEGAL)).status_code == 404


# ── Review ──────────────────────────────────────────────────────────────────

def test_review_decision_updates_status_and_tells_the_submitter(client, auth, submit):
    sid = submit()
    url = f"/api/submissions/{sid}/review"
    assert client.post(url, json={"decision": "approved"}, headers=auth(SUBMITTER)).status_code == 403
    assert client.post(url, json={"decision": "rejected", "notes": " "}, headers=auth(COMPLIANCE)).status_code == 400
    assert client.post(url, json={"decision": "escalated"}, headers=auth(COMPLIANCE)).status_code == 400
    assert client.post("/api/submissions/nope/review", json={"decision": "approved"},
                       headers=auth(COMPLIANCE)).status_code == 404

    ok = client.post(url, json={"decision": "rejected", "notes": "APR must be in the headline."},
                     headers=auth(COMPLIANCE))
    assert ok.status_code == 200 and ok.json() == {"ok": True}

    detail = client.get(f"/api/submissions/{sid}", headers=auth(SUBMITTER)).json()
    assert detail["submission"]["status"] == "rejected" and detail["submission"]["reviewed_at"]
    review = detail["reviews"][0]
    assert review["decision"] == "rejected" and review["notes"] == "APR must be in the headline."
    assert review["reviewer_name"] == "Compliance Officer" and review["reviewed_at"]

    notes = client.get("/api/notifications", headers=auth(SUBMITTER)).json()["notifications"]
    assert notes[0]["type"] == "decision" and "REJECTED" in notes[0]["title"]
    assert "Spring campaign" in notes[0]["message"] and not notes[0]["is_read"]


def test_reviewers_are_notified_of_new_submissions_and_can_mark_them_read(client, auth, submit):
    submit()
    for reviewer in (ADMIN, COMPLIANCE, LEGAL):
        notes = client.get("/api/notifications?unread_only=true", headers=auth(reviewer)).json()["notifications"]
        assert len(notes) == 1 and notes[0]["type"] == "review"
        assert notes[0]["title"] == "New: Spring campaign" and "HIGH" in notes[0]["message"]
        assert notes[0]["created_at"]
    assert client.get("/api/notifications", headers=auth(SUBMITTER)).json()["notifications"] == []

    assert client.post("/api/notifications/mark-read", headers=auth(COMPLIANCE)).json() == {"ok": True}
    assert client.get("/api/notifications?unread_only=true", headers=auth(COMPLIANCE)).json()["notifications"] == []
    assert len(client.get("/api/notifications", headers=auth(COMPLIANCE)).json()["notifications"]) == 1
    assert len(client.get("/api/notifications?unread_only=true", headers=auth(LEGAL)).json()["notifications"]) == 1


def test_false_positives_can_be_flagged_by_reviewers_only(client, auth, submit):
    sid = submit()
    finding = client.get(f"/api/submissions/{sid}", headers=auth(COMPLIANCE)).json()["findings"][0]
    url = f"/api/findings/{finding['id']}/false-positive"
    assert client.post(url, headers=auth(SUBMITTER)).status_code == 403
    assert client.post(url, headers=auth(LEGAL)).json() == {"ok": True}
    after = client.get(f"/api/submissions/{sid}", headers=auth(COMPLIANCE)).json()["findings"]
    flagged = next(f for f in after if f["id"] == finding["id"])
    assert flagged["is_false_positive"] and flagged["reviewed_at"]
    assert sum(1 for f in after if f["is_false_positive"]) == 1


def test_report_downloads_as_a_word_document(client, auth, submit):
    sid = submit()
    resp = client.get(f"/api/submissions/{sid}/docx", headers=auth(SUBMITTER))
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert f"report_{sid[:8]}.docx" in resp.headers["content-disposition"]
    assert resp.content[:2] == b"PK"


# ── Analytics and audit ─────────────────────────────────────────────────────

def test_analytics_summarises_the_organisation(client, auth, submit):
    first = submit(title="One")
    submit(title="Two")
    client.post(f"/api/submissions/{first}/review", json={"decision": "approved"}, headers=auth(COMPLIANCE))

    data = client.get("/api/analytics", headers=auth(COMPLIANCE)).json()
    assert set(data) == {"total_submissions", "by_status", "by_risk", "top_regulations",
                         "total_conflicts", "recent_submissions", "pending"}
    assert data["total_submissions"] == 2
    assert data["by_status"] == {"approved": 1, "pending": 1}
    assert data["by_risk"] == {"high": 2} and data["pending"] == 1 and data["total_conflicts"] == 0
    assert {"regulation": "UDAAP", "severity": "low", "cnt": 2} in data["top_regulations"]
    assert [s["title"] for s in data["recent_submissions"]] == ["Two", "One"]
    assert set(data["recent_submissions"][0]) == {"id", "title", "status", "submitted_at"}

    export = client.get("/api/analytics/export/submissions", headers=auth(COMPLIANCE)).json()["submissions"]
    assert {tuple(sorted(s)) for s in export} == {("id", "status", "title")}
    assert client.get("/api/analytics/export/submissions", headers=auth(SUBMITTER)).status_code == 403
    assert "audit_log" in client.get("/api/analytics/export/audit-log", headers=auth(ADMIN)).json()


def test_actions_are_written_to_the_audit_log(client, auth, submit):
    sid = submit()
    client.post(f"/api/submissions/{sid}/review", json={"decision": "approved"}, headers=auth(COMPLIANCE))
    assert client.get("/api/audit-log", headers=auth(SUBMITTER)).status_code == 403

    entries = client.get("/api/audit-log?limit=50", headers=auth(COMPLIANCE)).json()["entries"]
    actions = [e["action"] for e in entries]
    assert {"login", "submit", "review_decision"} <= set(actions)
    decision = next(e for e in entries if e["action"] == "review_decision")
    assert decision["user_email"] == COMPLIANCE and decision["entity_id"] == sid
    assert decision["entity_type"] == "submission" and decision["detail"] == "approved"
    assert decision["timestamp"][:2] == "20"
    stamps = [e["timestamp"] for e in entries]
    assert stamps == sorted(stamps, reverse=True)


def test_slack_test_is_admin_only_and_reports_when_not_configured(client, auth):
    assert client.post("/api/settings/test-slack", headers=auth(COMPLIANCE)).status_code == 403
    assert client.post("/api/settings/test-slack", headers=auth(ADMIN)).json() == {"ok": False}


def test_root_describes_the_api(client):
    body = client.get("/").json()
    assert body["name"] == "ComplyLine API" and body["docs"] == "/docs"


def test_lists_carry_a_result_summary_and_leave_out_the_document_text(client, auth, submit, llm):
    sid = submit(SUBMITTER, title="Summarised")
    row = client.get("/api/submissions", headers=auth(COMPLIANCE)).json()["submissions"][0]
    assert "document_text" not in row                           # lists stay small; the detail view has the text
    assert row["finding_counts"] == {"high": 1, "medium": 1, "low": 1, "pass": 0}
    assert row["overall_risk"] == "high" and row["conflict_count"] == 0

    # Marking the high finding as a false positive lowers the risk shown in the list.
    detail = client.get(f"/api/submissions/{sid}", headers=auth(COMPLIANCE)).json()
    assert detail["submission"]["document_text"]
    high = next(f for f in detail["findings"] if f["severity"] == "high")
    client.post(f"/api/findings/{high['id']}/false-positive", headers=auth(COMPLIANCE))
    row = client.get("/api/submissions", headers=auth(COMPLIANCE)).json()["submissions"][0]
    assert row["finding_counts"]["high"] == 0 and row["overall_risk"] == "medium"

    # A submission whose analysis failed has no risk level: it was never assessed.
    llm.error = RuntimeError("model overloaded")
    failed = client.post("/api/submissions", headers=auth(SUBMITTER),
                         data={"title": "Failed", "text": "x", "regulations": "udaap", "run_conflict": "false"}).json()["id"]
    from backend.tests.support import drain_jobs
    drain_jobs()
    rows = {s["id"]: s for s in client.get("/api/submissions", headers=auth(COMPLIANCE)).json()["submissions"]}
    assert rows[failed]["status"] == "failed" and rows[failed]["overall_risk"] is None
