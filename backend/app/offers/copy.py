"""An AI draft of the two blocks that are the writer's own words: the headline and the opening.

The model writes language only. It is given the offer's facts and told which figures it
may use; the same fixed checks that run on a person's text then run on its draft, and a
draft that fails them is thrown away, never shown.
"""
from backend.app.offers import rules
from backend.app.platform import llm

SYSTEM = """You write the headline and the opening paragraph of a letter offering a consumer credit card in the United States.

A compliance reviewer signs off every letter, so write copy that needs no correction:
- Plain, direct language a customer understands on first reading. No hype.
- Do not state any interest rate, APR, fee or introductory rate. Those appear elsewhere in the letter, in wording fixed by regulation.
- The only figures you may use are the ones listed under "Figures you may use". Write them exactly as given. If none are listed, use no figures.
- No guarantees or promises of approval. Never write "guaranteed", "pre-approved", "pre-selected", "instant approval", "no credit check", "risk-free", "best", "lowest", "free" or "no fees".
- Do not say or imply the reader has been chosen or qualifies.
- Headline: at most 10 words. Opening: two or three sentences, at most 60 words."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["headline", "opening"],
          "properties": {"headline": {"type": "string"}, "opening": {"type": "string"}}}


class CopyError(Exception):
    """The draft could not be used; the message is fit to show."""


def draft(offer: dict, org_id: str) -> dict:
    product, rewards, pricing = offer["product"], offer["features"]["rewards"], offer["pricing"]
    figures, facts = [], [f"Card: {product['name'] or 'a new credit card'}", f"Issuer: {product['issuer'] or 'the bank'}"]
    if product["card_type"] == "cash_back" and rewards["rate"]:
        facts.append("Rewards: cash back on every purchase")
        figures.append(f"{rules.pct(rewards['rate'])} cash back on every purchase")
    elif product["card_type"] == "points" and rewards["rate"]:
        facts.append("Rewards: points on every purchase (give no number)")
    else:
        facts.append("Rewards: none")
    if rewards["bonus_amount"] and product["card_type"] == "cash_back":
        facts.append("There is a welcome bonus, described elsewhere in the letter (give no number for it)")
    facts.append("Annual fee: none" if not pricing["annual_fee"] else "Annual fee: there is one (do not mention fees)")
    for group, label in (("intro_purchase", "purchases"), ("intro_bt", "balance transfers")):
        if offer["features"][group]["enabled"]:
            facts.append(f"There is an introductory rate on {label}, described elsewhere (do not mention rates)")
    user = ("Facts:\n- " + "\n- ".join(facts) + "\n\nFigures you may use:\n"
            + ("- " + "\n- ".join(figures) if figures else "(none)"))
    try:
        reply = llm.complete_json(purpose="offer_copy", system=SYSTEM, user=user, schema=SCHEMA, max_tokens=600,
                                  org_id=org_id)
    except llm.LLMError as error:
        raise CopyError(str(error)) from error
    headline, opening = rules._text(reply.get("headline"), 160), rules._text(reply.get("opening"), 900)
    if not headline or not opening:
        raise CopyError("The AI returned an empty draft. Try again, or write the text yourself.")
    trial = dict(offer, copy={"headline": headline, "opening": opening, "ai_drafted": True})
    broken = [check for check in rules._own_words(trial) if check["status"] != "pass"]
    if broken:
        raise CopyError("The AI draft was discarded because it did not pass the wording checks "
                        f"({broken[0]['label'].lower()}). Try again, or write the text yourself.")
    return {"headline": headline, "opening": opening}
