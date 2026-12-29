"""The offer builder: the template, the fixed checks, the document, and the path from a
blank start to an approved, exported offer."""
import io
import json
import re

import pytest
from docx import Document
from pypdf import PdfReader

import backend.tests.support  # noqa: F401  (sets the test data directory before the app is imported)
from backend.app.market import disclosure
from backend.app.offers import render, rules
from backend.app.offers.template import BLOCKS, BY_KEY, TEMPLATE_VERSION, applies
from backend.app.pricing import optimizer
from backend.tests.support import SUBMITTER, add_user, drain_jobs
from backend.tests.test_market_intelligence import market  # noqa: F401  (fixture: two cards read once)

ADMIN, COMPLIANCE = "admin@company.com", "compliance@company.com"


def full_offer(**pricing) -> dict:
    """An offer with every feature switched on."""
    offer = rules.blank("mid_fee", "cash_back", "Acme Cash Rewards Visa", "Acme Financial")
    offer["pricing"].update({"penalty_apr": 29.99, "min_interest_charge": 0.5, "late_fee_max": 40.0, **pricing})
    offer["features"]["intro_purchase"] = {"enabled": True, "apr": 0.0, "months": 12}
    offer["features"]["intro_bt"] = {"enabled": True, "apr": 0.0, "months": 15}
    offer["features"]["rewards"]["bonus_amount"] = 200.0
    offer["product"]["prescreened"] = True
    return rules.clean(offer)


def checks_for(offer: dict) -> dict:
    return {check["key"]: check for check in rules.run(offer, render.build(offer))}


# ── The template ─────────────────────────────────────────────────────────────

def test_every_block_is_complete_and_every_figure_it_uses_exists():
    values = set(rules.variables(full_offer())) | {"reward_points"}
    assert len({block.key for block in BLOCKS}) == len(BLOCKS)
    for block in BLOCKS:
        assert block.requirement in ("required", "conditional", "recommended", "optional"), block.key
        if block.requirement in ("required", "conditional"):
            assert block.citation, f"{block.key} is required but cites no rule"
        assert block.free_text or block.variants, block.key
        for variant in block.variants:
            assert render.placeholders(variant.text) <= values, f"{block.key}/{variant.key}"
        for name in block.needs:
            assert all(name in render.placeholders(variant.text) for variant in block.variants), block.key


def test_the_rates_table_reads_back_as_the_figures_entered():
    """The table is laid out as issuers lay theirs out, so the same reader that reads theirs reads ours."""
    offer = full_offer()
    text = render.plain_text(render.build(offer))
    read = disclosure.read(text)
    assert read.problems == []
    got = {key: value[0] for key, value in read.terms.items()}
    pricing = offer["pricing"]
    for key in ("purchase_apr_low", "purchase_apr_high", "bt_apr_low", "bt_apr_high", "cash_advance_apr", "penalty_apr",
                "grace_days", "min_interest_charge", "annual_fee", "bt_fee_pct", "bt_fee_min", "cash_advance_fee_pct",
                "cash_advance_fee_min", "foreign_fee_pct", "late_fee_max", "returned_payment_fee_max"):
        assert got[key] == pricing[key], key
    assert (got["intro_purchase_apr"], got["intro_purchase_months"]) == (0.0, 12.0)
    assert (got["intro_bt_apr"], got["intro_bt_months"]) == (0.0, 15.0)
    # The pricing check reads the same document and finds no fee over a cap.
    found = optimizer.analyze(text)
    assert not [item for item in found["findings"] if item["status"] == "EXCEEDS_CAP"], found["findings"]


def test_a_card_with_no_extras_leaves_those_blocks_out():
    offer = rules.clean(rules.blank("no_fee", "none", "Plain Card", "Acme Financial"))
    document = render.build(offer)
    keys = {block["key"] for section in document["sections"] for block in section["blocks"]}
    assert not keys & {"letter_rewards_cash", "letter_bonus", "letter_intro_purchase", "b_loss_intro", "r_earn_cash",
                       "n_prescreen", "letter_prescreen"}
    assert "Rewards summary" not in [section["title"] for section in document["sections"]]
    text = render.plain_text(document)
    assert "No annual fee." in text and "Penalty APR and When It Applies\nNone" in text
    assert rules.summary(rules.run(offer, document))["ready"]


# ── The fixed checks ─────────────────────────────────────────────────────────

def test_a_sound_offer_passes_and_the_limits_are_the_engines_own():
    checks = checks_for(full_offer())
    assert not [check for check in checks.values() if check["status"] == "fail"]
    assert rules.LATE_FIRST == optimizer.REGULATORY_MAXIMUMS["card_act_late_fee_safe_harbor_first"]["value"]
    assert rules.LATE_REPEAT == optimizer.REGULATORY_MAXIMUMS["card_act_late_fee_safe_harbor_subsequent"]["value"]
    assert checks["mla"]["citation"] == optimizer.REGULATORY_MAXIMUMS["mla_mapr_cap"]["cite"]
    assert checks["grace"]["citation"] == optimizer.REGULATORY_MAXIMUMS["grace_period_minimum_days"]["cite"]
    # What a machine cannot verify is always left for a person.
    assert {"confirm:limits", "confirm:state", "confirm:format", "confirm:prescreen"} <= set(checks)
    assert all(checks[key]["status"] == "confirm" for key in checks if key.startswith("confirm:"))


@pytest.mark.parametrize("change, key", [
    ({"late_fee_max": rules.LATE_REPEAT + 1}, "late_fee"),
    ({"returned_payment_fee_max": rules.LATE_REPEAT + 0.01}, "returned_fee"),
    ({"grace_days": rules.GRACE_MIN - 1}, "grace"),
    ({"purchase_apr_high": 36.0}, "mla"),
    ({"cash_advance_apr": 39.99}, "mla"),
    ({"annual_fee": 501.0, "min_credit_line": 2000.0}, "first_year"),
    ({"purchase_apr_low": 30.0, "purchase_apr_high": 25.0}, "range:purchase"),
    ({"late_fee_max": None}, "entered:late_fee_max"),
    ({"bt_fee_pct": 40.0}, "entered:bt_fee_pct"),
    ({"grace_days": 25.5}, "entered:grace_days"),
])
def test_each_limit_refuses_a_figure_outside_it(change, key):
    checks = checks_for(full_offer(**change))
    assert checks[key]["status"] == "fail", checks[key]


def test_limits_at_their_edge_and_rates_near_the_cap():
    checks = checks_for(full_offer(late_fee_max=rules.LATE_REPEAT, grace_days=rules.GRACE_MIN, annual_fee=500.0,
                                   min_credit_line=2000.0))
    assert [checks[key]["status"] for key in ("late_fee", "grace", "first_year")] == ["pass", "pass", "pass"]
    assert f"${rules.LATE_FIRST:g}" in checks["late_fee"]["detail"]          # the first-violation amount is stated
    near = checks_for(full_offer(cash_advance_apr=31.0))["mla"]
    assert near["status"] == "confirm" and near["fields"] == ["cash_advance_apr"]


def test_introductory_rates_must_last_six_months_and_be_lower():
    offer = full_offer()
    offer["features"]["intro_purchase"].update(months=5)
    offer["features"]["intro_bt"].update(apr=25.0)
    checks = checks_for(offer)
    assert checks["intro_purchase:months"]["status"] == "fail"
    assert checks["intro_bt:rate"]["status"] == "fail"


def test_a_missing_figure_fails_the_block_that_needs_it():
    offer = full_offer(cash_advance_apr=None)
    document = render.build(offer)
    block = next(block for section in document["sections"] for block in section["blocks"] if block["key"] == "t_cash_apr")
    assert block["incomplete"] and block["text"] == ""
    checks = {check["key"]: check for check in rules.run(offer, document)}
    assert checks["block:t_cash_apr"]["status"] == "fail"
    assert "[not entered]" in render.plain_text(document)


@pytest.mark.parametrize("headline, opening, key, status", [
    ("Cash back on everything", "Earn 1.5% cash back on every purchase.", "own:figures", "pass"),
    ("0% APR for a year", "", "own:figures", "fail"),
    ("A $300 bonus", "", "own:figures", "fail"),
    ("Earn a $200 bonus", "Spend $500 and it is yours.", "own:figures", "pass"),
    ("Guaranteed approval", "", "own:claims", "fail"),
    ("You are pre-approved", "", "own:claims", "pass"),               # full_offer is prescreened
    ("A card with no annual fee", "", "own:claims", "fail"),           # it has a $95 fee
    ("No fees, ever", "", "own:claims", "fail"),
    ("The best card for everyday spending", "", "own:claims", "confirm"),
    ("Everyday rewards, made simple", "", "own:claims", "pass"),
])
def test_the_writers_own_words_are_checked_by_fixed_rules(headline, opening, key, status):
    offer = full_offer()
    offer["copy"].update(headline=headline, opening=opening)
    assert checks_for(offer)[key]["status"] == status


def test_pre_approved_is_refused_unless_the_offer_is_prescreened():
    offer = full_offer()
    offer["product"]["prescreened"] = False
    offer["copy"]["headline"] = "You are pre-approved"
    assert checks_for(offer)["own:claims"]["status"] == "fail"


def test_input_is_reduced_to_the_known_shape():
    offer = rules.clean({"product": {"tier": "platinum", "card_type": "miles", "name": "  A   card ", "extra": 1},
                         "pricing": {"late_fee_max": "30", "grace_days": "soon", "annual_fee": float("nan"),
                                     "purchase_apr_low": True, "made_up": 5},
                         "features": {"intro_purchase": "yes", "rewards": {"rate": "2"}},
                         "wording": {"t_grace": "minimum_of", "x": 5}, "copy": {"headline": "x" * 500}, "other": 1})
    assert (offer["product"]["tier"], offer["product"]["card_type"], offer["product"]["name"]) == ("no_fee", "cash_back", "A card")
    assert offer["pricing"]["late_fee_max"] == 30.0 and offer["pricing"]["grace_days"] is None
    assert offer["pricing"]["annual_fee"] is None and offer["pricing"]["purchase_apr_low"] is None
    assert "made_up" not in offer["pricing"] and "other" not in offer
    assert offer["features"]["rewards"]["rate"] == 2.0 and offer["wording"] == {"t_grace": "minimum_of"}
    assert len(offer["copy"]["headline"]) == 160
    assert rules.clean("nonsense") == rules.clean({})


def test_own_wording_must_keep_the_figures_and_use_only_known_ones():
    block = BY_KEY["t_grace"]
    good = "You have {grace_days} days after each billing cycle closes to pay in full and avoid interest on purchases."
    assert render.house_problem(block, good) == ""
    assert "{grace_days}" in render.house_problem(block, "Pay your balance in full each month to avoid interest on purchases.")
    assert "Unknown figure" in render.house_problem(block, good + " Fee: {late_fee}.")
    assert "placeholders" in render.house_problem(block, good.replace("{grace_days}", "25") + " {grace_days}")
    assert render.house_problem(BY_KEY["t_cfpb"], good) == "This block's wording is fixed by regulation."
    assert render.house_problem(block, "{grace_days") != ""


# ── The API: a blank start to an approved offer ──────────────────────────────

def _new(client, headers, **body):
    resp = client.post("/api/offers", headers=headers, json={"name": "Acme Cash", "tier": "no_fee",
                                                             "card_type": "cash_back", **body})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_a_new_offer_starts_at_industry_medians_and_passes(market, auth):  # noqa: F811
    client, headers = market, auth(SUBMITTER)
    view = _new(client, headers)
    offer, industry = view["offer"], view["industry"]
    assert offer["status"] == "draft" and offer["editable"] and view["summary"]["ready"], view["checks"]
    assert (offer["template_version"], offer["rules_version"]) == (TEMPLATE_VERSION, rules.RULES_VERSION)
    assert offer["data"]["product"]["issuer"]                         # the organisation's name
    for field in ("purchase_apr_low", "cash_advance_apr", "foreign_fee_pct"):
        assert offer["data"]["pricing"][field] == round(industry["fields"][field]["median"], 2), field
        assert industry["fields"][field]["cards"] == 2
    # A median never starts an offer outside a limit.
    assert offer["data"]["pricing"]["late_fee_max"] <= rules.LATE_REPEAT
    assert offer["data"]["pricing"]["grace_days"] >= rules.GRACE_MIN
    # Each wording choice says how many issuers word it that way.
    grace = next(choice for choice in view["choices"] if choice["block"] == "t_grace")
    assert {option["key"] for option in grace["options"]} == {"at_least", "minimum_of"}
    assert all({"issuers", "of"} <= set(option["usage"]) for option in grace["options"])


def test_without_market_data_a_new_offer_uses_the_fallback_and_still_passes(client, auth):
    view = _new(client, auth(SUBMITTER), tier="premium")
    assert view["industry"]["fields"] == {} and view["summary"]["ready"]
    assert view["offer"]["data"]["pricing"]["annual_fee"] == 395.0
    assert view["offer"]["data"]["pricing"]["min_credit_line"] >= 395.0 / rules.FIRST_YEAR_RATIO
    assert client.post("/api/offers", headers=auth(SUBMITTER),
                       json={"name": "x", "tier": "gold", "card_type": "cash_back"}).status_code == 400


def test_from_a_blank_start_to_an_approved_exported_offer(client, auth, llm):
    writer, reviewer = auth(SUBMITTER), auth(COMPLIANCE)
    view = _new(client, writer)
    offer_id, data = view["offer"]["id"], view["offer"]["data"]

    # A figure over a limit is saved, shown as failing, and blocks sending.
    data["pricing"]["late_fee_max"] = 45
    view = client.post(f"/api/offers/{offer_id}", headers=writer, json={"data": data}).json()
    assert not view["summary"]["ready"]
    refused = client.post(f"/api/offers/{offer_id}/submit", headers=writer)
    assert refused.status_code == 400 and "Late payment fee" in refused.json()["detail"]

    data["pricing"]["late_fee_max"] = 30
    data["features"]["rewards"]["bonus_amount"] = 200
    data["wording"] = {"t_grace": "minimum_of"}
    data["copy"] = {"headline": "Cash back on everything", "opening": "Simple rewards on every purchase."}
    view = client.post(f"/api/offers/{offer_id}", headers=writer, json={"data": data}).json()
    assert view["summary"]["ready"] and view["offer"]["name"] == "Acme Cash"
    text = render.plain_text(view["document"])
    assert "Your due date will be a minimum of 25 days" in text and "$200 cash back bonus" in text

    # A draft exports marked as a draft, with the checks appendix.
    draft = client.get(f"/api/offers/{offer_id}/export?format=docx", headers=writer)
    assert draft.status_code == 200 and "-DRAFT.docx" in draft.headers["content-disposition"]
    word = Document(io.BytesIO(draft.content))
    assert "DRAFT: NOT APPROVED" in word.sections[0].header.paragraphs[0].text
    cells = [cell.text for table in word.tables for row in table.rows for cell in row.cells]
    assert "Up to $30" in cells and "12 CFR 1026.5(b)(2)(ii)" in cells and "To confirm" in cells

    sent = client.post(f"/api/offers/{offer_id}/submit", headers=writer)
    assert sent.status_code == 200, sent.text
    view = sent.json()
    submission_id = view["offer"]["submission_id"]
    assert view["offer"]["status"] == "submitted" and not view["offer"]["editable"] and view["choices"] == []
    assert client.post(f"/api/offers/{offer_id}", headers=writer, json={"data": data}).status_code == 409
    assert client.post(f"/api/offers/{offer_id}/submit", headers=writer).status_code == 409
    assert client.delete(f"/api/offers/{offer_id}", headers=writer).status_code == 409

    # It is in the review queue as a document like any other, and the AI review ran on its text.
    drain_jobs()
    submission = client.get(f"/api/submissions/{submission_id}", headers=reviewer).json()
    sub = submission.get("submission", submission)
    assert sub["doc_type"] == "offer" and sub["title"] == "Offer: Acme Cash" and sub["status"] != "analyzing"
    assert "Interest Rates and Interest Charges" in sub["document_text"]
    assert any("Interest Rates and Interest Charges" in json.dumps(call["messages"]) for call in llm.calls)

    # Until a reviewer approves it, every export is still a draft.
    pdf = client.get(f"/api/offers/{offer_id}/export?format=pdf", headers=writer)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and "-DRAFT.pdf" in pdf.headers["content-disposition"]
    pages = [" ".join(page.extract_text().split()) for page in PdfReader(io.BytesIO(pdf.content)).pages]
    assert all("DRAFT: NOT APPROVED" in page for page in pages)
    assert "Annual Percentage Rate (APR) for Purchases" in pages[0] and "Appendix: checks" in "".join(pages)

    assert client.post(f"/api/submissions/{submission_id}/review", headers=reviewer,
                       json={"decision": "approved", "notes": "Fine."}).status_code == 200
    view = client.get(f"/api/offers/{offer_id}", headers=writer).json()
    assert view["offer"]["approval"]["by"] == "Compliance Officer" and not view["offer"]["can_reopen"]
    final = client.get(f"/api/offers/{offer_id}/export?format=pdf", headers=writer)
    assert "DRAFT" not in final.headers["content-disposition"]
    first = " ".join(PdfReader(io.BytesIO(final.content)).pages[0].extract_text().split())
    assert "APPROVED by Compliance Officer" in first and "NOT APPROVED" not in first
    assert f"Template {TEMPLATE_VERSION}" in first and f"Rules {rules.RULES_VERSION}" in first
    assert client.get(f"/api/offers/{offer_id}/export?format=txt", headers=writer).status_code == 400


def test_what_was_sent_is_what_is_kept_and_a_rejected_offer_can_be_reopened(client, auth):
    writer, reviewer = auth(SUBMITTER), auth(COMPLIANCE)
    view = _new(client, writer)
    offer_id = view["offer"]["id"]
    assert not client.post(f"/api/offers/{offer_id}/reopen", headers=writer).status_code == 200      # still a draft
    sent = client.post(f"/api/offers/{offer_id}/submit", headers=writer).json()
    drain_jobs()
    # A wording added afterwards does not change the offer that was sent.
    added = client.post("/api/offers/wordings", headers=reviewer, json={
        "block_key": "t_grace", "text": "You have {grace_days} days after each cycle closes to pay in full and avoid interest."})
    assert added.status_code == 200, added.text
    assert client.get(f"/api/offers/{offer_id}", headers=writer).json()["document"] == sent["document"]
    assert client.post(f"/api/offers/{offer_id}/reopen", headers=writer).status_code == 409           # awaiting review

    assert client.post(f"/api/submissions/{sent['offer']['submission_id']}/review", headers=reviewer,
                       json={"decision": "rejected", "notes": "Lower the cash advance rate."}).status_code == 200
    view = client.get(f"/api/offers/{offer_id}", headers=writer).json()
    assert view["offer"]["can_reopen"] and view["offer"]["approval"] is None
    view = client.post(f"/api/offers/{offer_id}/reopen", headers=writer).json()
    assert view["offer"]["status"] == "draft" and view["offer"]["editable"] and view["offer"]["submission_id"] is None

    # The organisation's own wording is now a choice, and choosing it puts it in the document.
    grace = next(choice for choice in view["choices"] if choice["block"] == "t_grace")
    own = next(option for option in grace["options"] if option["source"] == "house")
    assert own["text"].startswith("You have 25 days")
    data = view["offer"]["data"]
    data["wording"]["t_grace"] = own["key"]
    view = client.post(f"/api/offers/{offer_id}", headers=writer, json={"data": data}).json()
    assert "You have 25 days after each cycle closes" in render.plain_text(view["document"])
    assert view["summary"]["ready"]
    # If the wording is later removed, the offer falls back to the template's.
    assert client.delete(f"/api/offers/wordings/{own['key'].split(':')[1]}", headers=reviewer).status_code == 200
    view = client.get(f"/api/offers/{offer_id}", headers=writer).json()
    assert "Your due date is at least 25 days" in render.plain_text(view["document"])


def test_offers_are_private_to_their_writer_and_organisation(client, auth):
    writer = auth(SUBMITTER)
    offer_id = _new(client, writer)["offer"]["id"]
    add_user("other.writer@company.com", role="submitter", company="Acme Financial")
    add_user("outsider@elsewhere.com", role="admin", company="Elsewhere Bank")
    resp = client.post("/api/auth/login", json={"email": "outsider@elsewhere.com", "password": backend.tests.support.GOOD_PASSWORD})
    outsider = {"Authorization": f"Bearer {resp.json()['token']}"}
    assert client.get(f"/api/offers/{offer_id}", headers=outsider).status_code == 404
    assert client.get("/api/offers", headers=outsider).json()["offers"] == []
    assert client.get(f"/api/offers/{offer_id}/export", headers=outsider).status_code == 404
    assert client.get(f"/api/offers/{offer_id}").status_code == 401
    # Reviewers see every offer in the organisation; a writer sees their own.
    assert [row["id"] for row in client.get("/api/offers", headers=auth(COMPLIANCE)).json()["offers"]] == [offer_id]
    assert [row["id"] for row in client.get("/api/offers", headers=writer).json()["offers"]] == [offer_id]
    assert client.delete(f"/api/offers/{offer_id}", headers=writer).status_code == 200
    assert client.get(f"/api/offers/{offer_id}", headers=writer).status_code == 404


def test_only_reviewers_manage_the_organisations_wording(client, auth):
    good = {"block_key": "letter_bonus",
            "text": "Get {bonus} when you spend {bonus_spend} on purchases within {bonus_days} days of opening your account."}
    assert client.post("/api/offers/wordings", headers=auth(SUBMITTER), json=good).status_code == 403
    for body, message in (
            ({**good, "text": "Get a big bonus when you spend enough in your first few months with us."}, "{bonus}"),
            ({**good, "block_key": "t_cfpb"}, "fixed by regulation"),
            ({**good, "block_key": "nope"}, "Unknown block")):
        refused = client.post("/api/offers/wordings", headers=auth(COMPLIANCE), json=body)
        assert refused.status_code in (400, 404) and message in refused.json()["detail"]
    wording_id = client.post("/api/offers/wordings", headers=auth(COMPLIANCE), json=good).json()["id"]
    template = client.get("/api/offers/template", headers=auth(SUBMITTER)).json()
    blocks = {block["key"]: block for section in template["sections"] for block in section["blocks"]}
    assert blocks["letter_bonus"]["house_wordings"][0]["id"] == wording_id
    assert blocks["t_late_fee"]["requirement"] == "required" and "1026.52(b)" in blocks["t_late_fee"]["citation"]
    assert template["version"] == TEMPLATE_VERSION and "state law" in template["note"]
    assert client.delete(f"/api/offers/wordings/{wording_id}", headers=auth(SUBMITTER)).status_code == 403
    assert client.delete(f"/api/offers/wordings/{wording_id}", headers=auth(COMPLIANCE)).status_code == 200
    assert client.delete(f"/api/offers/wordings/{wording_id}", headers=auth(COMPLIANCE)).status_code == 404


def test_an_ai_draft_is_only_returned_if_it_passes_the_fixed_checks(client, auth, llm):
    writer = auth(SUBMITTER)
    offer_id = _new(client, writer)["offer"]["id"]
    llm.raw = json.dumps({"headline": "Rewards on every purchase", "opening": "Earn 1.5% cash back on everything you buy."})
    good = client.post(f"/api/offers/{offer_id}/draft-copy", headers=writer)
    assert good.status_code == 200 and good.json()["headline"] == "Rewards on every purchase"
    # The model is told only the figures it may use: no rate or fee is in its prompt.
    prompt = llm.calls[-1]["messages"][0]["content"]
    assert "1.5% cash back" in prompt and not re.search(r"\d+\.\d+% to|APR of|\$\d+ fee", prompt)
    # Nothing is saved until the writer keeps it.
    assert client.get(f"/api/offers/{offer_id}", headers=writer).json()["offer"]["data"]["copy"]["headline"] == ""

    for bad in ({"headline": "0% APR for 12 months", "opening": "A great rate."},
                {"headline": "Guaranteed approval", "opening": "Apply today."},
                {"headline": "", "opening": ""}):
        llm.raw = json.dumps(bad)
        refused = client.post(f"/api/offers/{offer_id}/draft-copy", headers=writer)
        assert refused.status_code == 502 and "yourself" in refused.json()["detail"], refused.text


def test_options_describe_every_field_with_its_limit(client, auth):
    options = client.get("/api/offers/options", headers=auth(SUBMITTER)).json()
    fields = {field["key"]: field for field in options["fields"]}
    assert fields["late_fee_max"]["citation"] == rules.PENALTY_CITE and "$41" in fields["late_fee_max"]["limit"]
    assert fields["grace_days"]["limit"] == "At least 21 days"
    assert set(fields) >= set(rules.PRICING_FIELDS) | set(rules.FEATURE_FIELDS)
    assert "counsel" in options["note"] and options["ai_available"] is True
    for block in BLOCKS:                       # every block applies to some offer
        assert applies(block, full_offer()) or applies(block, rules.clean(rules.blank("no_fee", "points"))) \
            or applies(block, rules.clean(rules.blank("no_fee", "none"))), block.key


def test_usage_counts_the_issuers_who_use_every_sentence_of_a_wording():
    from backend.app.market import wording
    from backend.app.offers import reference

    def clause(issuer, text):
        return {"issuer": issuer, "card_name": issuer, "card_key": issuer, "clause_type": "grace_period", "text": text,
                "pattern": wording.pattern(text), "source_kind": "terms", "source_url": "https://example.com"}
    pay = "We will not charge you interest on purchases if you pay your entire balance by the due date each month."
    clauses = [clause(issuer, pay) for issuer in "ABC"]
    clauses += [clause(issuer, "Your due date is at least 25 days after the close of each billing cycle.") for issuer in "AB"]
    clauses += [clause("C", "Your due date will be a minimum of 21 days after the close of each billing cycle.")]
    library = {"grace_period": {"groups": wording.group(clauses), "total": 3}}
    at_least, minimum = (variant.text.format(grace_days="23") for variant in BY_KEY["t_grace"].variants)
    assert reference.usage("grace_period", at_least, library) == {"issuers": 2, "of": 3}
    assert reference.usage("grace_period", minimum.replace("new purchases", "purchases"), library) == {"issuers": 1, "of": 3}
    unused = "Interest on cash advances and balance transfers starts on the day of the transaction. "
    assert reference.usage("grace_period", unused + pay, library) == {"issuers": 0, "of": 3}
    assert reference.usage("grace_period", "", library) == {} and reference.usage("late_fee", "Up to $30", library) == {}
    assert reference._SENTENCE_END.split("3% of each transaction in U.S. dollars. This fee applies.") == [
        "3% of each transaction in U.S. dollars.", "This fee applies."]
