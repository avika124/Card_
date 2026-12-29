"""Tests for the live competitor-pricing feed (no network: pages are fixtures)."""
from datetime import datetime, timedelta, timezone

import backend.tests.support  # noqa: F401  (sets the test data directory before the app is imported)
from backend.app.market import monitor as mm
from backend.app.pricing.optimizer import TIERS, analyze

PAD = " Lorem ipsum dolor sit amet. " * 30

CHASE_NO_FEE = (
    "Cash Back (10) 0% Intro APR (6) No Annual Fee (14) Opens No Annual Fee page in the same window. "
    "After the intro period, a variable APR of 18.49 Min. of (7.00+11.49) and 29.99 %\u2013 27.99 "
    "Min. of (7.00+20.99) and 29.99 %. \u2020 ANNUAL FEE $0 \u2020 Earn unlimited 1.5% cash back or more on all purchases."
)
WELLS = ("After that your variable APR will be 18.99%, 24.99% or 28.99%. "
         "Plus, enjoy unlimited 2% cash rewards on purchases. $0 annual fee Important credit terms")
CAPITAL_ONE = "Annual fee $395 Purchase rate 19.99% - 28.99% variable APR Credit level Excellent"
DISCOVER = ("0% intro APR for 15 months on purchases and balance transfers; 18.99% to 28.99% variable APR "
            "after that; No annual fee See rates. Plus, earn 1% cash back on all other purchases.")
AMEX = ("Cash Back Rewards Points No Annual Fee 0% Intro APR No FX Fee. The annual fee for the "
        "American Express Gold Card is $325 for a Basic Card. Additional Cards have a $0 annual fee.")
SAPPHIRE_NAV_ONLY = "Rewards (41) No Annual Fee (14) Opens No Annual Fee page in the same window. Travel (33)"


def test_range_with_embedded_formula_tooltip():
    d = mm.extract_card_pricing(CHASE_NO_FEE, "no_fee")
    assert (d["purchase_apr_low"], d["purchase_apr_high"]) == (18.49, 27.99)
    assert d["annual_fee"] == 0.0 and d["base_rewards_rate"] == 1.5
    assert "18.49%" in d["evidence"]["purchase_apr"]


def test_listed_rates_become_a_range():
    d = mm.extract_card_pricing(WELLS, "no_fee")
    assert (d["purchase_apr_low"], d["purchase_apr_high"]) == (18.99, 28.99)
    assert d["annual_fee"] == 0.0 and d["base_rewards_rate"] == 2.0


def test_intro_rate_is_not_the_purchase_apr_and_category_base_rate_is_ignored():
    d = mm.extract_card_pricing(DISCOVER, "no_fee")
    assert (d["purchase_apr_low"], d["purchase_apr_high"]) == (18.99, 28.99)
    assert d["annual_fee"] == 0.0
    assert d["base_rewards_rate"] is None


def test_fee_and_rate_for_a_premium_card():
    d = mm.extract_card_pricing(CAPITAL_ONE, "premium")
    assert d["annual_fee"] == 395.0 and d["purchase_apr_high"] == 28.99


def test_fee_only_page_and_additional_card_fee_not_mistaken():
    d = mm.extract_card_pricing(AMEX, "premium")
    assert d["annual_fee"] == 325.0
    assert d["purchase_apr_low"] is None


def test_navigation_link_is_not_read_as_no_annual_fee():
    d = mm.extract_card_pricing(SAPPHIRE_NAV_ONLY, "no_fee")
    assert d["annual_fee"] is None


def test_fee_outside_the_tier_band_is_rejected_not_trusted():
    d = mm.extract_card_pricing("The annual fee for this card is $695. $695 annual fee", "mid_fee")
    assert d["annual_fee"] is None
    assert "needs review" in d["problem"]


def test_implausible_rates_are_dropped():
    d = mm.extract_card_pricing("variable APR of 1.99% - 99.99% and 45.00% to 60.00% variable APR", "no_fee")
    assert d["purchase_apr_low"] is None


def _obs(name, tier, lo=None, hi=None, fee=None, rew=None, age_days=0, status="ok"):
    t = datetime.now(timezone.utc) - timedelta(days=age_days)
    return {"card_key": name, "card_name": name, "tier": tier, "status": status, "fetched_at": t.isoformat(),
            "purchase_apr_low": lo, "purchase_apr_high": hi, "annual_fee": fee, "base_rewards_rate": rew}


def test_live_tiers_need_two_cards_and_never_touch_other_tiers():
    obs = [_obs("A", "no_fee", 18.49, 27.99, 0, 1.5), _obs("B", "no_fee", 18.99, 28.99, 0, 2.0),
           _obs("C", "premium", 19.99, 28.99, 395)]
    tiers, src = mm.build_live_tiers(TIERS, obs)
    assert tiers["no_fee"]["purchase_apr_typical"] == (18.49, 28.99)
    assert tiers["no_fee"]["cash_back_typical"] == (1.5, 2.0)
    assert tiers["premium"]["purchase_apr_typical"] == TIERS["premium"]["purchase_apr_typical"]
    assert tiers["premium"]["comparables"][0] == "C ($395)"
    assert src["mode"] == "live" and src["per_tier"]["premium"]["purchase_apr"] == "static"
    assert TIERS["no_fee"]["purchase_apr_typical"] == (19.99, 29.99)  # static table not mutated


def test_stale_or_failed_observations_fall_back_to_static():
    obs = [_obs("A", "no_fee", 18.49, 27.99, 0, age_days=mm.MAX_AGE_DAYS + 1),
           _obs("B", "no_fee", 18.99, 28.99, 0, status="failed")]
    tiers, src = mm.build_live_tiers(TIERS, obs)
    assert tiers == TIERS and src["mode"] == "static"


def test_refresh_stores_observations_and_failures(database, web):
    from backend.app.market import pipeline
    from backend.tests.support import page
    web.set("https://x.example/a", page(WELLS + PAD))
    web.set("https://x.example/b", status=403)
    web.set("https://x.example/c", page(PAD))
    cards = [{"card_key": f"t_{letter}", "issuer": "X", "card_name": f"Card {letter.upper()}", "tier": "no_fee",
              "marketing_url": f"https://x.example/{letter}", "terms_url": ""} for letter in "abc"]
    out = pipeline.run(delay=0, cards=cards)
    assert (out["ok"], out["partial"], out["failed"]) == (1, 0, 2)
    from sqlalchemy import select

    from backend.app.platform.db import all_rows, tx
    from backend.app.platform.schema import market_pricing
    with tx() as conn:
        latest = {row["card_key"]: row for row in all_rows(conn.execute(select(market_pricing)))}
    assert latest["t_a"]["purchase_apr_high"] == 28.99 and latest["t_a"]["evidence"]["purchase_apr"]
    assert "403" in latest["t_b"]["error"] and latest["t_c"]["status"] == "failed"
    assert mm.needs_refresh() is False and mm.is_refreshing() is False


def test_only_https_is_fetched():
    assert mm.fetch_page("http://example.com/")[1].startswith("refused")
    assert mm.fetch_page("file:///etc/passwd")[1].startswith("refused")


OFFER = ("Annual Membership Fee None. Purchase APR 19.99% to 29.99%. Earn 1.5% cash back on purchases. "
         "Penalty Fees Late Payment Up to $45 Returned Payment Up to $40 Overlimit None Other Fees")


def test_analysis_reports_its_benchmark_source_and_keeps_regulatory_findings():
    static = analyze(OFFER)
    assert static["benchmark_source"]["mode"] == "static"
    live_tiers, src = mm.build_live_tiers(
        TIERS, [_obs("A", "no_fee", 18.49, 27.99, 0, 1.5), _obs("B", "no_fee", 18.99, 28.99, 0, 2.0)])
    live = analyze(OFFER, tiers=live_tiers, benchmark_source=src)
    assert live["benchmark_source"]["mode"] == "live"
    assert live["comparables"][:2] == ["A", "B"]
    # compliance verdicts must not depend on market data
    def verdicts(r):
        return sorted((f["item"], f["status"]) for f in r["findings"]
                      if f["status"] in ("EXCEEDS_CAP", "NEAR_CAP", "AT_CAP", "UNVERIFIED"))
    assert verdicts(static) == verdicts(live)
