"""Market intelligence: reading rates-and-fees tables, the wording library, the daily run and its API.

The fixtures are the rates-and-fees tables of five issuers as their public pages showed them.
"""
from pathlib import Path

import pytest

import backend.tests.support  # noqa: F401  (sets the test data directory before the app is imported)
from backend.app.market import disclosure, pipeline, repo, wording
from backend.tests.support import page

FIXTURES = Path(__file__).parent / "fixtures" / "market"
PAD = " Lorem ipsum dolor sit amet. " * 30


def table(name: str) -> str:
    return (FIXTURES / f"{name}.txt").read_text()


def values(name: str) -> dict:
    return {term: value for term, (value, _) in disclosure.read(table(name)).terms.items()}


# ── Reading the table ────────────────────────────────────────────────────────

def test_every_priced_term_is_read_from_a_full_table():
    v = values("chase")
    assert (v["purchase_apr_low"], v["purchase_apr_high"]) == (18.74, 28.24)
    assert (v["intro_purchase_apr"], v["intro_purchase_months"]) == (0.0, 15.0)
    assert (v["bt_apr_low"], v["bt_apr_high"], v["intro_bt_months"]) == (18.74, 28.24, 15.0)
    assert (v["cash_advance_apr"], v["penalty_apr"], v["penalty_apr_applies"]) == (28.99, 29.99, 1.0)
    assert (v["grace_days"], v["min_interest_charge"], v["annual_fee"]) == (21.0, 0.0, 0.0)
    assert (v["bt_fee_pct"], v["bt_fee_min"], v["intro_bt_fee_pct"]) == (5.0, 5.0, 3.0)
    assert (v["cash_advance_fee_pct"], v["cash_advance_fee_min"], v["foreign_fee_pct"]) == (5.0, 10.0, 3.0)
    assert (v["late_fee_max"], v["returned_payment_fee_max"]) == (40.0, 40.0)


def test_listed_rates_minimum_charges_and_missing_rows():
    v = values("wells_fargo")
    assert (v["purchase_apr_low"], v["purchase_apr_high"]) == (18.99, 28.99)     # "18.99%, 24.99%, or 28.99%"
    assert (v["grace_days"], v["min_interest_charge"], v["late_fee_max"]) == (25.0, 1.0, 40.0)
    assert "penalty_apr" not in v and "returned_payment_fee_max" not in v       # rows this issuer does not print


def test_none_is_read_as_zero_and_never_as_a_missing_value():
    v = values("truist")
    assert (v["penalty_apr_applies"], v["foreign_fee_pct"], v["returned_payment_fee_max"]) == (0.0, 0.0, 0.0)
    assert "penalty_apr" not in v
    assert (v["bt_fee_pct"], v["bt_fee_min"], v["cash_advance_fee_pct"]) == (3.0, 10.0, 4.0)


def test_tables_from_pdfs_with_footnotes_between_rates_and_fees():
    td, navy = values("td"), values("navy_federal")
    assert (td["purchase_apr_low"], td["purchase_apr_high"]) == (18.74, 28.74) and "intro_purchase_apr" not in td
    assert (td["intro_bt_apr"], td["intro_bt_months"], td["returned_payment_fee_max"]) == (0.0, 15.0, 40.0)
    assert (navy["purchase_apr_low"], navy["purchase_apr_high"], navy["intro_bt_apr"]) == (14.4, 18.0, 1.99)
    assert (navy["late_fee_max"], navy["annual_fee"], navy["bt_fee_pct"]) == (20.0, 0.0, 0.0)
    # "None at our ATMs. Otherwise $0.50 per transaction" is not a clear zero, so it is not turned into a number.
    assert "cash_advance_fee_pct" not in navy


def test_a_page_without_a_table_gives_nothing_and_implausible_values_are_reported():
    assert disclosure.read("Earn unlimited 1.5% cash back. $0 annual fee. " + PAD) is None
    broken = table("chase").replace("Up to $40. Over", "Up to $400. Over")
    result = disclosure.read(broken)
    assert "late_fee_max" not in result.terms and any("Late payment fee" in problem for problem in result.problems)


# ── Wording ──────────────────────────────────────────────────────────────────

def _clauses() -> list:
    out = []
    for issuer in ("chase", "wells_fargo", "truist", "td", "navy_federal"):
        for kind, sentence in wording.clauses_from_rows(disclosure.read(table(issuer)).rows):
            out.append({"issuer": issuer, "card_name": issuer, "clause_type": kind, "text": sentence,
                        "pattern": wording.pattern(sentence)})
    return out


def test_numbers_are_masked_so_the_same_sentence_counts_once():
    a = "Your due date is at least 25 days after the close of each billing cycle."
    b = "Your due date is at least 21 days after the close of each billing cycle."
    assert wording.pattern(a) == wording.pattern(b)
    assert wording.template(a) == "Your due date is at least {N} days after the close of each billing cycle."
    assert wording.template("Either $10 or 5% of the amount") == "Either ${N} or {N}% of the amount"
    assert wording.template("18.99%, 24.99%, or 28.99%, based on") == "{N}% to {N}%, based on"


def test_phrasings_are_ranked_by_how_many_issuers_use_them():
    clauses = _clauses()
    late = wording.group([c for c in clauses if c["clause_type"] == "late_fee"])
    assert late[0]["template"].startswith("Up to ${N}") and len(late[0]["issuers"]) == 5
    grace = wording.group([c for c in clauses if c["clause_type"] == "grace_period"])
    top = [group for group in grace if "at least {N} days" in group["template"]]
    assert top[0]["issuers"] == ["navy_federal", "td", "truist", "wells_fargo"]      # Chase words it differently
    assert any(group["issuers"] == ["chase"] and "minimum of {N} days" in group["template"] for group in grace)
    variable = wording.group([c for c in clauses if c["clause_type"] == "variable_rate"])
    assert len(variable[0]["issuers"]) == 5


def test_a_pasted_clause_finds_the_closest_industry_phrasing():
    grace = wording.group([c for c in _clauses() if c["clause_type"] == "grace_period"])
    score, best = wording.closest("Your payment due date is at least 23 days after the close of each billing cycle.", grace)[0]
    assert score > 0.8 and "at least {N} days" in best["template"]


def test_marketing_clauses_skip_headings_and_script_placeholders():
    found = dict(wording.clauses_from_marketing(
        "NEW CARDMEMBER OFFER Earn a $200 bonus Earn a $200 bonus after you spend $500 on purchases in the first "
        "3 months from account opening. EARN REWARDS Earn unlimited 1.5% cash back on every purchase. "
        "Earn $ cash back bonus after spending $ on purchases in the first months."))
    assert found["welcome_bonus"].startswith("Earn a $200 bonus after you spend $500")
    assert found["rewards_earn"] == "Earn unlimited 1.5% cash back on every purchase."


# ── Checks ───────────────────────────────────────────────────────────────────

def test_values_that_fail_a_check_are_held_with_a_reason():
    ok, held = pipeline.check_values("no_fee", {"purchase_apr_low": 29.0, "purchase_apr_high": 19.0, "annual_fee": 95.0,
                                                "late_fee_max": 40.0}, {}, {})
    assert ok == {"late_fee_max": 40.0}
    assert "above the highest" in held["purchase_apr_low"] and "tier" in held["annual_fee"]


def test_a_jump_is_held_until_a_second_read_confirms_it():
    before = {"cash_advance_apr": 28.99, "late_fee_max": 40.0}
    ok, held = pipeline.check_values("no_fee", {"cash_advance_apr": 18.99, "late_fee_max": 41.0}, before, {})
    assert ok == {"late_fee_max": 41.0} and "second read" in held["cash_advance_apr"]
    ok, held = pipeline.check_values("no_fee", {"cash_advance_apr": 18.99}, before, {"cash_advance_apr": 18.99})
    assert ok == {"cash_advance_apr": 18.99} and not held


# ── The daily run ────────────────────────────────────────────────────────────

CARD_PAGE = "https://cards.bank.example/cash"
TERMS_PAGE = "https://www.bank.example/cash/pricing-terms"
OTHER_PAGE = "https://www.other.example/card"


def _card(key="bank_cash", issuer="Example Bank", name="Example Cash", marketing=CARD_PAGE, terms=""):
    return {"card_key": key, "issuer": issuer, "card_name": name, "tier": "no_fee", "marketing_url": marketing,
            "terms_url": terms}


def _marketing(extra="") -> str:
    return page("Earn unlimited 1.5% cash back on every purchase. $0 annual fee. "
                f'<a href="{TERMS_PAGE}?offer=1">Pricing &amp; Terms</a> <a href="https://evil.example/x">Rates &amp; Fees</a> '
                + extra + PAD)


def test_run_follows_the_terms_link_and_stores_values_clauses_copies_and_statistics(database, web):
    web.set(CARD_PAGE, _marketing())
    web.set(TERMS_PAGE + "?offer=1", page(table("chase")))
    web.set(OTHER_PAGE, page(table("truist") + PAD))               # the table sits on the card's own page
    out = pipeline.run(delay=0, cards=[_card(), _card("other_card", "Other Bank", "Other Card", OTHER_PAGE)])
    assert (out["ok"], out["failed"], out["tables"]) == (2, 0, 2)
    assert not any("evil.example" in url for url in web.requested)   # only the issuer's own site is followed

    terms = {(row["card_key"], row["term"]): row for row in repo.latest_terms()}
    late = terms[("bank_cash", "late_fee_max")]
    assert late["value"] == 40.0 and late["source_kind"] == "terms" and "Up to $40" in late["evidence"]
    assert terms[("bank_cash", "base_rewards_rate")]["source_kind"] == "marketing"
    pages = repo.latest_pages()
    assert pages[("bank_cash", "terms")]["status"] == "ok" and pages[("bank_cash", "terms")]["content_hash"]
    clauses = repo.current_clauses(clause_type="late_fee")
    assert {clause["issuer"] for clause in clauses} == {"Example Bank", "Other Bank"}

    repo.snapshot_stats({"bank_cash", "other_card"})
    stats = {(s["tier"], s["term"]): s for s in repo.summarise(repo.latest_terms())}
    assert stats[("all", "grace_days")]["cards"] == 2 and stats[("all", "grace_days")]["median"] == 23.0
    assert stats[("no_fee", "bt_fee_pct")]["low"] == 3.0 and stats[("no_fee", "bt_fee_pct")]["high"] == 5.0
    assert [point["median"] for point in repo.history("grace_days")] == [23.0]


def test_a_card_whose_terms_cannot_be_read_still_gives_headline_figures_and_says_why(database, web):
    web.set(CARD_PAGE, page("After that your variable APR will be 18.99%, 24.99% or 28.99%. $0 annual fee " + PAD))
    out = pipeline.run(delay=0, cards=[_card()])
    assert (out["ok"], out["tables"]) == (1, 0)
    terms = {row["term"]: row for row in repo.latest_terms()}
    assert terms["purchase_apr_high"]["value"] == 28.99 and "late_fee_max" not in terms
    assert "no link to a rates and fees page" in repo.latest_pages()[("bank_cash", "terms")]["error"]


def test_changes_are_recorded_and_a_jump_waits_for_a_second_read(database, web):
    web.set(CARD_PAGE, _marketing())
    web.set(TERMS_PAGE + "?offer=1", page(table("chase")))
    card = [_card()]
    assert pipeline.run(delay=0, cards=card)["changes"] == 0          # the first read is the baseline

    changed = (table("chase").replace("Late Payment Up to $40", "Late Payment Up to $41")
               .replace("Cash Advance APR 28.99%", "Cash Advance APR 18.99%")
               .replace("a minimum of 21 days after the close", "no fewer than 21 days following the close"))
    web.set(TERMS_PAGE + "?offer=1", page(changed))
    out = pipeline.run(delay=0, cards=card)
    found = {(change["kind"], change["subject"]): change for change in repo.recent_changes()}
    assert found[("price", "late_fee_max")]["old_value"] == "$40" and found[("price", "late_fee_max")]["new_value"] == "$41"
    assert ("wording", "grace_period") in found and ("price", "cash_advance_apr") not in found
    assert out["held"] == 1 and repo.held_terms()[0]["term"] == "cash_advance_apr"
    assert {row["term"]: row["value"] for row in repo.latest_terms()}["cash_advance_apr"] == 28.99

    pipeline.run(delay=0, cards=card)                                  # the same value again: now it is accepted
    assert {row["term"]: row["value"] for row in repo.latest_terms()}["cash_advance_apr"] == 18.99
    assert any(change["subject"] == "cash_advance_apr" for change in repo.recent_changes()) and not repo.held_terms()


def test_a_day_the_table_cannot_be_read_keeps_its_figures_and_reports_no_change(database, web):
    headline = "After that your variable APR will be 18.49% to 27.99%. "       # the card page's own, slightly different, figure
    web.set(CARD_PAGE, _marketing(headline))
    web.set(TERMS_PAGE + "?offer=1", page(table("chase")))
    card = [_card()]
    pipeline.run(delay=0, cards=card)
    web.set(TERMS_PAGE + "?offer=1", status=403)                               # the issuer blocks the table today
    out = pipeline.run(delay=0, cards=card)
    assert (out["ok"], out["tables"], out["changes"]) == (1, 0, 0) and not repo.recent_changes()
    terms = {row["term"]: row for row in repo.latest_terms()}
    assert terms["purchase_apr_low"]["value"] == 18.74 and terms["purchase_apr_low"]["source_kind"] == "terms"
    assert "403" in repo.latest_pages()[("bank_cash", "terms")]["error"]
    # The pricing check reads this table: the card stays in it, with the table's figure.
    from sqlalchemy import select

    from backend.app.platform.db import all_rows, tx
    from backend.app.platform.schema import market_pricing
    with tx() as conn:
        rows = all_rows(conn.execute(select(market_pricing).order_by(market_pricing.c.fetched_at)))
    assert (rows[-1]["status"], rows[-1]["purchase_apr_low"]) == ("ok", 18.74)


def test_cards_are_read_in_an_order_that_spreads_requests_to_one_site():
    cards = [_card(key, marketing=f"https://{site}/{key}") for key, site in (
        ("a1", "cards.a.example"), ("a2", "www.a.example"), ("a3", "a.example"), ("b1", "b.example"), ("c1", "c.example"))]
    assert [card["card_key"] for card in pipeline._interleave(cards)] == ["a1", "b1", "c1", "a2", "a3"]


def test_a_marketing_clause_without_an_end_is_left_out():
    text = ("Earn 100,000 bonus points after you spend $6,000 on purchases in the first 3 months from account opening "
            "See details Refer friends " + "and more words " * 30)
    assert dict(wording.clauses_from_marketing(text))["welcome_bonus"] == (
        "Earn 100,000 bonus points after you spend $6,000 on purchases in the first 3 months from account opening")
    assert not wording.clauses_from_marketing("Earn 5 points after you spend " + "on this and that " * 30)


# ── The API ──────────────────────────────────────────────────────────────────

@pytest.fixture
def market(client, auth, web):
    """Two cards on the source list, read once; the built-in cards are switched off."""
    admin = auth("admin@company.com")
    for row in client.get("/api/market/health", headers=admin).json()["cards"]:
        assert client.post(f"/api/market/sources/{row['card_key']}/active", json={"is_active": False}, headers=admin).status_code == 200
    for issuer, name, url, terms in (("Example Bank", "Example Cash", CARD_PAGE, ""),
                                     ("Other Bank", "Other Card", OTHER_PAGE, "")):
        resp = client.post("/api/market/sources", headers=admin, json={
            "issuer": issuer, "card_name": name, "tier": "no_fee", "marketing_url": url, "terms_url": terms})
        assert resp.status_code == 200, resp.text
    web.set(CARD_PAGE, _marketing())
    web.set(TERMS_PAGE + "?offer=1", page(table("chase")))
    web.set(OTHER_PAGE, page(table("truist") + PAD))
    assert pipeline.run(delay=0)["ok"] == 2
    return client


def test_pricing_statistics_and_the_cards_behind_them(market, auth):
    body = market.get("/api/market/pricing", headers=auth("marketing@company.com")).json()
    assert (body["cards_configured"], body["cards_read"], body["cards_with_full_table"], body["issuers_read"]) == (2, 2, 2, 2)
    stats = {stat["term"]: stat for stat in body["stats"]}
    assert stats["late_fee_max"]["median"] == 40.0 and stats["late_fee_max"]["cards"] == 2
    assert stats["grace_days"]["low"] == 21.0 and stats["grace_days"]["high"] == 25.0 and stats["grace_days"]["unit"] == "days"
    assert stats["penalty_apr_applies"]["mean"] == 0.5
    card = next(card for card in body["cards"] if card["card_name"] == "Example Cash")
    assert card["terms"]["late_fee_max"]["source_url"].startswith(TERMS_PAGE) and "advertise" in body["note"]
    history = market.get("/api/market/pricing/history?term=late_fee_max", headers=auth("marketing@company.com")).json()
    assert len(history["points"]) == 1 and history["points"][0]["median"] == 40.0
    assert market.get("/api/market/pricing?tier=nope", headers=auth("marketing@company.com")).status_code == 400
    # The pricing check reads the same run.
    assert market.get("/api/revenue/market", headers=auth("marketing@company.com")).json()["source"]["cards_read"] == 2


def test_wording_library_ranks_phrasings_and_compares_a_pasted_clause(market, auth):
    headers = auth("marketing@company.com")
    overview = {kind["key"]: kind for kind in market.get("/api/market/wording", headers=headers).json()["types"]}
    assert overview["late_fee"]["issuers"] == 2 and overview["late_fee"]["issuers_total"] == 2
    detail = market.get("/api/market/wording/late_fee", headers=headers).json()
    top = detail["groups"][0]
    assert top["template"].startswith("Up to ${N}") and (top["issuer_count"], top["issuers_total"]) == (2, 2)
    assert {example["issuer"] for example in top["examples"]} == {"Example Bank", "Other Bank"}
    assert all(example["source_url"].startswith("https://") for example in top["examples"])
    assert market.get("/api/market/wording/nope", headers=headers).status_code == 404

    compared = market.post("/api/market/wording/compare", headers=headers, json={
        "text": "Your due date is at least 24 days after the close of each billing cycle."}).json()
    assert compared["matches"][0]["clause_type"] == "grace_period" and compared["matches"][0]["score"] > 0.9
    assert compared["template"].startswith("Your due date is at least {N} days")
    assert market.post("/api/market/wording/compare", headers=headers, json={"text": "hi"}).status_code == 400


def test_changes_reach_reviewers_and_data_health_explains_gaps(market, auth, web):
    web.set(TERMS_PAGE + "?offer=1", page(table("chase").replace("Late Payment Up to $40", "Late Payment Up to $41")))
    web.set(OTHER_PAGE, error=__import__("requests").exceptions.ConnectTimeout("slow"))
    pipeline.run(delay=0)
    reviewer = auth("compliance@company.com")
    change = market.get("/api/market/changes", headers=reviewer).json()["changes"][0]
    assert (change["subject_label"], change["old_value"], change["new_value"]) == ("Late payment fee, up to", "$40", "$41")
    notes = market.get("/api/notifications", headers=reviewer).json()["notifications"]
    assert any(note["type"] == "market_change" and "Example Cash" in note["message"] for note in notes)
    assert not any(note["type"] == "market_change"
                   for note in market.get("/api/notifications", headers=auth("marketing@company.com")).json()["notifications"])

    health = market.get("/api/market/health", headers=reviewer).json()
    rows = {row["card_name"]: row for row in health["cards"]}
    assert rows["Other Card"]["card_page"]["status"] == "failed" and "timed out" in rows["Other Card"]["card_page"]["error"]
    assert rows["Example Cash"]["terms_page"]["status"] == "ok" and rows["Example Cash"]["values_from_table"] > 15
    assert health["summary"]["active"] == 2
    # The earlier figures of a card that could not be read today stay in use until they are two weeks old.
    assert market.get("/api/market/pricing", headers=reviewer).json()["cards_read"] == 2


def test_only_administrators_change_the_source_list_and_addresses_are_checked(market, auth, web):
    body = {"issuer": "New Bank", "card_name": "New Card", "tier": "no_fee", "marketing_url": "https://new.example/card"}
    assert market.post("/api/market/sources", json=body, headers=auth("compliance@company.com")).status_code == 403
    assert market.post("/api/market/sources", json=body).status_code == 401
    admin = auth("admin@company.com")
    web.dns["intranet.example"] = "10.0.0.5"
    for bad in ({"marketing_url": "http://new.example/card"}, {"marketing_url": "https://intranet.example/card"},
                {"tier": "gold"}, {"card_name": " "}, {"marketing_url": CARD_PAGE}):
        assert market.post("/api/market/sources", json={**body, **bad}, headers=admin).status_code == 400, bad
    assert market.post("/api/market/sources", json=body, headers=admin).json()["card_key"] == "new_bank_new_card"
    assert market.post("/api/market/sources/unknown/active", json={"is_active": True}, headers=admin).status_code == 404
