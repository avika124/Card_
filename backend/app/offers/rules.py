"""The checks an offer must pass, and the offer's own shape.

Every limit, verdict and figure here comes from fixed rules: no model is involved. The
legal amounts are the same constants the pricing check uses, so the two always agree.

A check is one of:
  pass     the rule is met
  fail     the rule is broken: the offer cannot be sent for review
  confirm  the engine cannot verify this; a person must
"""
import re
from typing import Optional

from backend.app.pricing.optimizer import REGULATORY_MAXIMUMS

RULES_VERSION = "2026.1"

LATE_FIRST = REGULATORY_MAXIMUMS["card_act_late_fee_safe_harbor_first"]["value"]
LATE_REPEAT = REGULATORY_MAXIMUMS["card_act_late_fee_safe_harbor_subsequent"]["value"]
MAPR_CAP = REGULATORY_MAXIMUMS["mla_mapr_cap"]["value"]
MAPR_CITE = REGULATORY_MAXIMUMS["mla_mapr_cap"]["cite"]
GRACE_MIN = REGULATORY_MAXIMUMS["grace_period_minimum_days"]["value"]
FIRST_YEAR_RATIO = REGULATORY_MAXIMUMS["card_act_fee_cap_first_year"]["ratio"]
INTRO_MIN_MONTHS = 6
PENALTY_CITE = "12 CFR 1026.52(b)(1)(ii)"
UDAAP = "12 U.S.C. 5531, 5536"

TIERS = {"no_fee": "No annual fee", "mid_fee": "Annual fee under $150", "premium": "Annual fee $150 to $499",
         "super_premium": "Annual fee $500 or more"}
CARD_TYPES = {"cash_back": "Cash back", "points": "Points", "none": "No rewards"}

# key -> (label, unit, lowest, highest, industry term, the legal limit in words, its citation)
PRICING_FIELDS = {
    "purchase_apr_low": ("Purchase APR, lowest", "percent", 0.01, 99.0, "purchase_apr_low",
                         f"Under {MAPR_CAP:g}% for covered servicemembers", MAPR_CITE),
    "purchase_apr_high": ("Purchase APR, highest", "percent", 0.01, 99.0, "purchase_apr_high",
                          f"Under {MAPR_CAP:g}% for covered servicemembers", MAPR_CITE),
    "bt_apr_low": ("Balance transfer APR, lowest", "percent", 0.01, 99.0, "bt_apr_low", "", ""),
    "bt_apr_high": ("Balance transfer APR, highest", "percent", 0.01, 99.0, "bt_apr_high", "", ""),
    "cash_advance_apr": ("Cash advance APR", "percent", 0.01, 99.0, "cash_advance_apr", "", ""),
    "penalty_apr": ("Penalty APR", "percent", 0.0, 99.0, "penalty_apr", "Leave at 0 for none", ""),
    "grace_days": ("Days to pay without interest", "days", 1, 60, "grace_days",
                   f"At least {GRACE_MIN} days", REGULATORY_MAXIMUMS["grace_period_minimum_days"]["cite"]),
    "min_interest_charge": ("Minimum interest charge", "usd", 0.0, 10.0, "min_interest_charge", "", ""),
    "annual_fee": ("Annual fee", "usd", 0.0, 5000.0, "annual_fee",
                   f"With other first-year fees, at most {FIRST_YEAR_RATIO:.0%} of the credit line",
                   REGULATORY_MAXIMUMS["card_act_fee_cap_first_year"]["cite"]),
    "min_credit_line": ("Smallest credit line offered", "usd", 100.0, 1_000_000.0, "", "", ""),
    "bt_fee_pct": ("Balance transfer fee", "percent", 0.0, 10.0, "bt_fee_pct", "", ""),
    "bt_fee_min": ("Balance transfer fee, minimum", "usd", 0.0, 50.0, "bt_fee_min", "", ""),
    "cash_advance_fee_pct": ("Cash advance fee", "percent", 0.0, 10.0, "cash_advance_fee_pct", "", ""),
    "cash_advance_fee_min": ("Cash advance fee, minimum", "usd", 0.0, 50.0, "cash_advance_fee_min", "", ""),
    "foreign_fee_pct": ("Foreign transaction fee", "percent", 0.0, 5.0, "foreign_fee_pct", "", ""),
    "late_fee_max": ("Late payment fee, up to", "usd", 0.0, 1000.0, "late_fee_max",
                     f"${LATE_REPEAT:g} at most; ${LATE_FIRST:g} for a first late payment", PENALTY_CITE),
    "returned_payment_fee_max": ("Returned payment fee, up to", "usd", 0.0, 1000.0, "returned_payment_fee_max",
                                 f"${LATE_REPEAT:g} at most; ${LATE_FIRST:g} for a first returned payment",
                                 PENALTY_CITE),
}
FEATURE_FIELDS = {
    "intro_purchase.apr": ("Introductory APR on purchases", "percent", 0.0, 99.0, "intro_purchase_apr", "", ""),
    "intro_purchase.months": ("Months it lasts", "months", 1, 60, "intro_purchase_months",
                              f"At least {INTRO_MIN_MONTHS} months", "12 CFR 1026.55(b)(1)"),
    "intro_bt.apr": ("Introductory APR on balance transfers", "percent", 0.0, 99.0, "intro_bt_apr", "", ""),
    "intro_bt.months": ("Months it lasts", "months", 1, 60, "intro_bt_months",
                        f"At least {INTRO_MIN_MONTHS} months", "12 CFR 1026.55(b)(1)"),
    "rewards.rate": ("Rewards on every purchase", "rate", 0.0, 10.0, "base_rewards_rate", "", ""),
    "rewards.bonus_amount": ("Welcome bonus", "amount", 0.0, 1_000_000.0, "", "Leave at 0 for none", ""),
    "rewards.bonus_spend": ("Spend needed for the bonus", "usd", 1.0, 1_000_000.0, "", "", ""),
    "rewards.bonus_days": ("Days to reach that spend", "days", 1, 730, "", "", ""),
}

# Used until issuers' pages have been read, and for anything they do not publish.
FALLBACK = {
    "purchase_apr_low": 19.99, "purchase_apr_high": 28.99, "bt_apr_low": 19.99, "bt_apr_high": 28.99,
    "cash_advance_apr": 29.99, "penalty_apr": 0.0, "grace_days": 25, "min_interest_charge": 0.0,
    "bt_fee_pct": 5.0, "bt_fee_min": 5.0, "cash_advance_fee_pct": 5.0, "cash_advance_fee_min": 10.0,
    "foreign_fee_pct": 3.0, "late_fee_max": LATE_FIRST, "returned_payment_fee_max": LATE_FIRST,
}
TIER_FALLBACK = {"no_fee": (0.0, 500.0), "mid_fee": (95.0, 2000.0), "premium": (395.0, 5000.0),
                 "super_premium": (695.0, 10000.0)}       # annual fee, smallest credit line


def blank(tier: str = "no_fee", card_type: str = "cash_back", name: str = "", issuer: str = "") -> dict:
    """A new offer with the fallback pricing for its tier."""
    fee, line = TIER_FALLBACK.get(tier, TIER_FALLBACK["no_fee"])
    return {
        "product": {"name": name, "issuer": issuer, "card_type": card_type, "tier": tier, "prescreened": False},
        "pricing": dict(FALLBACK, annual_fee=fee, min_credit_line=line),
        "features": {
            "intro_purchase": {"enabled": False, "apr": 0.0, "months": 12},
            "intro_bt": {"enabled": False, "apr": 0.0, "months": 12},
            "rewards": {"rate": 1.5 if card_type != "none" else 0.0, "bonus_amount": 0.0, "bonus_spend": 500.0,
                        "bonus_days": 90},
        },
        "wording": {},
        "copy": {"headline": "", "opening": "", "ai_drafted": False},
    }


def _number(value) -> Optional[float]:
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) < 1e12 else None       # not NaN, not absurd


def _text(value, limit: int) -> str:
    return re.sub(r"[ \t]+", " ", str(value or "")).strip()[:limit]


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def clean(raw: dict) -> dict:
    """The offer in its fixed shape. Unknown keys are dropped; a value that is not a number becomes empty."""
    raw = _dict(raw)
    product, pricing = _dict(raw.get("product")), _dict(raw.get("pricing"))
    features, copy = _dict(raw.get("features")), _dict(raw.get("copy"))
    tier = product.get("tier") if product.get("tier") in TIERS else "no_fee"
    card_type = product.get("card_type") if product.get("card_type") in CARD_TYPES else "cash_back"
    offer = blank(tier, card_type)
    offer["product"].update(name=_text(product.get("name"), 120), issuer=_text(product.get("issuer"), 120),
                            prescreened=bool(product.get("prescreened")))
    for key in PRICING_FIELDS:
        offer["pricing"][key] = _number(pricing.get(key))
    for group in ("intro_purchase", "intro_bt"):
        given = _dict(features.get(group))
        offer["features"][group] = {"enabled": bool(given.get("enabled")), "apr": _number(given.get("apr")),
                                    "months": _number(given.get("months"))}
    rewards = _dict(features.get("rewards"))
    offer["features"]["rewards"] = {name: _number(rewards.get(name))
                                    for name in ("rate", "bonus_amount", "bonus_spend", "bonus_days")}
    if card_type == "none":
        offer["features"]["rewards"].update(rate=0.0, bonus_amount=0.0)
    offer["wording"] = {str(key)[:64]: str(value)[:80] for key, value in list(_dict(raw.get("wording")).items())[:64]
                        if isinstance(value, str)}
    offer["copy"] = {"headline": _text(copy.get("headline"), 160), "opening": _text(copy.get("opening"), 900),
                     "ai_drafted": bool(copy.get("ai_drafted"))}
    return offer


# ── Figures as they are written ──────────────────────────────────────────────

def pct(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".") + "%"


def usd(value: float) -> str:
    return f"${value:,.0f}" if float(value).is_integer() else f"${value:,.2f}"


def whole(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}".rstrip("0").rstrip(".")


def _range(low, high) -> Optional[str]:
    if low is None or high is None:
        return None
    return pct(low) if low == high else f"{pct(low)} to {pct(high)}, based on your creditworthiness"


def variables(offer: dict) -> dict:
    """Every figure a block can use, written out. A figure that has not been entered is absent."""
    pricing, features = offer["pricing"], offer["features"]
    rewards, card_type = features["rewards"], offer["product"]["card_type"]
    out = {
        "purchase_apr": _range(pricing["purchase_apr_low"], pricing["purchase_apr_high"]),
        "bt_apr": _range(pricing["bt_apr_low"], pricing["bt_apr_high"]),
        "after_intro": "Penalty APR" if (pricing["penalty_apr"] or 0) > 0 else "standard APR",
    }
    for name, key, write in (
        ("cash_apr", "cash_advance_apr", pct), ("penalty_apr", "penalty_apr", pct), ("grace_days", "grace_days", whole),
        ("min_interest", "min_interest_charge", lambda v: f"${v:,.2f}"), ("annual_fee", "annual_fee", usd),
        ("bt_fee_pct", "bt_fee_pct", pct), ("bt_fee_min", "bt_fee_min", usd), ("ca_fee_pct", "cash_advance_fee_pct", pct),
        ("ca_fee_min", "cash_advance_fee_min", usd), ("foreign_fee_pct", "foreign_fee_pct", pct),
        ("late_fee", "late_fee_max", usd), ("returned_fee", "returned_payment_fee_max", usd),
    ):
        out[name] = write(pricing[key]) if pricing[key] is not None else None
    for group, prefix in (("intro_purchase", "intro"), ("intro_bt", "intro_bt")):
        item = features[group]
        out[f"{prefix}_apr"] = pct(item["apr"]) if item["apr"] is not None else None
        out[f"{prefix}_months"] = whole(item["months"]) if item["months"] is not None else None
    rate, bonus = rewards["rate"], rewards["bonus_amount"]
    out["reward_rate"] = pct(rate) if rate else None
    out["reward_points"] = (f"{whole(rate)} point" + ("" if rate == 1 else "s")) if rate else None
    out["bonus"] = (None if not bonus else f"a {usd(bonus)} cash back bonus" if card_type == "cash_back"
                    else f"{whole(bonus)} bonus points")
    out["bonus_spend"] = usd(rewards["bonus_spend"]) if rewards["bonus_spend"] is not None else None
    out["bonus_days"] = whole(rewards["bonus_days"]) if rewards["bonus_days"] is not None else None
    return {name: value for name, value in out.items() if value is not None}


# ── Checks ───────────────────────────────────────────────────────────────────

GROUPS = [("limits", "Pricing limits"), ("disclosures", "Required disclosures"), ("wording", "Marketing wording"),
          ("confirm", "For a person to confirm")]


def _check(key, group, label, status, detail, citation="", fields=()):
    return {"key": key, "group": group, "label": label, "status": status, "detail": detail,
            "citation": citation, "fields": list(fields)}


def _field_value(offer: dict, path: str):
    if "." in path:
        group, name = path.split(".")
        return offer["features"][group][name]
    return offer["pricing"][path]


def _entered(offer: dict) -> list:
    """Every figure the offer needs must be entered and within the range the form accepts."""
    problems = []
    features, has_rewards = offer["features"], offer["product"]["card_type"] != "none"
    needed = dict(PRICING_FIELDS)
    for group in ("intro_purchase", "intro_bt"):
        if features[group]["enabled"]:
            needed.update({key: spec for key, spec in FEATURE_FIELDS.items() if key.startswith(group + ".")})
    if has_rewards:
        needed["rewards.rate"] = FEATURE_FIELDS["rewards.rate"]
        needed["rewards.bonus_amount"] = FEATURE_FIELDS["rewards.bonus_amount"]
        if (features["rewards"]["bonus_amount"] or 0) > 0:
            needed["rewards.bonus_spend"] = FEATURE_FIELDS["rewards.bonus_spend"]
            needed["rewards.bonus_days"] = FEATURE_FIELDS["rewards.bonus_days"]
    for path, (label, _unit, low, high, *_rest) in needed.items():
        value = _field_value(offer, path)
        if value is None:
            problems.append(_check(f"entered:{path}", "limits", label, "fail", "Enter a figure.", fields=[path]))
        elif not low <= value <= high:
            problems.append(_check(f"entered:{path}", "limits", label, "fail",
                                   f"Enter a figure between {whole(low)} and {whole(high)}.", fields=[path]))
        elif path in ("grace_days", "intro_purchase.months", "intro_bt.months", "rewards.bonus_days") \
                and not float(value).is_integer():
            problems.append(_check(f"entered:{path}", "limits", label, "fail", "Enter a whole number.", fields=[path]))
    if not offer["product"]["name"]:
        problems.append(_check("entered:name", "limits", "Card name", "fail", "Give the card a name.", fields=["name"]))
    if not offer["product"]["issuer"]:
        problems.append(_check("entered:issuer", "limits", "Issuer", "fail", "Enter the issuer's name.", fields=["issuer"]))
    return problems


def _penalty_fee(key, label, field, value):
    if not value:
        return _check(key, "limits", label, "pass", "No fee is charged.", PENALTY_CITE, [field])
    if value > LATE_REPEAT:
        return _check(key, "limits", label, "fail",
                      f"{usd(value)} is over the {usd(LATE_REPEAT)} limit. Lower it to {usd(LATE_REPEAT)} or less.",
                      PENALTY_CITE, [field])
    if value > LATE_FIRST:
        return _check(key, "limits", label, "pass",
                      f"Up to {usd(value)} is within the {usd(LATE_REPEAT)} limit for a repeat within six billing "
                      f"cycles. A first one may not be charged more than {usd(LATE_FIRST)}.", PENALTY_CITE, [field])
    return _check(key, "limits", label, "pass", f"{usd(value)} is within the {usd(LATE_FIRST)} limit.", PENALTY_CITE, [field])


def _limits(offer: dict) -> list:
    pricing, features, out = offer["pricing"], offer["features"], []
    for key, label, low, high in (("purchase", "Purchase APR range", "purchase_apr_low", "purchase_apr_high"),
                                  ("bt", "Balance transfer APR range", "bt_apr_low", "bt_apr_high")):
        a, b = pricing[low], pricing[high]
        if a is not None and b is not None and a > b:
            out.append(_check(f"range:{key}", "limits", label, "fail",
                              f"The lowest rate ({pct(a)}) is above the highest ({pct(b)}).", fields=[low, high]))

    rates = {name: pricing[name] for name in ("purchase_apr_high", "bt_apr_high", "cash_advance_apr", "penalty_apr")
             if pricing[name]}
    if rates:
        field, top = max(rates.items(), key=lambda item: item[1])
        label = "Military Lending Act rate cap"
        if top >= MAPR_CAP:
            out.append(_check("mla", "limits", label, "fail",
                              f"{pct(top)} reaches the {pct(MAPR_CAP)} cap that applies to covered servicemembers and "
                              f"their dependants. Lower it below {pct(MAPR_CAP)}.", MAPR_CITE, [field]))
        elif MAPR_CAP - top < 6:
            out.append(_check("mla", "limits", label, "confirm",
                              f"The highest rate, {pct(top)}, is within 6 points of the {pct(MAPR_CAP)} cap. The cap "
                              f"counts some fees as well as interest, so run the full calculation for covered "
                              f"borrowers.", MAPR_CITE, [field]))
        else:
            out.append(_check("mla", "limits", label, "pass",
                              f"The highest rate, {pct(top)}, is {MAPR_CAP - top:.2f} points under the {pct(MAPR_CAP)} cap.",
                              MAPR_CITE, [field]))

    out.append(_penalty_fee("late_fee", "Late payment fee", "late_fee_max", pricing["late_fee_max"]))
    out.append(_penalty_fee("returned_fee", "Returned payment fee", "returned_payment_fee_max",
                            pricing["returned_payment_fee_max"]))
    out.append(_check("overlimit", "limits", "Over-the-limit fee", "pass",
                      "The template charges none, so no customer opt-in is needed.",
                      REGULATORY_MAXIMUMS["overlimit_opt_in_required"]["cite"]))

    grace = pricing["grace_days"]
    if grace is not None:
        cite = REGULATORY_MAXIMUMS["grace_period_minimum_days"]["cite"]
        out.append(_check("grace", "limits", "Time to pay", "pass" if grace >= GRACE_MIN else "fail",
                          f"{whole(grace)} days meets the {GRACE_MIN}-day minimum." if grace >= GRACE_MIN
                          else f"{whole(grace)} days is under the {GRACE_MIN}-day minimum. Raise it to {GRACE_MIN} or more.",
                          cite, ["grace_days"]))

    fee, line = pricing["annual_fee"], pricing["min_credit_line"]
    if fee is not None and line:
        cite, cap = REGULATORY_MAXIMUMS["card_act_fee_cap_first_year"]["cite"], FIRST_YEAR_RATIO * line
        if not fee:
            out.append(_check("first_year", "limits", "First-year fees", "pass",
                              "No fee is required in the first year.", cite, ["annual_fee"]))
        elif fee > cap:
            out.append(_check("first_year", "limits", "First-year fees", "fail",
                              f"The {usd(fee)} annual fee is more than {FIRST_YEAR_RATIO:.0%} of the smallest credit "
                              f"line ({usd(line)}), which allows {usd(cap)}. Lower the fee or raise the smallest line "
                              f"to {usd(fee / FIRST_YEAR_RATIO)}.", cite, ["annual_fee", "min_credit_line"]))
        else:
            out.append(_check("first_year", "limits", "First-year fees", "pass",
                              f"The {usd(fee)} annual fee is within {FIRST_YEAR_RATIO:.0%} of the smallest credit line "
                              f"({usd(line)}), which allows {usd(cap)}.", cite, ["annual_fee", "min_credit_line"]))

    for group, label, low in (("intro_purchase", "Introductory rate on purchases", "purchase_apr_low"),
                              ("intro_bt", "Introductory rate on balance transfers", "bt_apr_low")):
        item = features[group]
        if not item["enabled"] or item["months"] is None or item["apr"] is None:
            continue
        if item["months"] < INTRO_MIN_MONTHS:
            out.append(_check(f"{group}:months", "limits", label, "fail",
                              f"{whole(item['months'])} months is under the {INTRO_MIN_MONTHS}-month minimum for a "
                              f"promotional rate.", "12 CFR 1026.55(b)(1)", [f"{group}.months"]))
        elif pricing[low] is not None and item["apr"] >= pricing[low]:
            out.append(_check(f"{group}:rate", "limits", label, "fail",
                              f"{pct(item['apr'])} is not below the standard rate ({pct(pricing[low])}), so it is not "
                              f"an introductory rate.", "12 CFR 1026.16(g)", [f"{group}.apr"]))
        else:
            out.append(_check(f"{group}:months", "limits", label, "pass",
                              f"{whole(item['months'])} months meets the {INTRO_MIN_MONTHS}-month minimum.",
                              "12 CFR 1026.55(b)(1)", [f"{group}.months"]))
    out.append(_check("balance_method", "limits", "Balance method", "pass",
                      "Average daily balance. Two-cycle billing is not offered.",
                      REGULATORY_MAXIMUMS["two_cycle_billing_prohibited"]["cite"]))
    return out


_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent\b)", re.I)
_DOLLARS = re.compile(r"\$\s?([\d,]+(?:\.\d+)?)")
_ALWAYS_WRONG = [
    (r"\bguarantee[ds]?\b", "“guaranteed”: approval and rates depend on the applicant"),
    (r"\bno credit check\b", "“no credit check”"),
    (r"\binstant(?:ly)? approv", "“instant approval”"),
    (r"\brisk[- ]free\b", "“risk-free”"),
]
_NEEDS_PROOF = [(r"\bbest\b", "“best”"), (r"\blowest\b", "“lowest”"), (r"\bfree\b", "“free”"),
                (r"\b(?:#1|number one)\b", "“number one”")]


def _own_words(offer: dict) -> list:
    """The headline and opening are the writer's own. Fixed rules catch what fixed rules can."""
    copy, pricing, rewards = offer["copy"], offer["pricing"], offer["features"]["rewards"]
    text = " ".join(part for part in (copy["headline"], copy["opening"]) if part)
    if not text:
        return []
    out, fields = [], ["headline", "opening"]
    allowed_pct = {rewards["rate"]} if offer["product"]["card_type"] == "cash_back" and rewards["rate"] else set()
    stray = sorted({match.group(0).strip() for match in _PERCENT.finditer(text) if float(match.group(1)) not in allowed_pct})
    allowed_usd = {value for value in (pricing["annual_fee"], rewards["bonus_amount"], rewards["bonus_spend"]) if value}
    allowed_usd.add(1.0)                                    # "for every $1"
    stray += sorted({match.group(0) for match in _DOLLARS.finditer(text)
                     if float(match.group(1).replace(",", "")) not in allowed_usd})
    if stray:
        out.append(_check("own:figures", "wording", "Figures in your own words", "fail",
                          f"{', '.join(stray)}: not a figure from this offer, or a rate. Rates and fees are stated "
                          f"only in the blocks that carry the required wording; remove it from your text.",
                          "12 CFR 1026.16(b), (g)", fields))
    else:
        out.append(_check("own:figures", "wording", "Figures in your own words", "pass",
                          "Every figure in the headline and opening matches the offer.", "12 CFR 1026.16(b), (g)", fields))

    wrong = [label for pattern, label in _ALWAYS_WRONG if re.search(pattern, text, re.I)]
    if not offer["product"]["prescreened"] and re.search(r"\bpre[- ]?(?:approved|selected|qualified)\b", text, re.I):
        wrong.append("“pre-approved”: this offer is not marked as prescreened")
    if (pricing["annual_fee"] or 0) > 0 and re.search(r"\bno annual fee\b", text, re.I):
        wrong.append("“no annual fee”: this card has one")
    if re.search(r"\bno fees?\b", text, re.I):
        wrong.append("“no fees”: this card charges fees")
    proof = [label for pattern, label in _NEEDS_PROOF if re.search(pattern, text, re.I)]
    if wrong:
        out.append(_check("own:claims", "wording", "Claims in your own words", "fail",
                          f"Remove {'; '.join(wrong)}.", UDAAP, fields))
    elif proof:
        out.append(_check("own:claims", "wording", "Claims in your own words", "confirm",
                          f"{', '.join(proof)} needs evidence you can show a regulator. Keep it only if you have it.",
                          UDAAP, fields))
    else:
        out.append(_check("own:claims", "wording", "Claims in your own words", "pass",
                          "No guarantee, superlative or fee claim was found by the fixed word list. The reviewer "
                          "still reads the text.", UDAAP, fields))
    return out


def _confirm(offer: dict) -> list:
    out = [
        _check("confirm:limits", "confirm", "Penalty fee limits are current", "confirm",
               f"The limits used here ({usd(LATE_FIRST)} first, {usd(LATE_REPEAT)} repeat) are adjusted every year. "
               f"Confirm they are the amounts in force.", PENALTY_CITE),
        _check("confirm:format", "confirm", "Printed format of the table", "confirm",
               "The table must be printed as a table in the model form's layout, with the purchase rate in at least "
               "16-point type.", "12 CFR 1026.60(a)(2), (b)(1)"),
        _check("confirm:state", "confirm", "State law and your own policies", "confirm",
               "Only the federal rules listed here are checked. State law and your bank's policies are not."),
    ]
    if offer["product"]["prescreened"]:
        out.append(_check("confirm:prescreen", "confirm", "Prescreen notices", "confirm",
                          "Put the short notice on the front of the first page in type larger than the main text and at "
                          "least 12-point, and confirm the consumer reporting agencies' addresses are current.",
                          "12 CFR 1022.54(c)"))
    else:
        out.append(_check("confirm:prescreen", "confirm", "Mailing list", "confirm",
                          "If this goes to a list chosen from credit reports, mark the offer as prescreened so the "
                          "opt-out notices are added.", "15 U.S.C. 1681m(d)"))
    return out


def run(offer: dict, document: dict) -> list:
    """Every check, in the order the appendix lists them."""
    out = _entered(offer) + _limits(offer)
    for section in document["sections"]:
        for block in section["blocks"]:
            if block["requirement"] not in ("required", "conditional"):
                continue
            ok = bool(block["text"]) and not block["incomplete"]
            out.append(_check(f"block:{block['key']}", "disclosures", f"{section['title']}: {block['title']}",
                              "pass" if ok else "fail",
                              "Present, with every figure filled in." if ok
                              else "A figure this wording needs has not been entered.", block["citation"]))
    by_key = {block["key"]: block for section in document["sections"] for block in section["blocks"]}
    for key in ("letter_intro_purchase", "letter_intro_bt"):
        block = by_key.get(key)
        if block and block["text"]:
            ok = bool(re.search(r"\bintro(?:ductory)?\b", block["text"], re.I)
                      and re.search(r"\d+ months", block["text"]) and re.search(r"After that, a variable APR of \d", block["text"]))
            out.append(_check(f"wording:{key}", "wording", block["title"], "pass" if ok else "fail",
                              "Called introductory, with its length and the rate afterwards beside it." if ok
                              else "Must say “introductory”, how long it lasts and the rate afterwards.",
                              "12 CFR 1026.16(g)"))
    bonus = by_key.get("letter_bonus")
    if bonus and bonus["text"]:
        ok = bool(re.search(r"\$[\d,]+", bonus["text"]) and re.search(r"\d+ days", bonus["text"]))
        out.append(_check("wording:bonus", "wording", "Welcome bonus", "pass" if ok else "fail",
                          "States what must be spent and by when." if ok
                          else "Must state what has to be spent and by when.", UDAAP))
    return out + _own_words(offer) + _confirm(offer)


def summary(checks: list) -> dict:
    counts = {status: sum(check["status"] == status for check in checks) for status in ("pass", "fail", "confirm")}
    return dict(counts, total=len(checks), ready=counts["fail"] == 0)
