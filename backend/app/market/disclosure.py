"""Reads the standard rates-and-fees table that every US card issuer must publish.

Regulation Z fixes the layout of this table (the "Schumer box"): the same rows in the
same order, whoever the issuer is. That is what makes it readable by fixed rules. The
text is cut into rows at the row labels; each row gives its numbers and its wording.

Rules, as everywhere in the pricing code:
  - No model call. Labels and numbers are found with regular expressions.
  - A number is kept only if it is plausible for its row. Anything else is reported as
    a problem and never becomes a statistic.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

# ── Terms ────────────────────────────────────────────────────────────────────
# key -> (label, unit, group, lowest plausible, highest plausible)
TERMS = {
    "purchase_apr_low": ("Purchase APR, lowest", "percent", "rates", 5.0, 36.0),
    "purchase_apr_high": ("Purchase APR, highest", "percent", "rates", 5.0, 36.0),
    "intro_purchase_apr": ("Introductory purchase APR", "percent", "rates", 0.0, 10.0),
    "intro_purchase_months": ("Introductory purchase period", "months", "rates", 3.0, 36.0),
    "bt_apr_low": ("Balance transfer APR, lowest", "percent", "rates", 5.0, 36.0),
    "bt_apr_high": ("Balance transfer APR, highest", "percent", "rates", 5.0, 36.0),
    "intro_bt_apr": ("Introductory balance transfer APR", "percent", "rates", 0.0, 10.0),
    "intro_bt_months": ("Introductory balance transfer period", "months", "rates", 3.0, 36.0),
    "cash_advance_apr": ("Cash advance APR", "percent", "rates", 5.0, 36.0),
    "penalty_apr": ("Penalty APR, where one applies", "percent", "rates", 5.0, 36.0),
    "penalty_apr_applies": ("Cards with a penalty APR", "share", "rates", 0.0, 1.0),
    "grace_days": ("Grace period", "days", "rates", 20.0, 31.0),
    "min_interest_charge": ("Minimum interest charge", "usd", "rates", 0.0, 5.0),
    "annual_fee": ("Annual fee", "usd", "fees", 0.0, 1000.0),
    "bt_fee_pct": ("Balance transfer fee", "percent", "fees", 0.0, 10.0),
    "bt_fee_min": ("Balance transfer fee, minimum", "usd", "fees", 0.0, 25.0),
    "intro_bt_fee_pct": ("Introductory balance transfer fee", "percent", "fees", 0.0, 10.0),
    "cash_advance_fee_pct": ("Cash advance fee", "percent", "fees", 0.0, 10.0),
    "cash_advance_fee_min": ("Cash advance fee, minimum", "usd", "fees", 0.0, 25.0),
    "foreign_fee_pct": ("Foreign transaction fee", "percent", "fees", 0.0, 5.0),
    "late_fee_max": ("Late payment fee, up to", "usd", "fees", 0.0, 60.0),
    "returned_payment_fee_max": ("Returned payment fee, up to", "usd", "fees", 0.0, 60.0),
    "base_rewards_rate": ("Flat cash back on every purchase", "percent", "rewards", 0.5, 6.0),
}

# ── Rows ─────────────────────────────────────────────────────────────────────
# In the order the model form prescribes. Labels are matched with their capitals, so a
# label is not confused with the same words inside a sentence.
_RATE_ROWS = [
    ("purchase_apr", r"(?:Annual Percentage Rate \(APR\) for Purchases|Purchase Annual Percentage Rate \(APR\)"
                     r"|APR for Purchases|Variable Annual Percentage Rate \(APR\))"),
    ("_other", r"My Chase Loan\s*(?:SM|℠)?\s*APR"),
    ("bt_apr", r"(?:(?:Annual Percentage Rate \(APR\)|APR) for Balance Transfers|Balance Transfer APR"
               r"|Introductory APR Balance Transfers)"),
    ("cash_advance_apr", r"(?:APR for Cash Advances(?: and Overdraft Protection Advances)?|Cash Advance APR)"),
    ("penalty_apr", r"Penalty APR(?: and When It Applies)?"),
    ("grace_period", r"(?:How to Avoid Paying Interest(?: on Purchases)?|Paying Interest)"),
]
_MIN_INTEREST = re.compile(r"Minimum Interest Charge")
_TIPS = re.compile(r"(?:For )?Credit Card Tips [Ff]rom the Consumer Financial Protection Bureau")
_FEE_ROWS = [
    ("annual_fee", r"Annual (?:Membership )?Fees?"),
    ("_other", r"Chase Pay Over Time\s*(?:SM|℠)?\s*Fee"),
    ("_transaction_fees", r"Transaction Fees"),
    ("bt_fee", r"Balance Transfers?(?: Fee)?"),
    ("cash_advance_fee", r"(?:ATM )?Cash Advances?(?: Fee)?"),
    ("foreign_fee", r"Foreign (?:Currency Conversion/ ?Foreign )?Transactions?(?: Fee)?"),
    ("_penalty_fees", r"Penalty Fees"),
    ("late_fee", r"Late Payments?(?: Fee)?"),
    ("_other", r"(?:Over-the-Credit-Limit|Over[- ]the[- ]Limit|Overlimit)(?: Fee)?"),
    ("returned_payment_fee", r"Return(?:ed)? Payments?(?: Fee)?"),
    ("_other", r"Return(?:ed)? Check(?: Fee)?"),
]
_START = re.compile(r"Interest Rates and Interest Charges")
_BALANCE = re.compile(r"How [Ww]e (?:[Ww]ill )?[Cc]alculate [Yy]our [Bb]alance:?")
_NOTES = re.compile(r"(?:Note:|Loss of Intro(?:ductory)? APR|Prime Rate:|Variable Rate Information|Important Information"
                    r"|Procedures for Opening|\*\s?The rate)")
_LOSS_OF_INTRO = re.compile(r"Loss of Intro(?:ductory)? APR:?")
_FEES_HEADING = re.compile(r"\bFees:?\s+(?=Annual (?:Membership )?Fees?)")
_SHORT_VALUE = re.compile(r"(?:\d\s)?((?:Up to )?\$\d+(?:\.\d{2})?|None)\.?")

MAX_BLOCK = 9000          # characters; the whole table is far shorter
MAX_ROW = 1400            # a row longer than this has run into other text


@dataclass
class Row:
    key: str
    label: str
    text: str


@dataclass
class Disclosure:
    rows: list = field(default_factory=list)          # Row, in page order
    terms: dict = field(default_factory=dict)         # term key -> (value, evidence)
    problems: list = field(default_factory=list)      # human-readable, for the data health screen

    def row(self, key: str) -> Optional[Row]:
        return next((row for row in self.rows if row.key == key), None)


def normalize(text: str) -> str:
    """Flatten whitespace and punctuation variants so the same wording compares equal."""
    out = (text.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-").replace("\xa0", " ")
           .replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"'))
    out = re.sub(r"\s+", " ", out)
    out = re.sub(r"(\d)\s+%", r"\1%", out)
    out = re.sub(r"\$\s+(\d)", r"$\1", out)
    out = re.sub(r"\s+([.,;:])", r"\1", out)
    return out.strip()


def find_block(text: str) -> Optional[str]:
    """The rates-and-fees table inside a page's text, or None when the page has none."""
    for start in _START.finditer(text):
        window = text[start.start():start.start() + MAX_BLOCK]
        if not _MIN_INTEREST.search(window):
            continue
        balance = _BALANCE.search(window)
        end = balance.end() + 260 if balance else len(window)
        return window[:end]
    return None


def _cut(block: str, rows: list, begin: int, end: int) -> list:
    """Cut block[begin:end] into rows at the labels, which appear in the prescribed order."""
    found, cursor = [], begin
    for key, pattern in rows:
        match = re.compile(pattern).search(block, cursor, end)
        if match:
            found.append((key, match))
            cursor = match.end()
    out = []
    for index, (key, match) in enumerate(found):
        stop = found[index + 1][1].start() if index + 1 < len(found) else end
        value = block[match.end():stop].strip(" :•*·-")
        out.append(Row(key, match.group(0), value))
    return out


def _percents(text: str) -> list:
    return [float(x) for x in re.findall(r"(\d{1,2}(?:\.\d{1,2})?)%", text)]


def _dollars(text: str) -> list:
    return [float(x.replace(",", "")) for x in re.findall(r"\$(\d[\d,]*(?:\.\d{2})?)", text)]


def _is_none(text: str) -> bool:
    return bool(re.match(r"\s*(?:None|N/A|\$0(?:\.00)?(?!\d)|Not applicable)\b", text, re.I))


def _after_intro(text: str) -> tuple:
    """Split a row into (introductory part, standing part)."""
    parts = re.split(r"After that[,:]?", text, maxsplit=1)
    if len(parts) == 2:
        return parts[0], parts[1]
    intro = re.search(r"\d+(?:\.\d+)?%\s*[Ii]ntro(?:ductory)?\b[^.]*?(?:\d{1,2}\s*(?:months|billing cycles|billing periods)"
                      r"[^.%]*?(?=Your APR|your APR|\.|$))", text)
    if intro:
        return text[:intro.end()], text[intro.end():]
    return "", text


def _apr_row(text: str) -> dict:
    """{'low','high','intro','months'} read from an APR row; any may be missing."""
    out = {}
    intro, standing = _after_intro(text)
    if intro:
        rate = re.search(r"(\d+(?:\.\d+)?)%\s*[Ii]ntro", intro)
        months = re.search(r"(\d{1,2})\s*(?:months|billing cycles|billing periods)", intro)
        if rate:
            out["intro"] = float(rate.group(1))
        if months:
            out["months"] = float(months.group(1))
    # The standing rate is stated before the sentence about how it varies.
    cut = re.search(r"vary with the market|Prime Rate|This APR is based", standing)
    segment = standing[:cut.start()] if cut else standing[:220]
    rates = [rate for rate in _percents(segment) if rate >= 5.0]
    if rates:
        out["low"], out["high"] = min(rates), max(rates)
    return out


def _fee_row(text: str) -> dict:
    """{'pct','min','intro_pct'} read from a transaction-fee row."""
    out = {}
    intro, standing = _after_intro(text)
    if intro and _percents(intro):
        out["intro_pct"] = _percents(intro)[0]
    percents, dollars = _percents(standing), _dollars(standing)
    if _is_none(standing):
        # "None" with a condition and an amount after it ("None at our ATMs. Otherwise $1") is not a clear zero.
        return {} if (percents or [d for d in dollars if d]) else {"pct": 0.0, "min": 0.0}
    if percents:
        out["pct"] = percents[0]
    if dollars:
        out["min"] = dollars[0]
    return out


def _snip(row: Row) -> str:
    text = f"{row.label}: {row.text}"
    return text if len(text) <= 420 else text[:417].rstrip() + "…"


def read(text: str) -> Optional[Disclosure]:
    """Read the rates-and-fees table out of a page's text. None when there is no table."""
    block = find_block(normalize(text))
    if block is None:
        return None
    out = Disclosure()
    minimum = _MIN_INTEREST.search(block)
    balance = _BALANCE.search(block)
    tips = _TIPS.search(block, minimum.end())
    # Some issuers print footnotes between the rates and the fees, so the fees are found by their heading.
    heading = _FEES_HEADING.search(block, minimum.end())
    fees_start = heading.end() if heading else (tips.end() if tips else minimum.end())
    notes = _NOTES.search(block, fees_start)
    fees_end = min(balance.start() if balance and balance.start() > fees_start else len(block),
                   notes.start() if notes else len(block))

    rows = _cut(block, _RATE_ROWS, 0, minimum.start())
    rows.append(Row("min_interest", minimum.group(0),
                    block[minimum.end():tips.start() if tips else minimum.end() + 160].strip(" :•")))
    rows += _cut(block, _FEE_ROWS, fees_start, fees_end)
    for row in rows:
        row.text = re.sub(r"^\d\s+(?=[A-Z])", "", row.text)      # a footnote number printed after the label
        if row.key in ("late_fee", "returned_payment_fee", "min_interest", "annual_fee", "foreign_fee"):
            short = _SHORT_VALUE.match(row.text)
            if short and row.key in ("late_fee", "returned_payment_fee"):
                row.text = short.group(1)                          # drop a footnote that runs on after the amount
    if balance:
        sentence = re.match(r"\s*(.{10,240}?[.”\"]\)?)(?:\s|$)", block[balance.end():])
        if sentence:
            rows.append(Row("balance_calculation", "How we will calculate your balance", sentence.group(1).strip()))
    loss = _LOSS_OF_INTRO.search(block, minimum.end())
    if loss:
        sentence = re.match(r"\s*(.{10,300}?\.)(?:\s|$)", block[loss.end():])
        if sentence:
            rows.append(Row("loss_of_intro_apr", "Loss of introductory APR", sentence.group(1).strip()))

    out.rows = [row for row in rows if not row.key.startswith("_") and row.text]
    for row in list(out.rows):
        if len(row.text) > MAX_ROW:
            out.problems.append(f"the \"{row.label}\" row could not be separated from the text after it")
            out.rows.remove(row)

    def put(term: str, value: Optional[float], row: Row) -> None:
        if value is None:
            return
        _, _, _, low, high = TERMS[term]
        if low <= value <= high:
            out.terms[term] = (float(value), _snip(row))
        else:
            out.problems.append(f"{TERMS[term][0]} read as {value:g}, outside the plausible {low:g} to {high:g}")

    for row in out.rows:
        if row.key in ("purchase_apr", "bt_apr"):
            rates = _apr_row(row.text)
            prefix = "purchase" if row.key == "purchase_apr" else "bt"
            put(f"{prefix}_apr_low", rates.get("low"), row)
            put(f"{prefix}_apr_high", rates.get("high"), row)
            put(f"intro_{prefix}_apr", rates.get("intro"), row)
            put(f"intro_{prefix}_months", rates.get("months"), row)
        elif row.key == "cash_advance_apr":
            rates = [rate for rate in _percents(row.text) if rate >= 5.0]
            put("cash_advance_apr", rates[0] if rates else None, row)
        elif row.key == "penalty_apr":
            if _is_none(row.text):
                put("penalty_apr_applies", 0.0, row)
            else:
                rates = [rate for rate in _percents(row.text[:120]) if rate >= 5.0]
                if rates:
                    put("penalty_apr_applies", 1.0, row)
                    put("penalty_apr", max(rates), row)
        elif row.key == "grace_period":
            days = re.search(r"(?:at least|a minimum of|minimum of)\s*(\d{2})\s*days", row.text)
            put("grace_days", float(days.group(1)) if days else None, row)
        elif row.key == "min_interest":
            amounts = _dollars(row.text)
            put("min_interest_charge", 0.0 if _is_none(row.text) else (amounts[0] if amounts else None), row)
        elif row.key == "annual_fee":
            amounts = _dollars(row.text[:200])
            none = not amounts and re.search(r"\bNone\b", row.text[:200])
            put("annual_fee", 0.0 if none else (max(amounts) if amounts else None), row)
        elif row.key in ("bt_fee", "cash_advance_fee"):
            fee = _fee_row(row.text)
            put(f"{row.key}_pct", fee.get("pct"), row)
            put(f"{row.key}_min", fee.get("min"), row)
            if row.key == "bt_fee":
                put("intro_bt_fee_pct", fee.get("intro_pct"), row)
        elif row.key == "foreign_fee":
            percents = _percents(row.text)
            put("foreign_fee_pct", 0.0 if _is_none(row.text) else (percents[0] if percents else None), row)
        elif row.key in ("late_fee", "returned_payment_fee"):
            amounts = _dollars(row.text[:80])
            put(f"{row.key}_max", 0.0 if _is_none(row.text) else (max(amounts) if amounts else None), row)
    return out
