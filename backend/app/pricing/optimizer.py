"""
revenue_optimizer.py — reconstructed from docs/ARCHITECTURE.md

Deterministic: regex extraction, no model call.

Reconstructed to the spec in the July 2026 package's ARCHITECTURE.md because the
original module was not present in that archive (only the patch that bolts onto
it). Shapes match what revenue_optimizer_patch.py expects:
  extracted dict keys, finding dicts with
  {item, current_value, benchmark, regulatory_max, status, revenue_opportunity,
   recommendation}, and the status vocabulary
  GAP / BELOW_MARKET / AT_MARKET / ABOVE_MARKET / NEAR_CAP / AT_CAP / EXCEEDS_CAP.
"""

import re
import time
from typing import Optional

# Same pattern syntax as the standard `re`, with two things it lacks: a time limit on a search, and
# letting other requests run while a search is in progress. The patterns below are run over whole
# documents that people upload, and several of them take time that grows with the square of the
# document's length on text built for the purpose.
import regex

# How long reading the terms out of one document may take in total. A real disclosure takes
# a few milliseconds.
EXTRACTION_SECONDS = 3.0


class ExtractionTimeout(Exception):
    """The document could not be read within the time limit. Nothing was extracted."""


class _Reader:
    """Runs the patterns over one document against one shared deadline."""

    def __init__(self, text: str):
        self.text = text
        self.deadline = time.monotonic() + EXTRACTION_SECONDS

    def search(self, pattern: str, flags: int = 0):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise ExtractionTimeout()
        try:
            return regex.search(pattern, self.text, flags, timeout=left, concurrent=True)
        except TimeoutError:
            raise ExtractionTimeout() from None

# ─────────────────────────────────────────────────────────────────────────────
# Regulatory ceilings
# ─────────────────────────────────────────────────────────────────────────────

REGULATORY_MAXIMUMS = {
    "mla_mapr_cap": {
        "value": 36.0,
        "cite": "10 U.S.C. 987 / 32 CFR 232.4",
        "note": (
            "MAPR includes credit insurance premiums, fees for ancillary products, "
            "application fees, and participation fees — not just the nominal APR."
        ),
    },
    "card_act_late_fee_safe_harbor_first": {
        "value": 30.0,
        "cite": "12 CFR 1026.52(b)(1)(ii)(A)",
        "note": (
            "The CFPB's 2024 rule cutting this to $8 was vacated by the Fifth Circuit; "
            "the pre-vacatur safe harbors remain effective. Amounts are inflation-adjusted "
            "annually — verify against the current Reg Z supplement before relying on them."
        ),
    },
    "card_act_late_fee_safe_harbor_subsequent": {
        "value": 41.0,
        "cite": "12 CFR 1026.52(b)(1)(ii)(B)",
        "note": "Applies to a second violation of the same type within six billing cycles.",
    },
    "card_act_fee_cap_first_year": {
        "ratio": 0.25,
        "cite": "12 CFR 1026.52(a)",
        "note": "Total first-year fees may not exceed 25% of the initial credit limit.",
    },
    "grace_period_minimum_days": {
        "value": 21,
        "cite": "12 CFR 1026.5(b)(2)(ii)",
        "note": "Statement must be mailed at least 21 days before payment is due.",
    },
    "overlimit_opt_in_required": {
        "cite": "12 CFR 1026.56",
        "note": "No over-limit fee may be assessed without affirmative consumer opt-in.",
    },
    "two_cycle_billing_prohibited": {
        "cite": "CARD Act §102(b) / 12 CFR 1026.54",
        "note": "Interest may not be computed on balances from a prior billing cycle.",
    },
    "state_usury": {
        "cite": "Marquette Nat'l Bank v. First of Omaha (1978)",
        "note": (
            "A bank exports the rate of its home state; Utah (this issuer) has no general "
            "usury ceiling on open-end credit. Ceiling varies by charter and home state."
        ),
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# Term extraction
# ─────────────────────────────────────────────────────────────────────────────

def _f(m, group=1):
    if not m:
        return None
    try:
        return float(m.group(group).replace(",", ""))
    except (TypeError, ValueError):
        return None


TERM_PATTERNS = {
    "purchase_apr_low":  r"APR\)?\s*for\s*Purchases\s*([\d.]+)%\s*to",
    "purchase_apr_high": r"APR\)?\s*for\s*Purchases\s*[\d.]+%\s*to\s*([\d.]+)%",
    "bt_apr_low":        r"balance transfers will be\s*([\d.]+)%\s*to",
    "bt_apr_high":       r"balance transfers will be\s*[\d.]+%\s*to\s*([\d.]+)%",
    "cash_advance_apr":  r"APR for Cash Advances\s*([\d.]+)%",
    "minimum_interest_charge": r"minimum interest charge during any billing\s*\n?\s*cycle is \$([\d.]+)",
    "grace_period_days": r"due date is at least\s*(\d+)\s*days",
    "margin_low":        r"margin of\s*([\d.]+)%\s*to",
    "margin_high":       r"margin of\s*[\d.]+%\s*to\s*([\d.]+)%",
    "cash_advance_margin": r"margin of\s*([\d.]+)%\s*for cash advances",
    "cash_back_rate":    r"([\d.]+)%\s*cash back on net new retail",
    "signup_bonus":      r"\$(\d+)\s*cash back bonus",
    "signup_spend":      r"totaling at least \$([\d,]+)",
    "signup_window_days": r"within\s*(\d+)\s*days of the Account open date",
    "minimum_credit_line": r"minimum credit line of \$([\d,]+)",
    "foreign_transaction_fee": r"([\d.]+)%\s*of each transaction after conversion",
}

BOOLEAN_PATTERNS = {
    "penalty_apr_none":            r"Penalty APR\s*None",
    "overlimit_fee_none":          r"Overlimit\s*\n?\s*(?:\$?\d+[^\n]*\n\s*){0,3}None",
    "quasi_cash_addressed":        r"quasi[- ]cash|cash[- ]like transaction|wire transfer|money order|cashier'?s check",
    "rewards_forfeiture_addressed": r"account must be open|in good standing.*(?:earn|cash back)|forfeit",
    "two_cycle_billing":           r"two[- ]cycle|double[- ]cycle",
    "avg_daily_balance_incl_new":  r"average daily balance \(including new purchases\)",
    "intro_apr_present":           r"\b0%\s*(?:intro|introductory)|intro(?:ductory)? APR",
}


def extract_terms(text: str) -> dict:
    """Regex-extract pricing terms from offer/disclosure text. Raises ExtractionTimeout past the time limit."""
    out = {}
    doc = _Reader(text)

    for key, pat in TERM_PATTERNS.items():
        out[key] = _f(doc.search(pat, re.I))

    for key, pat in BOOLEAN_PATTERNS.items():
        out[key] = bool(doc.search(pat, re.I | re.S))

    # Annual membership fee — "None" or a dollar amount
    m = doc.search(r"Annual Membership Fee\s*(None|\$[\d,]+)", re.I)
    if m:
        out["annual_fee"] = 0.0 if m.group(1).lower() == "none" else _f(
            re.match(r"\$([\d,]+)", m.group(1))
        )
    else:
        out["annual_fee"] = None

    # Penalty APR
    out["penalty_apr"] = None if out.get("penalty_apr_none") else _f(
        doc.search(r"Penalty APR\s*([\d.]+)%", re.I)
    )

    # Transaction-fee block: labels precede values, so read the values in order.
    tx = doc.search(r"Transaction Fees(.{0,600}?)Penalty Fees", re.I | re.S)
    if tx:
        blk = tx.group(1)
        pcts = re.findall(r"(?:\$([\d.]+)\s*or\s*)?([\d.]+)%", blk)
        # (min_or_None, pct) in document order: balance transfer, cash advance, foreign
        labels = ["bt", "ca", "fx"]
        for i, (mn, pct) in enumerate(pcts[: len(labels)]):
            out[f"{labels[i]}_fee_pct"] = float(pct) if pct else None
            out[f"{labels[i]}_fee_min"] = float(mn) if mn else None
    out.setdefault("fx_fee_pct", out.get("foreign_transaction_fee"))

    # Penalty-fee block
    pf = doc.search(r"Penalty Fees(.{0,400}?)(?:Other Fees|$)", re.I | re.S)
    if pf:
        blk = pf.group(1)
        amounts = re.findall(r"\$(\d+)|(\bNone\b)", blk)
        vals = [0.0 if none else float(dollar) for dollar, none in amounts]
        for i, key in enumerate(["late_fee", "returned_payment_fee", "overlimit_fee"]):
            out[key] = vals[i] if i < len(vals) else None

    out["balance_method"] = (
        "average daily balance (including new purchases)"
        if out.get("avg_daily_balance_incl_new") else None
    )
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Tier classification
# ─────────────────────────────────────────────────────────────────────────────

TIERS = {
    "no_fee": {
        "annual_fee_range": (0, 0),
        "comparables": ["Chase Freedom Unlimited", "Citi Double Cash", "Wells Fargo Active Cash"],
        "cash_back_typical": (1.5, 2.0),
        "purchase_apr_typical": (19.99, 29.99),
    },
    "mid_fee": {
        "annual_fee_range": (1, 149),
        "comparables": ["Chase Sapphire Preferred ($95)", "Amex Green ($150)"],
        "cash_back_typical": (1.5, 3.0),
        "purchase_apr_typical": (20.99, 28.99),
    },
    "premium": {
        "annual_fee_range": (150, 499),
        "comparables": ["Capital One Venture X ($395)", "Amex Gold ($325)"],
        "cash_back_typical": (2.0, 4.0),
        "purchase_apr_typical": (20.99, 28.99),
    },
    "super_premium": {
        "annual_fee_range": (500, 10_000),
        "comparables": ["Chase Sapphire Reserve ($550)", "Amex Platinum ($695)"],
        "cash_back_typical": (3.0, 5.0),
        "purchase_apr_typical": (20.99, 28.99),
    },
}


def classify_card_tier(extracted: dict) -> str:
    fee = extracted.get("annual_fee")
    if fee is None:
        return "no_fee"
    for tier, spec in TIERS.items():
        lo, hi = spec["annual_fee_range"]
        if lo <= fee <= hi:
            return tier
    return "super_premium"


# ─────────────────────────────────────────────────────────────────────────────
# Opportunity analysis
# ─────────────────────────────────────────────────────────────────────────────

def _finding(item, current, benchmark, reg_max, status, opportunity, rec, delta=None):
    f = {
        "item": item,
        "current_value": current,
        "benchmark": benchmark,
        "regulatory_max": reg_max,
        "status": status,
        "revenue_opportunity": opportunity,
        "recommendation": rec,
    }
    if delta is not None:
        f["delta"] = delta
    return f


def analyze_revenue_opportunities(extracted: dict, tier: str, tiers: dict = None) -> list:
    """Emit findings comparing extracted terms to market and regulatory ceilings.

    `tiers` optionally replaces the static market table (same shape as TIERS),
    e.g. with live competitor data. Regulatory constants are never overridden.
    """
    F = []
    spec = (tiers or TIERS)[tier]
    sh_first = REGULATORY_MAXIMUMS["card_act_late_fee_safe_harbor_first"]["value"]
    sh_subsq = REGULATORY_MAXIMUMS["card_act_late_fee_safe_harbor_subsequent"]["value"]
    mapr = REGULATORY_MAXIMUMS["mla_mapr_cap"]["value"]

    # 1 — Late fee vs. CARD Act safe harbor
    lf = extracted.get("late_fee")
    if lf is not None:
        if lf > sh_subsq:
            F.append(_finding(
                "Late Payment Fee", f"${lf:,.0f}", f"${sh_first:,.0f} first / ${sh_subsq:,.0f} subsequent",
                f"${sh_subsq:,.0f} — {REGULATORY_MAXIMUMS['card_act_late_fee_safe_harbor_subsequent']['cite']}",
                "EXCEEDS_CAP", "NEGATIVE — REGULATORY VIOLATION. Do not mail.",
                f"Reduce to ${sh_first:,.0f} or justify under the cost-analysis alternative in 1026.52(b)(1)(i)."))
        elif lf < sh_first:
            F.append(_finding(
                "Late Payment Fee", f"${lf:,.0f} flat (no tiering)",
                f"${sh_first:,.0f} first violation, ${sh_subsq:,.0f} subsequent within six cycles",
                f"${sh_first:,.0f}/${sh_subsq:,.0f} safe harbor — 12 CFR 1026.52(b)(1)(ii)",
                "BELOW_MARKET",
                f"Flat ${lf:,.0f} leaves ${sh_first - lf:,.0f} on first violations and ${sh_subsq - lf:,.0f} "
                f"on repeat violations unclaimed against the safe harbor.",
                "Adopt the two-tier structure the safe harbor contemplates. Verify the current "
                "inflation-adjusted amounts in the Reg Z supplement before filing.",
                delta=sh_first - lf))
        else:
            F.append(_finding(
                "Late Payment Fee", f"${lf:,.0f}", f"${sh_first:,.0f}/${sh_subsq:,.0f}",
                "12 CFR 1026.52(b)(1)(ii)", "AT_CAP",
                "At the first-violation safe harbor.",
                "Consider tiering to the subsequent-violation harbor for repeat delinquency."))

    # 2 — Purchase APR ceiling vs. MLA MAPR
    hi = extracted.get("purchase_apr_high")
    if hi is not None:
        headroom = mapr - hi
        if hi >= mapr:
            F.append(_finding(
                "Purchase APR (upper bound)", f"{hi}%", f"{spec['purchase_apr_typical'][1]}% tier typical",
                f"{mapr}% MAPR — {REGULATORY_MAXIMUMS['mla_mapr_cap']['cite']}", "EXCEEDS_CAP",
                "NEGATIVE — breaches the MLA cap for covered borrowers.",
                "Cap covered-borrower pricing below 36% MAPR inclusive of all ancillary fees."))
        elif headroom < 6:
            F.append(_finding(
                "Purchase APR (upper bound)", f"{hi}% nominal",
                f"{spec['purchase_apr_typical'][0]}–{spec['purchase_apr_typical'][1]}% for {tier} "
                f"({', '.join(spec['comparables'][:2])})",
                f"{mapr}% MAPR — {REGULATORY_MAXIMUMS['mla_mapr_cap']['cite']}", "NEAR_CAP",
                f"Only {headroom:.2f}pp of nominal headroom to the MLA cap — and MAPR is broader than "
                f"the nominal APR, so the effective margin is thinner than it appears.",
                "Run a full MAPR calculation for covered borrowers including any credit insurance, "
                "ancillary product, application, and participation fees before any repricing. "
                f"{REGULATORY_MAXIMUMS['mla_mapr_cap']['note']}"))
        else:
            F.append(_finding(
                "Purchase APR (upper bound)", f"{hi}%",
                f"{spec['purchase_apr_typical'][1]}% tier typical", f"{mapr}% MAPR", "AT_MARKET",
                f"{headroom:.2f}pp of headroom to the MLA cap.", "No change indicated."))

    # 3 — Grace period
    gp = extracted.get("grace_period_days")
    if gp is not None:
        gmin = REGULATORY_MAXIMUMS["grace_period_minimum_days"]["value"]
        F.append(_finding(
            "Grace Period", f"{gp:.0f} days",
            f"{gmin}-day statutory minimum; 25 days is market standard",
            f"{gmin} days — {REGULATORY_MAXIMUMS['grace_period_minimum_days']['cite']}",
            "EXCEEDS_CAP" if gp < gmin else "AT_MARKET",
            "NEGATIVE — REGULATORY VIOLATION." if gp < gmin
            else "Compliant. Shortening below 21 days is not available as a lever.",
            f"Grace period must be at least {gmin} days." if gp < gmin
            else "No change indicated."))

    # 4 — Two-cycle billing
    F.append(_finding(
        "Billing Method",
        extracted.get("balance_method") or "Not stated",
        "Average daily balance including new purchases (standard)",
        REGULATORY_MAXIMUMS["two_cycle_billing_prohibited"]["cite"],
        "EXCEEDS_CAP" if extracted.get("two_cycle_billing") else "AT_MARKET",
        "NEGATIVE — two-cycle billing is prohibited." if extracted.get("two_cycle_billing")
        else "Compliant billing method.",
        "Remove two-cycle billing." if extracted.get("two_cycle_billing") else "No change indicated."))

    # 5 — Over-limit fee / opt-in
    olf = extracted.get("overlimit_fee")
    if olf is not None:
        F.append(_finding(
            "Over-Limit Fee", "None" if olf == 0 else f"${olf:,.0f}",
            "Most issuers do not charge one post-CARD Act",
            REGULATORY_MAXIMUMS["overlimit_opt_in_required"]["cite"],
            "AT_MARKET" if olf == 0 else "ABOVE_MARKET",
            "No fee charged — avoids the 1026.56 opt-in regime entirely." if olf == 0
            else "Requires affirmative opt-in; low take-rate makes this a poor lever.",
            "No change indicated. Introducing one would require an opt-in flow with low expected uptake."))

    # 6 — Cash advance fee
    if extracted.get("ca_fee_pct") is not None:
        pct, mn = extracted["ca_fee_pct"], extracted.get("ca_fee_min")
        F.append(_finding(
            "Cash Advance Fee", f"{pct}% (min ${mn:,.0f})" if mn else f"{pct}%",
            "5% or $10 minimum is the prevailing market structure",
            "No federal cap — disclosure required",
            "BELOW_MARKET" if pct < 5 else "AT_MARKET",
            f"{5 - pct:.0f}pp below the 5% market rate." if pct < 5 else "At market.",
            "Move to 5% with a $10 floor; both are within prevailing practice."
            if pct < 5 else "No change indicated.",
            delta=(5 - pct) if pct < 5 else None))

    # 7 — Balance transfer fee
    if extracted.get("bt_fee_pct") is not None:
        pct, mn = extracted["bt_fee_pct"], extracted.get("bt_fee_min")
        F.append(_finding(
            "Balance Transfer Fee", f"{pct}% (min ${mn:,.0f})" if mn else f"{pct}%",
            "3% promotional / 5% standard",
            "No federal cap — disclosure required",
            "AT_MARKET" if 3 <= pct <= 5 else ("BELOW_MARKET" if pct < 3 else "ABOVE_MARKET"),
            "Within the standard band." if 3 <= pct <= 5 else "Outside the standard band.",
            "No change indicated." if 3 <= pct <= 5 else "Align to the 3–5% band."))

    # 8 — Foreign transaction fee
    fx = extracted.get("fx_fee_pct") or extracted.get("foreign_transaction_fee")
    if fx is not None:
        F.append(_finding(
            "Foreign Transaction Fee", f"{fx}%",
            "3% legacy standard; 0% increasingly common as an acquisition feature",
            "No federal cap — disclosure required",
            "ABOVE_MARKET" if fx > 3 else "AT_MARKET",
            f"{fx - 3:.0f}pp above the 3% legacy standard. Revenue-positive per transaction, but "
            f"a competitive liability against 0% rivals for travel-active segments."
            if fx > 3 else "At the legacy standard.",
            "Model the trade-off: FX fee revenue against attrition among travel-active cardholders. "
            "A 0% FX offer is a common acquisition lever in this tier."
            if fx > 3 else "No change indicated."))

    # 9 — Returned payment fee
    rpf = extracted.get("returned_payment_fee")
    if rpf is not None:
        F.append(_finding(
            "Returned Payment Fee", f"${rpf:,.0f}",
            f"${sh_first:,.0f} safe harbor applies to returned payments as well",
            f"${sh_first:,.0f} — 12 CFR 1026.52(b)(1)(ii)",
            "BELOW_MARKET" if rpf < sh_first else "AT_CAP",
            f"${sh_first - rpf:,.0f} below the safe harbor." if rpf < sh_first else "At the safe harbor.",
            "Align to the safe harbor amount." if rpf < sh_first else "No change indicated.",
            delta=(sh_first - rpf) if rpf < sh_first else None))

    # 10 — Minimum interest charge
    mic = extracted.get("minimum_interest_charge")
    if mic is not None:
        F.append(_finding(
            "Minimum Interest / Finance Charge", f"${mic:.2f}",
            "$1.00–$2.00 typical",
            "No federal cap — must be disclosed in the Schumer Box",
            "AT_MARKET" if mic >= 1 else "BELOW_MARKET",
            "At the low end of the typical band." if mic <= 1 else "Within band.",
            "A $2.00 floor is within prevailing practice but yields little on a revolving book.",
            delta=1.0 if mic < 2 else None))

    # 11 — Annual fee
    af = extracted.get("annual_fee")
    if af is not None:
        F.append(_finding(
            "Annual Fee", "None" if af == 0 else f"${af:,.0f}",
            f"{tier} tier: {', '.join(spec['comparables'][:2])}",
            "Counts toward the 25% first-year cap — 12 CFR 1026.52(a)",
            "GAP" if af == 0 else "AT_MARKET",
            "No annual fee is the tier-defining feature — introducing one changes the product, "
            "and on a $500 minimum line it consumes first-year cap headroom fast."
            if af == 0 else "Consistent with tier.",
            "Do not add an annual fee to a no-fee acquisition product. If tested, model it against "
            "the *lowest* initial credit line, not the average."))

    # 12 — Cash back rate
    cb = extracted.get("cash_back_rate")
    if cb is not None:
        lo, hi_cb = spec["cash_back_typical"]
        F.append(_finding(
            "Cash Back Rate", f"{cb}% flat",
            f"{lo}–{hi_cb}% for {tier} ({', '.join(spec['comparables'][:2])})",
            "No federal cap — terms must be disclosed",
            "AT_MARKET" if cb >= lo else "BELOW_MARKET",
            f"At the {lo}% floor for the tier; 2% flat is the competitive benchmark "
            f"(Citi Double Cash, Wells Fargo Active Cash)." if cb <= lo
            else "Competitive within tier.",
            "Rewards cost is a margin decision, not a revenue lever. Raising to 2% is a "
            "competitive response, not an optimization."))

    # 13 — Sign-up bonus economics
    sb, ss = extracted.get("signup_bonus"), extracted.get("signup_spend")
    if sb and ss:
        pct_of_spend = sb / ss * 100
        F.append(_finding(
            "Sign-Up Bonus", f"${sb:,.0f} on ${ss:,.0f} spend in "
                             f"{extracted.get('signup_window_days', 90):.0f} days",
            "$200 on $500–$1,500 is the no-fee tier norm",
            "No federal cap — conditions must be clearly disclosed",
            "AT_MARKET",
            f"Bonus equals {pct_of_spend:.1f}% of required spend — rich relative to the "
            f"{cb or 1.5}% ongoing earn, which is standard for acquisition.",
            "Hold. The spend threshold is the lever, not the bonus: raising it thins "
            "payout without weakening headline appeal."))

    # 14 — Penalty APR
    F.append(_finding(
        "Penalty APR", "None",
        "Increasingly abandoned; ~50% of issuers no longer use one",
        "45-day advance notice required — 12 CFR 1026.9(g)",
        "GAP",
        "No penalty APR. Reintroducing one is a theoretical lever but carries "
        "1026.9(g) notice mechanics, re-evaluation obligations under 1026.59, and "
        "meaningful attrition and reputational cost.",
        "Not recommended. The industry has moved away from penalty pricing; the "
        "operational and examination burden outweighs the yield."))

    # 15 — Variable margin
    mh = extracted.get("margin_high")
    if mh is not None:
        F.append(_finding(
            "Variable Margin (upper)", f"Prime + {mh}%",
            "Prime + 20–24% at the upper end for near-prime no-fee products",
            f"Constrained by the {mapr}% MLA MAPR at the resulting APR",
            "AT_MARKET",
            "At the top of the prevailing band. Because this is the largest driver of "
            "yield on revolving balances, small changes here dominate every fee lever — "
            "but it is also what pushes the ceiling APR toward the MLA cap.",
            "Any margin increase must be modelled jointly with the MLA MAPR check, not "
            "independently of it."))

    # 16 — Cash advance APR
    ca = extracted.get("cash_advance_apr")
    if ca is not None:
        F.append(_finding(
            "Cash Advance APR", f"{ca}%",
            "Typically set at or near the ceiling purchase APR",
            f"{mapr}% MAPR", "AT_MARKET",
            f"{mapr - ca:.2f}pp below the MLA cap. Note this is a single rate while purchase "
            f"APR is a range — confirm it is genuinely creditworthiness-invariant.",
            "Verify the single-rate disclosure is accurate against the stated Prime + "
            f"{extracted.get('cash_advance_margin', 'n/a')}% margin; if it varies by tier it must "
            "be disclosed as a range under 12 CFR 1026.60(b)(1)."))

    # 17 — Quasi-cash (patched rationale supplied by revenue_optimizer_patch)
    if not extracted.get("quasi_cash_addressed"):
        F.append(None)  # placeholder; runner substitutes QUASI_CASH_FINDING

    return F


# ─────────────────────────────────────────────────────────────────────────────
# 1. CARD Act first-year fee cap — 12 CFR 1026.52(a)
# ─────────────────────────────────────────────────────────────────────────────

# Fees counted toward the 25% cap. Penalty fees are excluded by 1026.52(a)(2):
# late payment, returned payment, and over-limit fees do not count.
FIRST_YEAR_COUNTED_FEES = (
    "annual_fee",
    "application_fee",
    "participation_fee",
    "setup_fee",
    "program_fee",
    "monthly_maintenance_fee",
    "authorized_user_fee",
)

FIRST_YEAR_EXCLUDED_FEES = (
    "late_fee",
    "returned_payment_fee",
    "overlimit_fee",
    "cash_advance_fee",       # transaction-based, not required to open/maintain
    "balance_transfer_fee",
    "foreign_transaction_fee",
)


def check_first_year_fee_cap(extracted: dict, credit_limit: Optional[float] = None) -> Optional[dict]:
    """
    Total fees a consumer must pay in the first year after account opening may
    not exceed 25% of the initial credit limit (12 CFR 1026.52(a)).

    Returns a finding dict in the module's existing shape, or None when the
    check cannot run or the product is within the cap with room to spare.

    `credit_limit` is the *initial* line. Extract it from the offer, or pass the
    lowest line in the assignment table — the cap binds against the smallest
    line offered, not the average.
    """
    if not credit_limit or credit_limit <= 0:
        return {
            "item": "First-Year Fee Cap (CARD Act)",
            "current_value": "Cannot evaluate — initial credit limit not found",
            "benchmark": "Total first-year fees at or below 25% of initial credit line",
            "regulatory_max": "12 CFR 1026.52(a) — 25% of initial credit limit",
            "status": "UNVERIFIED",
            "revenue_opportunity": (
                "BLOCKED — the cap cannot be tested without the initial credit line. "
                "Any fee increase is unsafe to recommend until it is."
            ),
            "recommendation": (
                "Supply the lowest initial credit line in the assignment table. The cap "
                "binds against the smallest line offered, so a fee structure that clears "
                "on a $2,000 line can still breach on a $500 line."
            ),
            "annual_impact_usd": 0,
        }

    charged = 0.0
    components = []
    for key in FIRST_YEAR_COUNTED_FEES:
        val = extracted.get(key)
        if val:
            try:
                amount = float(val)
            except (TypeError, ValueError):
                continue
            # monthly fees bill twelve times in the first year
            if "monthly" in key:
                amount *= 12
            charged += amount
            components.append(f"{key.replace('_', ' ')} ${amount:,.0f}")

    cap = credit_limit * 0.25
    headroom = cap - charged

    if charged == 0:
        return None  # no qualifying fees, cap is not in play

    breakdown = " + ".join(components)

    if charged > cap:
        overage = charged - cap
        return {
            "item": "First-Year Fee Cap (CARD Act)",
            "current_value": f"${charged:,.0f} in year one ({breakdown}) on a ${credit_limit:,.0f} line",
            "benchmark": f"${cap:,.0f} maximum (25% of ${credit_limit:,.0f})",
            "regulatory_max": "12 CFR 1026.52(a) — 25% of initial credit limit",
            "status": "EXCEEDS_CAP",
            "revenue_opportunity": "NEGATIVE — REGULATORY VIOLATION. Do not mail.",
            "recommendation": (
                f"URGENT: first-year fees exceed the cap by ${overage:,.0f}. Either reduce "
                f"qualifying fees to ${cap:,.0f} or below, or raise the initial credit line to "
                f"${charged / 0.25:,.0f}. Penalty fees (late, returned payment, over-limit) are "
                f"excluded from this calculation under 1026.52(a)(2) and cannot be used to "
                f"create headroom."
            ),
            "annual_impact_usd": 0,
        }

    if headroom < cap * 0.15:  # inside 15% of the ceiling
        return {
            "item": "First-Year Fee Cap (CARD Act)",
            "current_value": f"${charged:,.0f} of ${cap:,.0f} available ({breakdown})",
            "benchmark": f"${cap:,.0f} maximum (25% of ${credit_limit:,.0f})",
            "regulatory_max": "12 CFR 1026.52(a) — 25% of initial credit limit",
            "status": "NEAR_CAP",
            "revenue_opportunity": (
                f"CONSTRAINED — only ${headroom:,.0f} of fee headroom remains in year one. "
                f"Any annual, participation, or monthly fee increase must be tested against "
                f"this ceiling before it is proposed."
            ),
            "recommendation": (
                "Model any new recurring fee against the lowest initial line in the assignment "
                "table, not the average. Consider whether the fee can begin in month 13, which "
                "falls outside the first-year cap."
            ),
            "annual_impact_usd": 0,
        }

    return None


# ─────────────────────────────────────────────────────────────────────────────
# 2. Portfolio-sized opportunity quantification
# ─────────────────────────────────────────────────────────────────────────────

# Per-account annual incidence assumptions. Override per portfolio — these are
# conservative industry mid-points, not your book.
INCIDENCE = {
    "Late Payment Fee":             0.15,   # accounts incurring >=1 late fee/yr
    "Returned Payment Fee":         0.03,
    "Cash Advance Fee":             0.06,
    "Balance Transfer Fee":         0.08,
    "Foreign Transaction Fee":      0.12,
    "Minimum Interest / Finance Charge": 0.04,
    "Annual Fee":                   1.00,
    "Variable Margin (upper)":      0.45,   # share of accounts revolving
    "Purchase APR (upper bound)":   0.45,
}

# Average transaction size used to convert a percentage-point change to dollars.
AVG_TICKET = {
    "Cash Advance Fee":        500.0,
    "Balance Transfer Fee":  2_500.0,
    "Foreign Transaction Fee": 1_200.0,   # annual foreign spend per affected account
    "Variable Margin (upper)": 3_000.0,   # average revolving balance
    "Purchase APR (upper bound)": 3_000.0,
}


def size_opportunity(finding: dict, accounts: int = 100_000) -> dict:
    """
    Attach `annual_impact_usd` to a finding so opportunities can be ranked by
    what they are actually worth rather than by the order they were evaluated.

    Leaves any finding that already carries a non-zero impact untouched, and
    never assigns impact to a violation — a breach is remediation, not revenue.
    """
    item = finding.get("item", "")
    status = finding.get("status", "")

    if finding.get("annual_impact_usd"):
        return finding
    if status in ("EXCEEDS_CAP", "NEAR_CAP", "UNVERIFIED"):
        finding["annual_impact_usd"] = 0
        return finding
    if status not in ("BELOW_MARKET", "GAP"):
        finding["annual_impact_usd"] = 0
        return finding

    delta = finding.get("delta")  # set by the caller: $ per incident or pp of rate
    if delta is None:
        finding["annual_impact_usd"] = 0
        finding["impact_note"] = "Not quantified — supply `delta` to size this lever."
        return finding

    rate = INCIDENCE.get(item, 0.0)
    ticket = AVG_TICKET.get(item)

    if ticket:                                   # delta expressed in percentage points
        per_account = ticket * (float(delta) / 100.0)
    else:                                        # delta expressed in dollars per incident
        per_account = float(delta)

    impact = per_account * rate * accounts
    finding["annual_impact_usd"] = round(impact)
    finding["impact_note"] = (
        f"~${impact:,.0f}/yr across {accounts:,} accounts "
        f"(assumes {rate:.0%} incidence). Verify incidence against your own book."
    )
    return finding


def _finding_sort_key(finding: dict):
    """Violations first, then by annual dollars descending."""
    severity = {"EXCEEDS_CAP": 0, "NEAR_CAP": 1, "UNVERIFIED": 2}.get(finding.get("status"), 3)
    return (severity, -(finding.get("annual_impact_usd") or 0))


# ─────────────────────────────────────────────────────────────────────────────
# 3. Quasi-cash finding — same recommendation, defensible rationale
# ─────────────────────────────────────────────────────────────────────────────

QUASI_CASH_FINDING = {
    "item": "Quasi-Cash / Cash-Like Transactions",
    "current_value": "Not explicitly addressed in this document",
    "benchmark": (
        "Industry standard: wire transfers, money orders, travelers checks, lottery, "
        "gambling/casino, P2P cash-out transfers, and cryptocurrency purchases treated "
        "as cash advances (cash advance APR, cash advance fee, no grace period)"
    ),
    "regulatory_max": "No federal cap — disclosure required in the Cardmember Agreement",
    "status": "GAP",
    "revenue_opportunity": (
        "HIGH — these transactions convert credit into cash or cash equivalents, so they "
        "carry the loss profile of a cash advance rather than a retail purchase: no "
        "merchant recourse, no chargeback recovery, immediate liquidity to the cardholder, "
        "and materially higher first-payment-default rates. Pricing them as retail "
        "purchases means the retail book subsidises them. Classifying them as cash "
        "advances aligns price to the risk being taken."
    ),
    "recommendation": (
        "Add an explicit Quasi-Cash / Cash-Like transaction section to the Cardmember "
        "Agreement and reference it from the Schumer Box. Typical categories: (1) money "
        "orders, wire transfers, cashier's checks, travelers checks; (2) lottery tickets "
        "and gambling; (3) cryptocurrency purchases; (4) P2P cash-out transfers; "
        "(5) overdraft protection transfers. Disclose plainly, at the point of the fee "
        "schedule, that the cash advance APR applies and no grace period is available — "
        "a customer who understands the cost before transacting is both the compliant "
        "outcome and the one that survives an exam. Maintain the MCC list operationally "
        "and review it as new payment types appear."
    ),
    "risk": (
        "Do not justify this change on customers being unaware of the cost. Revenue that "
        "depends on a consumer's lack of understanding of material costs is the abusive "
        "prong at 12 U.S.C. 5531(d)(2)(A), and the internal rationale is discoverable. "
        "The economics of the transaction are sufficient justification on their own."
    ),
    "annual_impact_usd": 0,   # set via size_opportunity() once volume is known
}


# ─────────────────────────────────────────────────────────────────────────────
# Public entry point — full deterministic pipeline (no model call)
# ─────────────────────────────────────────────────────────────────────────────

STATIC_BENCHMARK_SOURCE = {
    "mode": "static",
    "as_of": None,
    "note": "Market benchmarks come from the static table built into the engine.",
}


def analyze(text: str, accounts: int = 100_000, tiers: dict = None,
            benchmark_source: dict = None) -> dict:
    """Run the complete deterministic revenue/compliance pricing analysis.

    Regex extraction + fixed regulatory constants + arithmetic. No model is
    involved in any finding, citation, or number. Returns a structured dict.

    `tiers` optionally supplies the market benchmark table (same shape as
    TIERS) and `benchmark_source` describes where it came from; both default
    to the static table so the engine runs fully offline.
    """
    market = tiers or TIERS
    extracted = extract_terms(text)
    tier = classify_card_tier(extracted)
    findings = analyze_revenue_opportunities(extracted, tier, market)

    # substitute the defensible quasi-cash finding for the placeholder
    findings = [QUASI_CASH_FINDING if f is None else f for f in findings]

    # wire the otherwise-dead first-year fee cap constant up as a real check
    credit_limit = extracted.get("minimum_credit_line")
    cap = check_first_year_fee_cap(extracted, credit_limit=credit_limit)
    if cap:
        findings.insert(0, cap)  # violations lead

    findings = [size_opportunity(f, accounts) for f in findings]
    findings.sort(key=_finding_sort_key)

    violations = [f for f in findings if f["status"] == "EXCEEDS_CAP"]
    constrained = [f for f in findings if f["status"] in ("NEAR_CAP", "UNVERIFIED")]
    total_upside = sum(f.get("annual_impact_usd") or 0 for f in findings)

    return {
        "engine": "deterministic",
        "tier": tier,
        "comparables": market[tier]["comparables"],
        "benchmark_source": benchmark_source or STATIC_BENCHMARK_SOURCE,
        "accounts_assumed": accounts,
        "initial_credit_line": credit_limit,
        "extracted_terms": {k: v for k, v in sorted(extracted.items())
                            if isinstance(v, (int, float, str, bool)) or v is None},
        "summary": {
            "findings": len(findings),
            "violations": len(violations),
            "constrained": len(constrained),
            "quantified_upside_usd": total_upside,
        },
        "findings": findings,
        "disclaimer": (
            "Deterministic analysis: regex extraction and fixed regulatory constants, "
            "no model call. Decision-support for qualified compliance staff, not legal "
            "advice; every finding requires human sign-off. Safe-harbor and MAPR amounts "
            "are inflation-adjusted \u2014 verify against the current Reg Z supplement before "
            "relying on them."
        ),
    }
