"""Behaviour of the knowledge screens: regulation library, company memory,
regulator monitor and the pricing analysis."""
from backend.tests.support import ADMIN, COMPLIANCE, SUBMITTER, page

REG_Z = ("Regulation Z requires that advertisements stating a periodic rate disclose the annual percentage "
         "rate. A trigger term such as the amount of any finance charge requires additional disclosures. ") * 6
UDAAP = ("An act or practice is deceptive when it misleads or is likely to mislead the consumer and the "
         "representation is material. Unfair acts cause substantial injury that consumers cannot avoid. ") * 6


# ── Regulation library ──────────────────────────────────────────────────────

def test_regulation_list_and_presets_are_public_reference_data(client):
    regs = client.get("/api/regulations").json()["regulations"]
    assert list(regs) == ["udaap", "tila", "ecoa", "fcra", "bsa", "pci", "scra", "collections", "sr117"]
    assert regs["tila"] == {"label": "TILA / Reg Z / CARD Act", "description": "Truth in Lending Act"}

    presets = client.get("/api/kb/presets").json()["presets"]
    assert len(presets) == 7
    assert presets[1] == {"name": "Reg Z (TILA)", "regulation": "tila",
                          "url": "https://www.consumerfinance.gov/rules-policy/regulations/1026/"}


def test_text_can_be_added_searched_listed_and_removed(client, auth):
    headers = auth(COMPLIANCE)
    assert client.post("/api/kb/ingest", data={"source": "Reg Z notes", "regulation": "tila", "text": REG_Z},
                       headers=auth(SUBMITTER)).status_code == 403
    assert client.post("/api/kb/ingest", data={"source": "Empty"}, headers=headers).status_code == 400

    added = client.post("/api/kb/ingest", data={"source": "Reg Z notes", "regulation": "tila", "text": REG_Z},
                        headers=headers).json()
    assert added["status"] == "ok" and added["chunks_added"] >= 1
    client.post("/api/kb/ingest", headers=headers,
                data={"source": "UDAAP manual", "regulation": "udaap", "text": UDAAP, "doc_type": "policy"})

    stats = client.get("/api/kb/stats", headers=headers).json()
    assert stats["regulations"] == added["chunks_added"] and stats["policies"] >= 1 and stats["agreements"] == 0
    assert stats["total_chunks"] == stats["regulations"] + stats["policies"]
    assert client.get("/api/kb/sources", headers=headers).json()["sources"] == ["Reg Z notes", "UDAAP manual"]

    found = client.get("/api/kb/retrieve?q=annual percentage rate advertisement&top_k=3", headers=headers).json()
    assert found["query"] == "annual percentage rate advertisement"
    top = found["results"][0]
    assert top["source"] == "Reg Z notes" and top["regulation"] == "tila" and top["score"] > 0
    assert set(top) == {"text", "source", "regulation", "section", "url", "score"}
    scores = [r["score"] for r in found["results"]]
    assert scores == sorted(scores, reverse=True)

    removed = client.delete("/api/kb/sources/Reg Z notes", headers=headers).json()
    assert removed == {"status": "deleted", "chunks_removed": added["chunks_added"]}
    assert client.get("/api/kb/sources", headers=headers).json()["sources"] == ["UDAAP manual"]


def test_uploaded_file_is_added_to_the_library(client, auth):
    resp = client.post("/api/kb/ingest", headers=auth(COMPLIANCE),
                       data={"source": "Uploaded rule", "regulation": "tila"},
                       files={"file": ("rule.txt", REG_Z.encode(), "text/plain")})
    assert resp.status_code == 200 and resp.json()["chunks_added"] >= 1


def test_retrieved_regulation_text_is_given_to_the_ai(client, auth, llm, submit):
    client.post("/api/kb/ingest", data={"source": "Reg Z notes", "regulation": "tila", "text": REG_Z},
                headers=auth(COMPLIANCE))
    submit(text="Our advertisement states a periodic rate and an annual percentage rate.")
    system = llm.calls[0]["system"]
    system = system if isinstance(system, str) else " ".join(b.get("text", "") for b in system)
    assert "RETRIEVED REGULATORY CONTEXT" in system and "[TILA | Reg Z notes]" in system


def test_preset_and_url_loading_read_the_page_text(client, auth, web):
    headers = auth(COMPLIANCE)
    web.set("https://www.consumerfinance.gov/rules-policy/regulations/1026/", page(REG_Z))
    web.set("https://www.federalreserve.gov/supervisionreg/srletters/sr1107.htm", page("too short"))
    web.set("https://www.occ.gov/news-issuances/bulletins/", page(UDAAP))

    loaded = client.post("/api/kb/load-preset", json={"name": "Reg Z (TILA)"}, headers=headers)
    assert loaded.status_code == 200 and loaded.json()["chunks_added"] >= 1
    assert client.post("/api/kb/load-preset", json={"name": "No such preset"}, headers=headers).status_code == 404
    assert client.post("/api/kb/load-preset", json={"name": "Fed SR 11-7"}, headers=headers).status_code == 422
    assert client.post("/api/kb/load-preset", json={"name": "Reg Z (TILA)"}, headers=auth(SUBMITTER)).status_code == 403

    from_url = client.post("/api/kb/ingest-url", headers=headers, json={
        "url": "https://www.occ.gov/news-issuances/bulletins/", "source": "OCC bulletins", "regulation": "udaap"})
    assert from_url.status_code == 200
    body = from_url.json()
    assert body["status"] == "ok" and body["chunks_added"] >= 1 and body["chars_fetched"] > 500

    found = client.get("/api/kb/retrieve?q=deceptive practice misleads consumer", headers=headers).json()["results"]
    assert found[0]["source"] == "OCC bulletins" and "menu" not in found[0]["text"] and "footer" not in found[0]["text"]
    assert client.get("/api/kb/sources", headers=headers).json()["sources"] == ["OCC bulletins", "Reg Z (TILA)"]


# ── Company memory ──────────────────────────────────────────────────────────

def test_company_memory_documents_can_be_added_listed_filtered_and_removed(client, auth):
    headers = auth(COMPLIANCE)
    types = client.get("/api/memory/doc-types").json()["doc_types"]
    assert list(types) == ["marketing", "policy", "disclosure", "script", "settlement", "agreement", "other"]
    assert types["script"] == "Call / Collections Scripts"

    empty = client.get("/api/memory/stats", headers=headers).json()
    assert empty["total"] == 0 and empty["company"] == "Acme Financial"

    doc = {"source": "Spring flyer", "doc_type": "marketing", "product": "freedom", "date": "2026-03-01",
           "version": "v2", "text": "Earn unlimited 1.5% cash back on every purchase with no annual fee. " * 5}
    assert client.post("/api/memory/documents", data=doc, headers=auth(SUBMITTER)).status_code == 403
    assert client.post("/api/memory/documents", data={"source": "Nothing"}, headers=headers).status_code == 400
    added = client.post("/api/memory/documents", data=doc, headers=headers).json()
    assert added["status"] == "ok" and added["source"] == "Spring flyer" and added["chunks_added"] >= 1
    client.post("/api/memory/documents", headers=headers, data={
        "source": "Fee policy", "doc_type": "policy", "date": "2026-05-01",
        "text": "Late fees are waived for the first missed payment in any twelve month period. " * 5})

    stats = client.get("/api/memory/stats", headers=headers).json()
    assert stats["marketing"] == added["chunks_added"] and stats["policy"] >= 1 and stats["agreement"] == 0
    assert stats["total"] == stats["marketing"] + stats["policy"]

    docs = client.get("/api/memory/documents", headers=headers).json()["documents"]
    assert [d["source"] for d in docs] == ["Fee policy", "Spring flyer"]          # newest date first
    assert docs[1] == {"source": "Spring flyer", "doc_type": "marketing", "product": "freedom",
                       "date": "2026-03-01", "version": "v2"}
    only_policy = client.get("/api/memory/documents?doc_type=policy", headers=headers).json()["documents"]
    assert [d["source"] for d in only_policy] == ["Fee policy"]

    removed = client.delete("/api/memory/documents/Spring flyer", headers=headers).json()
    assert removed == {"status": "deleted", "chunks_removed": added["chunks_added"]}
    assert client.get("/api/memory/stats", headers=headers).json()["marketing"] == 0


def test_sample_documents_can_be_bulk_loaded(client, auth):
    loaded = client.post("/api/memory/bulk-load-samples", headers=auth(COMPLIANCE)).json()
    assert loaded["status"] == "ok"
    assert "chase_sapphire_preferred_marketing" in loaded["loaded"] and len(loaded["loaded"]) >= 6
    docs = client.get("/api/memory/documents", headers=auth(COMPLIANCE)).json()["documents"]
    by_source = {d["source"]: d["doc_type"] for d in docs}
    assert by_source["chase_sapphire_preferred_marketing"] == "marketing"
    assert by_source["chase_freedom_unlimited_agreement"] == "disclosure"
    assert by_source["chase_ink_collections_script"] == "script"
    assert by_source["chase_adverse_action_notice_template"] == "policy"


# ── Regulator monitor ───────────────────────────────────────────────────────

def _register_all(web, client, headers, body):
    watches = client.get("/api/reg-monitor/watches", headers=headers).json()["watches"]
    for watch in watches:
        web.set(watch["source_url"], page(body))
    return watches


def test_default_sources_can_be_seeded_and_custom_ones_added(client, auth):
    headers = auth(COMPLIANCE)
    assert client.get("/api/reg-monitor/watches", headers=headers).json()["watches"] == []
    assert client.post("/api/reg-monitor/seed-defaults", headers=auth(SUBMITTER)).status_code == 403

    seeded = client.post("/api/reg-monitor/seed-defaults", headers=headers).json()["watches"]
    assert len(seeded) == 12
    again = client.post("/api/reg-monitor/seed-defaults", headers=headers).json()["watches"]
    assert len(again) == 12                                             # seeding twice adds nothing
    reg_z = next(w for w in seeded if w["source_name"] == "CFPB Regulation Z")
    assert reg_z["regulation"] == "tila" and reg_z["is_active"] and not reg_z["last_checked"]
    assert reg_z["source_url"] == "https://www.consumerfinance.gov/rules-policy/regulations/1026/"

    added = client.post("/api/reg-monitor/watches", headers=headers, json={
        "url": "https://www.consumerfinance.gov/rules-policy/", "name": "CFPB rules", "regulation": "udaap"})
    assert added.status_code == 200 and added.json()["id"]
    assert len(client.get("/api/reg-monitor/watches", headers=headers).json()["watches"]) == 13


def test_first_check_sets_a_baseline_then_only_real_changes_alert(client, auth, web):
    headers = auth(COMPLIANCE)
    client.post("/api/reg-monitor/seed-defaults", headers=headers)
    rule = "A card issuer must not impose a penalty fee greater than the safe harbor amount. " * 8
    watches = _register_all(web, client, headers, rule + "Last updated January 5, 2026")

    first = client.post("/api/reg-monitor/run-check", headers=headers).json()
    assert first == {"checked": 12, "changed": 0, "errors": 0}
    checked = client.get("/api/reg-monitor/watches", headers=headers).json()["watches"]
    assert all(w["last_checked"] for w in checked)

    _register_all(web, client, headers, rule + "Last updated March 9, 2026")       # cosmetic only
    assert client.post("/api/reg-monitor/run-check", headers=headers).json() == {
        "checked": 12, "changed": 0, "errors": 0}

    changed_url = watches[0]["source_url"]
    web.set(changed_url, page(rule.replace("safe harbor amount", "new lower limit")))
    web.set(watches[1]["source_url"], error=__import__("requests").exceptions.ConnectionError("down"))
    web.set(watches[2]["source_url"], page("blocked"))
    result = client.post("/api/reg-monitor/run-check", headers=headers).json()
    assert result == {"checked": 10, "changed": 1, "errors": 2}

    notes = client.get("/api/notifications", headers=headers).json()["notifications"]
    change = [n for n in notes if n["type"] == "reg_change"]
    gaps = [n for n in notes if n["type"] == "reg_monitor_error"]
    assert len(change) == 1 and change[0]["link"] == changed_url
    assert watches[0]["source_name"] in change[0]["message"]
    assert len(gaps) == 2 and all("NOT being" in n["message"] for n in gaps)
    assert client.get("/api/notifications", headers=auth(SUBMITTER)).json()["notifications"] == []


def test_running_a_check_with_no_sources_seeds_the_defaults(client, auth, web):
    result = client.post("/api/reg-monitor/run-check", headers=auth(COMPLIANCE)).json()
    assert result == {"checked": 0, "changed": 0, "errors": 12}       # nothing registered: all unreachable
    assert len(client.get("/api/reg-monitor/watches", headers=auth(COMPLIANCE)).json()["watches"]) == 12


# ── Pricing analysis ────────────────────────────────────────────────────────

OFFER = ("Annual Membership Fee None. Purchase APR 19.99% to 29.99%. Earn 1.5% cash back on purchases. "
         "Penalty Fees Late Payment Up to $45 Returned Payment Up to $40 Overlimit None Other Fees")


def test_pricing_analysis_is_rule_based_and_reports_its_benchmarks(client, auth, llm, submit):
    headers = auth(COMPLIANCE)
    result = client.post("/api/revenue/analyze", json={"text": OFFER, "accounts": 50000}, headers=headers).json()
    assert result["engine"] == "deterministic" and result["tier"] == "no_fee"
    assert result["benchmark_source"]["mode"] == "static"
    late = next(f for f in result["findings"] if f["item"] == "Late Payment Fee")
    assert late["status"] == "EXCEEDS_CAP"
    assert result["summary"]["violations"] >= 1 and result["comparables"]
    assert llm.calls == []                                              # no AI in the numbers

    sid = submit(text=OFFER)
    llm.calls.clear()
    stored = client.post("/api/revenue/analyze", json={"submission_id": sid}, headers=headers).json()
    assert stored["tier"] == "no_fee" and llm.calls == []
    assert client.post("/api/revenue/analyze", json={"text": "  "}, headers=headers).status_code == 400
    assert client.post("/api/revenue/analyze", json={"submission_id": "nope"}, headers=headers).status_code == 404


def test_market_snapshot_shape_and_refresh_permission(client, auth, web):
    snapshot = client.get("/api/revenue/market", headers=auth(SUBMITTER)).json()
    assert set(snapshot) == {"refreshing", "source", "tiers", "cards"}
    assert snapshot["refreshing"] is False and snapshot["cards"] == []
    assert set(snapshot["tiers"]) == {"no_fee", "mid_fee", "premium", "super_premium"}
    assert set(snapshot["tiers"]["no_fee"]) == {"purchase_apr_typical", "cash_back_typical", "comparables"}
    assert snapshot["tiers"]["no_fee"]["purchase_apr_typical"] == [19.99, 29.99]

    assert client.post("/api/revenue/market/refresh", headers=auth(SUBMITTER)).status_code == 403
    started = client.post("/api/revenue/market/refresh", headers=auth(ADMIN))
    assert started.status_code == 200 and started.json()["started"] is True
