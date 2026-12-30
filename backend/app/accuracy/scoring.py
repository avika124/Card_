"""Scoring a run of the accuracy check. Fixed rules only: no model judges the model.

For each planted problem the question is whether any finding is about it. A finding
counts when it is not a "pass" and either

  * quotes the passage (its excerpt shares a run of words with a labelled phrase), or
  * is filed under the expected regulation and describes the problem in the labelled terms.

For a control document the question is whether the analysis raised anything serious:
a high or medium finding there is a false alarm.

What this cannot tell you: whether a finding the labels did not anticipate is right.
Those are counted and listed as "not judged" so a person can read them.
"""
import re

from backend.app.regulations.catalog import REGULATIONS

# Other names a finding may use for a regulation.
_ALIASES = {
    "udaap": ["udaap", "unfair", "deceptive", "abusive", "5531", "5536", "dodd-frank"],
    "tila": ["tila", "reg z", "regulation z", "truth in lending", "card act", "1026"],
    "ecoa": ["ecoa", "reg b", "regulation b", "equal credit", "1002"],
    "fcra": ["fcra", "reg v", "regulation v", "fair credit reporting", "1681", "1022"],
    "bsa": ["bsa", "aml", "bank secrecy", "cip", "customer identification", "ofac", "1020"],
    "pci": ["pci"],
    "scra": ["scra", "servicemembers", "3937"],
    "collections": ["collection", "fdcpa", "reg f", "regulation f", "1692", "1006"],
    "sr117": ["sr 11-7", "sr11-7", "sr 26-2", "model risk"],
}
_RUN = 4          # words in a row that a quote must share with a labelled phrase
_SERIOUS = ("high", "medium")


def _words(text: str) -> list:
    return re.findall(r"[a-z0-9%$.]+", (text or "").lower().replace("’", "'"))


def _longest_shared_run(excerpt: str, phrase: str) -> int:
    """The number of words in the longest run the quote and the labelled phrase have in common."""
    quoted, labelled = _words(excerpt), _words(phrase)
    best, previous = 0, [0] * (len(labelled) + 1)
    for word in quoted:
        row = [0] * (len(labelled) + 1)
        for index, other in enumerate(labelled, start=1):
            if word == other:
                row[index] = previous[index - 1] + 1
                best = max(best, row[index])
        previous = row
    # A short phrase, or a short quote, can only be matched in full.
    return best if best >= min(_RUN, len(labelled), max(len(quoted), 2)) and best >= 2 else 0


def same_regulation(finding: dict, regulation: str) -> bool:
    named = f"{finding.get('regulation', '')} {finding.get('regulatory_citation', '')}".lower()
    return any(alias in named for alias in _ALIASES.get(regulation, [regulation]))


def _describes(finding: dict, problem: dict) -> bool:
    said = " ".join(str(finding.get(key, "")) for key in ("issue", "detail", "recommendation")).lower()
    return any(all(word in said for word in way) for way in problem.get("terms", []))


def _match(finding: dict, problem: dict):
    """How this finding is about this problem, and how strongly: ("quoted", words shared),
    ("described", 0), or None."""
    if finding.get("severity") == "pass":
        return None
    shared = max((_longest_shared_run(finding.get("excerpt", ""), phrase) for phrase in problem.get("phrases", [])),
                 default=0)
    if shared:
        return "quoted", shared
    if same_regulation(finding, problem["regulation"]) and _describes(finding, problem):
        return "described", 0
    return None


def _brief(finding: dict) -> dict:
    return {key: str(finding.get(key, ""))[:400]
            for key in ("regulation", "severity", "issue", "regulatory_citation", "excerpt")}


def score_case(case: dict, findings: list) -> dict:
    """Compare one document's findings with its labels."""
    raised = [finding for finding in findings if finding.get("severity") != "pass"]
    severity_rank = {"high": 0, "medium": 1, "low": 2}

    # Every way a finding could be about a planted problem, strongest first: the longest quote,
    # then the expected regulation, then the more severe finding.
    pairs = []
    for number, problem in enumerate(case["planted"]):
        for index, finding in enumerate(raised):
            match = _match(finding, problem)
            if match:
                pairs.append((-match[1], not same_regulation(finding, problem["regulation"]),
                              severity_rank.get(finding.get("severity"), 3), number, index, match[0]))
    pairs.sort()
    hits, used = {}, set()
    for *_, number, index, how in pairs:              # first give each problem a finding of its own
        if number not in hits and index not in used:
            hits[number] = (index, how)
            used.add(index)
    for *_, number, index, how in pairs:              # one finding may also cover a second problem
        hits.setdefault(number, (index, how))

    problems = []
    for number, problem in enumerate(case["planted"]):
        entry = {"key": problem["key"], "what": problem["what"], "citation": problem["citation"],
                 "regulation": REGULATIONS[problem["regulation"]]["label"], "caught": number in hits}
        if number in hits:
            index, how = hits[number]
            finding = raised[index]
            entry.update(how=how, severity=finding.get("severity"), finding=_brief(finding),
                         filed_as_expected=same_regulation(finding, problem["regulation"]))
        problems.append(entry)

    others = [_brief(finding) for index, finding in enumerate(raised) if index not in used]
    control = not case["planted"]
    return {
        "key": case["key"], "title": case["title"], "control": control, "status": "done",
        "problems": problems,
        # On a control, anything serious is a false alarm; elsewhere, extra findings are simply not judged.
        "false_alarms": [f for f in others if f["severity"] in _SERIOUS] if control else [],
        "minor_notes": [f for f in others if f["severity"] not in _SERIOUS] if control else [],
        "not_judged": [] if control else others,
    }


def summarise(results: list) -> dict:
    done = [result for result in results if result.get("status") == "done"]
    problems = [problem for result in done for problem in result["problems"]]
    controls = [result for result in done if result["control"]]
    caught = [problem for problem in problems if problem["caught"]]
    return {
        "documents": len(results),
        "documents_done": len(done),
        "documents_failed": sum(1 for result in results if result.get("status") == "error"),
        "planted": len(problems),
        "caught": len(caught),
        "caught_as_serious": sum(1 for problem in caught if problem.get("severity") in _SERIOUS),
        "caught_under_expected_regulation": sum(1 for problem in caught if problem.get("filed_as_expected")),
        "missed": len(problems) - len(caught),
        "controls": len(controls),
        "controls_clean": sum(1 for result in controls if not result["false_alarms"]),
        "false_alarms": sum(len(result["false_alarms"]) for result in controls),
        "not_judged": sum(len(result["not_judged"]) for result in done),
    }
