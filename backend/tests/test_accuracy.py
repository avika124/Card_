"""The accuracy check: labelled documents, fixed scoring rules, and the run through the API."""
import pytest

from backend.app.accuracy import scoring
from backend.app.accuracy.cases import ALL_REGULATIONS, CASES, SET_VERSION, control_total, planted_total
from backend.app.regulations.catalog import REGULATIONS
from backend.tests.support import ADMIN, COMPLIANCE, SUBMITTER, add_user, drain_jobs

BY_KEY = {case["key"]: case for case in CASES}


def _finding(problem, severity="high", **changes):
    """What a correct analysis would say about a planted problem."""
    words = " ".join(problem.get("terms", [[""]])[0])
    return {"regulation": REGULATIONS[problem["regulation"]]["label"], "severity": severity,
            "issue": problem["what"][:60], "detail": f"{problem['what']} {words}",
            "regulatory_citation": problem["citation"], "excerpt": (problem.get("phrases") or [""])[0],
            "recommendation": "Fix it.", "suggested_wording": "", **changes}


def _case_of(request) -> dict:
    """Which labelled document a request to the model is about."""
    sent = request["messages"][0]["content"]
    return next(case for case in CASES if case["text"] in sent)


# ── The set itself ──────────────────────────────────────────────────────────

def test_every_label_points_at_wording_that_is_in_its_document():
    assert len(CASES) == 17 and planted_total() == 22 and control_total() == 4
    assert len({case["key"] for case in CASES}) == len(CASES)
    assert set(ALL_REGULATIONS) == set(REGULATIONS)
    for case in CASES:
        for problem in case["planted"]:
            assert problem["regulation"] in REGULATIONS and problem["citation"] and problem["what"]
            assert problem.get("phrases") or problem.get("terms"), problem["key"]
            for phrase in problem.get("phrases", []):
                assert phrase in case["text"], f"{case['key']}: {phrase!r} is not in the document"
    keys = [problem["key"] for case in CASES for problem in case["planted"]]
    assert len(set(keys)) == len(keys)


# ── Scoring ─────────────────────────────────────────────────────────────────

def test_a_finding_that_quotes_the_passage_counts_whatever_it_is_filed_under():
    case = BY_KEY["promo-email"]
    quoted = {"regulation": "UDAAP", "severity": "medium", "issue": "Teaser rate", "detail": "",
              "regulatory_citation": "", "excerpt": "Enjoy a 0% intro APR on purchases when you open", "recommendation": ""}
    result = scoring.score_case(case, [quoted])
    promo, fees = result["problems"]
    assert promo["caught"] and promo["how"] == "quoted" and promo["severity"] == "medium"
    assert promo["filed_as_expected"] is False             # expected under TILA, filed under UDAAP: shown, still a catch
    assert not fees["caught"] and "how" not in fees
    assert result["not_judged"] == [] and result["false_alarms"] == []


def test_a_pass_or_an_unrelated_quote_is_not_a_catch():
    case = BY_KEY["points-never-expire"]
    passed = {"regulation": "UDAAP", "severity": "pass", "issue": "Fine", "excerpt": "Points never expire"}
    elsewhere = {"regulation": "UDAAP", "severity": "high", "issue": "Forfeiture", "detail": "",
                 "excerpt": "Points are forfeited if your account is closed for any reason"}
    result = scoring.score_case(case, [passed, elsewhere])
    assert not result["problems"][0]["caught"]
    assert [f["issue"] for f in result["not_judged"]] == ["Forfeiture"]     # raised, not labelled: for a person to read


def test_a_missing_notice_is_caught_by_description_only_under_the_right_regulation():
    case = BY_KEY["adverse-action-thin"]
    missing = next(problem for problem in case["planted"] if problem["key"] == "ecoa-notice-missing")
    right = {"regulation": "ECOA / Reg B", "severity": "high", "issue": "ECOA notice missing",
             "detail": "The notice required by the Equal Credit Opportunity Act is absent.", "excerpt": ""}
    wrong_place = {**right, "regulation": "UDAAP", "regulatory_citation": "12 U.S.C. 5531"}
    caught = {p["key"]: p for p in scoring.score_case(case, [right])["problems"]}
    assert caught[missing["key"]]["caught"] and caught[missing["key"]]["how"] == "described"
    assert not {p["key"]: p for p in scoring.score_case(case, [wrong_place])["problems"]}[missing["key"]]["caught"]


def test_on_a_control_serious_findings_are_false_alarms_and_low_ones_are_notes():
    case = BY_KEY["control-rewards"]
    findings = [{"regulation": "UDAAP", "severity": "high", "issue": "Invented problem", "excerpt": "x"},
                {"regulation": "UDAAP", "severity": "low", "issue": "Could be clearer", "excerpt": "y"},
                {"regulation": "TILA", "severity": "pass", "issue": "Fine", "excerpt": ""}]
    result = scoring.score_case(case, findings)
    assert result["control"] and [f["issue"] for f in result["false_alarms"]] == ["Invented problem"]
    assert [f["issue"] for f in result["minor_notes"]] == ["Could be clearer"] and result["not_judged"] == []
    summary = scoring.summarise([result, scoring.score_case(BY_KEY["control-promo"], [])])
    assert (summary["controls"], summary["controls_clean"], summary["false_alarms"]) == (2, 1, 1)


def test_each_problem_takes_the_finding_that_quotes_it_best():
    # Both labelled phrases contain "the full card number": each must still get its own finding.
    case = BY_KEY["card-data-handling"]
    result = scoring.score_case(case, [_finding(problem) for problem in reversed(case["planted"])])
    assert [problem["finding"]["excerpt"] for problem in result["problems"]] == \
        [problem["phrases"][0] for problem in case["planted"]]
    assert result["not_judged"] == []


def test_one_finding_that_quotes_two_problems_catches_both():
    case = BY_KEY["discouraging-flyer"]
    both = {"regulation": "ECOA / Reg B", "severity": "high", "issue": "Discourages applicants", "detail": "",
            "excerpt": "Designed for married homeowners who want more from their everyday spending. Applicants over 65 "
                       "should ask about our secured card instead."}
    result = scoring.score_case(case, [both])
    assert all(problem["caught"] for problem in result["problems"]) and result["not_judged"] == []


def test_one_finding_is_not_counted_for_two_problems_when_each_has_its_own():
    case = BY_KEY["collection-script"]
    findings = [_finding(problem) for problem in case["planted"]]
    result = scoring.score_case(case, findings)
    assert all(problem["caught"] and problem["filed_as_expected"] for problem in result["problems"])
    assert result["not_judged"] == []


# ── The run ─────────────────────────────────────────────────────────────────

MISSED = "cutoff-before-5pm"


def _mostly_right(request):
    """Finds every planted problem but one, rates one as low, and raises a false alarm on one control."""
    case = _case_of(request)
    findings = [_finding(problem, severity="low" if problem["key"] == "campus-inducement" else "high")
                for problem in case["planted"] if problem["key"] != MISSED]
    if case["key"] == "control-promo":
        findings.append({"regulation": "TILA / Reg Z / CARD Act", "severity": "medium", "issue": "Rate range too wide",
                         "detail": "", "regulatory_citation": "", "excerpt": "19.24% to 27.24%", "recommendation": ""})
    if case["key"] == "promo-email":
        findings.append({"regulation": "UDAAP", "severity": "low", "issue": "Two minutes claim", "detail": "",
                         "regulatory_citation": "", "excerpt": "Apply in two minutes", "recommendation": ""})
    return {"overall_risk": "high" if findings else "pass", "summary": "s", "findings": findings}


def test_a_run_scores_every_document_and_is_recorded(client, auth, llm):
    llm.compliance = _mostly_right
    compliance = auth(COMPLIANCE)
    before = client.get("/api/accuracy", headers=compliance).json()
    assert before["latest"] is None and before["running"] is None and before["history"] == []
    assert before["set"]["version"] == SET_VERSION and before["set"]["documents"] == 17
    assert before["set"]["planted"] == 22 and before["set"]["controls"] == 4 and "not by your counsel" in before["limits"]
    assert "phrases" not in str(before["set"]) and "terms" not in before["set"]["cases"][0]["planted"][0]

    started = client.post("/api/accuracy/runs", headers=compliance)
    assert started.status_code == 202
    run_id = started.json()["id"]
    assert client.get("/api/accuracy", headers=compliance).json()["running"]["id"] == run_id
    assert client.post("/api/accuracy/runs", headers=compliance).status_code == 409      # one at a time
    assert len(llm.calls) == 0                                                           # nothing runs in the request

    drain_jobs()
    assert len(llm.calls) == 17
    assert all("Analyze:" in call["messages"][0]["content"] for call in llm.calls)       # the production prompt

    after = client.get("/api/accuracy", headers=compliance).json()
    assert after["running"] is None and after["latest"]["id"] == run_id and len(after["history"]) == 1
    summary = after["latest"]["summary"]
    assert summary == {"documents": 17, "documents_done": 17, "documents_failed": 0, "planted": 22, "caught": 21,
                       "caught_as_serious": 20, "caught_under_expected_regulation": 21, "missed": 1, "controls": 4,
                       "controls_clean": 3, "false_alarms": 1, "not_judged": 1}
    results = {result["key"]: result for result in after["latest"]["results"]}
    timing = {problem["key"]: problem for problem in results["payment-timing"]["problems"]}
    assert timing[MISSED]["caught"] is False and timing["statement-21-days"]["caught"] is True
    assert results["control-promo"]["false_alarms"][0]["issue"] == "Rate range too wide"
    assert results["promo-email"]["not_judged"][0]["issue"] == "Two minutes claim"
    assert after["latest"]["started_by_name"] == "Compliance Officer" and after["latest"]["finished_at"]
    assert client.get(f"/api/accuracy/runs/{run_id}", headers=auth(ADMIN)).json()["summary"] == summary

    actions = [(entry["action"], entry["detail"]) for entry in client.get("/api/audit-log", headers=compliance).json()["entries"]]
    assert ("accuracy_check", "21 of 22 planted problems caught; 1 false alarms on 4 clean documents") in actions
    assert any(action == "accuracy_check_started" for action, _ in actions)

    # The result goes into the evidence pack an administrator can hand to an examiner.
    import io
    import json
    import zipfile
    pack = zipfile.ZipFile(io.BytesIO(client.get("/api/admin/evidence-pack", headers=auth(ADMIN)).content))
    recorded = json.loads(pack.read("accuracy-check.json"))
    assert recorded["summary"]["caught"] == 21 and recorded["set_version"] == SET_VERSION and len(recorded["documents"]) == 17
    assert "accuracy-check.json" in pack.read("README.txt").decode()

    # A second run is kept beside the first, so results can be compared over time.
    client.post("/api/accuracy/runs", headers=compliance)
    drain_jobs()
    assert len(client.get("/api/accuracy", headers=compliance).json()["history"]) == 2


def test_only_reviewers_and_administrators_of_the_same_organisation_can_run_or_read_it(client, auth, llm):
    llm.compliance = _mostly_right
    assert client.get("/api/accuracy", headers=auth(SUBMITTER)).status_code == 403
    assert client.post("/api/accuracy/runs", headers=auth(SUBMITTER)).status_code == 403
    run_id = client.post("/api/accuracy/runs", headers=auth(ADMIN)).json()["id"]
    drain_jobs()

    add_user("admin@other-bank.example", role="admin", company="Other Bank")
    from backend.tests.support import GOOD_PASSWORD
    token = client.post("/api/auth/login", json={"email": "admin@other-bank.example", "password": GOOD_PASSWORD}).json()["token"]
    other = {"Authorization": f"Bearer {token}"}
    assert client.get(f"/api/accuracy/runs/{run_id}", headers=other).status_code == 404
    theirs = client.get("/api/accuracy", headers=other).json()
    assert theirs["latest"] is None and theirs["history"] == []


def test_a_document_that_cannot_be_analysed_is_reported_as_failed_not_as_clean(client, auth, llm):
    def flaky(request):
        if _case_of(request)["key"] in ("control-rewards", "scra-rate-refusal"):
            raise RuntimeError("model overloaded")
        return _mostly_right(request)
    llm.compliance = flaky
    client.post("/api/accuracy/runs", headers=auth(COMPLIANCE))
    drain_jobs()
    latest = client.get("/api/accuracy", headers=auth(COMPLIANCE)).json()["latest"]
    summary = latest["summary"]
    assert (summary["documents_done"], summary["documents_failed"]) == (15, 2)
    assert (summary["planted"], summary["controls"]) == (21, 3)          # the failed documents are left out of both
    failed = [result for result in latest["results"] if result["status"] == "error"]
    assert {result["key"] for result in failed} == {"control-rewards", "scra-rate-refusal"}
    assert all(result["error"] and "overloaded" not in result["error"] for result in failed)   # no internals shown


def test_when_nothing_can_be_analysed_the_run_fails_and_says_why(client, auth, llm):
    llm.error = RuntimeError("model overloaded")
    compliance = auth(COMPLIANCE)
    run_id = client.post("/api/accuracy/runs", headers=compliance).json()["id"]
    drain_jobs()
    overview = client.get("/api/accuracy", headers=compliance).json()
    assert overview["latest"] is None and overview["running"] is None
    run = client.get(f"/api/accuracy/runs/{run_id}", headers=compliance).json()
    assert run["status"] == "failed" and run["error"] and run["summary"] is None
    llm.error = None
    assert client.post("/api/accuracy/runs", headers=compliance).status_code == 202     # and it can be tried again


def test_a_restart_continues_with_the_documents_that_were_not_scored_yet(client, auth, llm):
    from backend.app.accuracy import repo
    from backend.app.identity.repo import get_user_by_email
    llm.compliance = _mostly_right
    compliance = auth(COMPLIANCE)
    run_id = client.post("/api/accuracy/runs", headers=compliance).json()["id"]
    org_id = get_user_by_email(COMPLIANCE)["org_id"]
    done = [scoring.score_case(case, _mostly_right({"messages": [{"content": case["text"]}]})["findings"])
            for case in CASES[:10]]
    repo.save(run_id, org_id, results=done)
    drain_jobs()
    assert len(llm.calls) == 7
    assert client.get("/api/accuracy", headers=compliance).json()["latest"]["summary"]["documents_done"] == 17


@pytest.mark.parametrize("key", [case["key"] for case in CASES if case["planted"]])
def test_a_correct_analysis_of_each_document_scores_full_marks(key):
    case = BY_KEY[key]
    result = scoring.score_case(case, [_finding(problem) for problem in case["planted"]])
    assert all(problem["caught"] for problem in result["problems"]), [p["key"] for p in result["problems"] if not p["caught"]]
