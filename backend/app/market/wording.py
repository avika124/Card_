"""The wording library: how issuers phrase each part of an offer.

A clause is one sentence from a known part of an offer (a row of the rates-and-fees
table, or a recognisable sentence on a marketing page). Numbers are masked, so
"at least 25 days after the close of each billing cycle" and the same sentence with
21 days count as one phrasing. Phrasings that differ only slightly are grouped.

Everything here is fixed rules and string comparison: no model call.
"""
from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher

# key -> (label, group, where it is read from)
CLAUSE_TYPES = {
    "purchase_apr": ("Purchase APR", "Rates", "terms"),
    "intro_apr": ("Introductory APR", "Rates", "terms"),
    "bt_apr": ("Balance transfer APR", "Rates", "terms"),
    "variable_rate": ("How the rate varies", "Rates", "terms"),
    "penalty_apr": ("Penalty APR and when it applies", "Rates", "terms"),
    "loss_of_intro_apr": ("Loss of the introductory APR", "Rates", "terms"),
    "grace_period": ("How to avoid paying interest", "Interest", "terms"),
    "min_interest": ("Minimum interest charge", "Interest", "terms"),
    "balance_calculation": ("How the balance is calculated", "Interest", "terms"),
    "annual_fee": ("Annual fee", "Fees", "terms"),
    "bt_fee": ("Balance transfer fee", "Fees", "terms"),
    "cash_advance_fee": ("Cash advance fee", "Fees", "terms"),
    "foreign_fee": ("Foreign transaction fee", "Fees", "terms"),
    "late_fee": ("Late payment fee", "Fees", "terms"),
    "returned_payment_fee": ("Returned payment fee", "Fees", "terms"),
    "welcome_bonus": ("Welcome bonus", "Offers", "marketing"),
    "rewards_earn": ("Earning rewards", "Offers", "marketing"),
    "intro_offer": ("Introductory rate offer", "Offers", "marketing"),
}

SIMILAR = 0.82            # phrasings at least this alike are one group
MAX_CLAUSE = 420          # characters
MAX_PER_TYPE = 3          # marketing sentences kept per card and type

# The opening verb is matched in sentence case only, so headings in capitals ("EARN REWARDS") do not start a clause.
_VERB = r"\b(?:Earn|earn|Get|get)\b"
_MARKETING = {
    "welcome_bonus": re.compile(
        _VERB + r"[^.!?]{0,90}\b(?:[Bb]onus|cash back|cash rewards|points|miles)\b[^.!?]{0,140}\bafter (?:you )?spend"),
    "rewards_earn": re.compile(_VERB + r"[^.!?]{0,50}\d(?:\.\d{1,2})?%\s+(?:cash back|cash rewards|back)\b"),
    "intro_offer": re.compile(r"\b0%\s+[Ii]ntro(?:ductory)?\s+APR\b[^.!?]{0,60}\b(?:months|billing cycles)"),
}


_PAGE_CONTROL = re.compile(r"\s(?:See details|Learn more|Apply now|Opens|Terms apply)\b")


def clean(sentence: str) -> str:
    """Tidy one sentence for display: drop footnote marks and list bullets."""
    out = re.sub(r"[†‡§®℠™•·*]+", " ", sentence)
    out = re.sub(r"\(See [^)]{0,60}\)", " ", out)
    out = re.sub(r"\b(?:SM|TM)\b(?= )", " ", out)
    out = re.sub(r"^\s*[a-d]\s+(?=[A-Z])", "", out)                 # "a Promotional offers…": a footnote letter
    out = re.sub(r"(?<=[.%\d])\s+[a-d1-9]\s*$", "", out)            # "…Prime Rate. a": a trailing footnote mark
    out = re.sub(r"\s+", " ", out).strip(" :;,-")
    out = re.sub(r"\s+([.,;:])", r"\1", out)
    return out


def sentences(text: str) -> list:
    """Split a row of the table into sentences, keeping abbreviations and amounts whole."""
    guarded = text.replace("U.S.", "U\x00S\x00").replace("N.A.", "N\x00A\x00")
    guarded = re.sub(r"(?<=\.)\s+[a-d]\s+(?=[A-Z])", " ", guarded)          # a footnote letter between sentences
    # Tables often leave out the full stop between a figure and the sentence after it.
    guarded = re.sub(r"(?<![.!?:;,])\s+(?=(?:After that\b|Your APR will be\b|This APR (?:will|is|may)\b))", ". ", guarded)
    parts = re.split(r"(?<=[.!])[\"”)]?\s+(?=[A-Z0-9\"“(])", guarded)
    out = []
    for part in parts:
        sentence = clean(part.replace("\x00", "."))
        if len(sentence) >= 2 and re.search(r"[A-Za-z]", sentence):
            out.append(sentence[:MAX_CLAUSE])
    return out


def template(sentence: str) -> str:
    """The sentence with its numbers masked, in its original capitals: what is shown."""
    out = re.sub(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", "{DATE}", sentence)
    out = re.sub(r"\$\s?\d[\d,]*(?:\.\d{1,2})?", "${N}", out)
    out = re.sub(r"\d+(?:\.\d+)?\s?%", "{N}%", out)
    out = re.sub(r"(?<![{\w])\d[\d,]*(?:\.\d+)?(?![\w}])", "{N}", out)
    # A list of rates ("{N}%, {N}%, or {N}%") is one idea however many rates it has.
    out = re.sub(r"\{N\}%(?:,? (?:or |and )?\{N\}%)+", "{N}% to {N}%", out)
    out = re.sub(r"between \{N\}% (?:and|to) \{N\}%", "{N}% to {N}%", out)
    return out


def pattern(sentence: str) -> str:
    """What two clauses must share to count as the same phrasing."""
    out = template(sentence).lower()
    out = re.sub(r"[\"'“”‘’]", "", out)
    out = re.sub(r"[.,;:]+$", "", out)
    return re.sub(r"\s+", " ", out).strip()


def pattern_hash(sentence: str) -> str:
    return hashlib.sha1(pattern(sentence).encode(), usedforsecurity=False).hexdigest()


def clauses_from_rows(rows: list) -> list:
    """[(clause_type, sentence)] from the rows of a rates-and-fees table."""
    out, seen = [], set()
    for row in rows:
        for sentence in sentences(row.text):
            kind = row.key if row.key in CLAUSE_TYPES else None
            if row.key in ("purchase_apr", "bt_apr", "cash_advance_apr", "penalty_apr"):
                if re.search(r"vary with the market|Prime Rate", sentence) and not re.search(r"\d%", sentence):
                    kind = "variable_rate"
                elif row.key != "penalty_apr" and re.search(r"\bintro", sentence, re.I) \
                        and not re.search(r"After that", sentence):
                    kind = "intro_apr"
            if kind is None:
                continue
            key = (kind, pattern(sentence))
            if key not in seen:
                seen.add(key)
                out.append((kind, sentence))
    return out


def clauses_from_marketing(text: str) -> list:
    """[(clause_type, sentence)] recognised on a marketing page."""
    flat = re.sub(r"\s+", " ", text)
    out, seen = [], set()
    for kind, regex in _MARKETING.items():
        kept = 0
        for match in regex.finditer(flat):
            # A heading often repeats the opening words; start at the last place the clause can begin.
            start = match.start()
            for verb in re.finditer(_VERB, match.group(0)):
                if regex.match(flat, match.start() + verb.start()):
                    start = match.start() + verb.start()
            # The clause ends at the sentence's full stop, or where a page control begins. A clause
            # with neither close by is a run of page furniture, not a sentence: it is left out.
            tail = flat[match.end():match.end() + 220]
            ends = [found.end() for found in [re.search(r"[.!?](?:\s|$)", tail)] if found]
            ends += [found.start() for found in [_PAGE_CONTROL.search(tail)] if found]
            if not ends:
                continue
            sentence = clean(_PAGE_CONTROL.split(flat[start:match.end() + min(ends)])[0])
            sentence = sentence[0].upper() + sentence[1:] if sentence else sentence
            # A page that fills its figures in with scripts leaves "$ " and " %" behind: not a real clause.
            if not 30 <= len(sentence) <= 320 or re.search(r"\$(?!\d)|(?<!\d)%", sentence) or not re.search(r"\d", sentence):
                continue
            key = (kind, pattern(sentence))
            if key in seen:
                continue
            seen.add(key)
            out.append((kind, sentence))
            kept += 1
            if kept >= MAX_PER_TYPE:
                break
    return out


def similarity(a: str, b: str) -> float:
    """0 to 1: how alike two phrasings are, comparing whole words."""
    return SequenceMatcher(None, a.split(), b.split(), autojunk=False).ratio()


def group(clauses: list) -> list:
    """Group clauses of one type by phrasing.

    `clauses` are dicts with at least issuer, card_name, text and pattern. Returns groups,
    most widely used first, each with its issuers and the clauses in it.
    """
    by_pattern = {}
    for clause in clauses:
        by_pattern.setdefault(clause["pattern"], []).append(clause)
    # The most widely used exact phrasing seeds each group; near-identical ones join it.
    ordered = sorted(by_pattern.items(), key=lambda item: (-len({c["issuer"] for c in item[1]}), -len(item[1]), item[0]))
    groups = []
    for text, members in ordered:
        home = next((g for g in groups if similarity(g["pattern"], text) >= SIMILAR), None)
        if home is None:
            home = {"pattern": text, "template": template(members[0]["text"]), "clauses": []}
            groups.append(home)
        home["clauses"].extend(members)
    for g in groups:
        g["issuers"] = sorted({c["issuer"] for c in g["clauses"]})
        g["variants"] = len({c["pattern"] for c in g["clauses"]})
    groups.sort(key=lambda g: (-len(g["issuers"]), -len(g["clauses"]), g["pattern"]))
    return groups


def closest(text: str, groups: list, limit: int = 5) -> list:
    """The industry phrasings most like the given clause: [(score, group)], best first."""
    mine = pattern(text)
    scored = []
    for g in groups:
        best = max(similarity(mine, variant) for variant in {c["pattern"] for c in g["clauses"]} | {g["pattern"]})
        scored.append((round(best, 3), g))
    scored.sort(key=lambda item: (-item[0], -len(item[1]["issuers"])))
    return scored[:limit]
