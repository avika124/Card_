"""Turn an offer into its document: the letter, the rates and fees table, the text below
the table, the rewards summary and the notices."""
import re
import string

from backend.app.offers import rules
from backend.app.offers.template import BLOCKS, SECTIONS, applies

_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
HOUSE = "house:"


def placeholders(text: str) -> set:
    return set(_PLACEHOLDER.findall(text))


def house_problem(block, text: str) -> str:
    """Why an organisation's own wording cannot be used for this block, or ''."""
    text = text.strip()
    if not block.house:
        return "This block's wording is fixed by regulation."
    if not 20 <= len(text) <= 600:
        return "Wording must be between 20 and 600 characters."
    try:
        fields = [name for _, name, _, _ in string.Formatter().parse(text) if name is not None]
    except ValueError:
        return "Curly brackets are only for figures, such as {" + block.needs[0] + "}."
    known = {name for variant in block.variants for name in placeholders(variant.text)}
    unknown = [name for name in fields if name not in known]
    if unknown:
        return ("Unknown figure {" + unknown[0] + "}. This block can use: "
                + ", ".join("{" + name + "}" for name in sorted(known)) + ".")
    missing = [name for name in block.needs if name not in fields]
    if missing:
        return "The wording must include {" + missing[0] + "}, so the figure cannot be left out."
    if re.search(r"\d", _PLACEHOLDER.sub("", text)):
        return "Write figures as placeholders, such as {" + block.needs[0] + "}, not as numbers."
    return ""


def _fill(text: str, values: dict):
    names = placeholders(text)
    if any(name not in values for name in names):
        return "", True
    return _PLACEHOLDER.sub(lambda match: values[match.group(1)], text), False


def build(offer: dict, house: list = ()) -> dict:
    """The document as sections of blocks. `house` is the organisation's own approved wordings."""
    values = rules.variables(offer)
    own = {HOUSE + item["id"]: item for item in house}
    sections = []
    for key, title in SECTIONS:
        blocks = []
        for block in BLOCKS:
            if block.section != key or not applies(block, offer):
                continue
            entry = {"key": block.key, "title": block.title, "label": block.label, "parent": block.parent,
                     "group": block.group, "requirement": block.requirement, "citation": block.citation,
                     "variant": "", "source": "template", "incomplete": False, "free_text": bool(block.free_text)}
            if block.free_text:
                entry["text"] = offer["copy"].get(block.free_text, "")
                entry["source"] = "ai" if offer["copy"].get("ai_drafted") and entry["text"] else "own"
                if not entry["text"]:
                    continue
            else:
                choice = block.choose(offer) if block.choose else offer["wording"].get(block.key, "")
                picked = own.get(choice) if not block.choose else None
                if picked and picked["block_key"] == block.key and not house_problem(block, picked["text"]):
                    template, entry["variant"], entry["source"] = picked["text"], choice, "house"
                else:
                    variant = next((item for item in block.variants if item.key == choice), block.variants[0])
                    template, entry["variant"] = variant.text, variant.key
                entry["text"], entry["incomplete"] = _fill(template, values)
            blocks.append(entry)
        if blocks:
            sections.append({"key": key, "title": title, "blocks": blocks})
    return {"name": offer["product"]["name"], "issuer": offer["product"]["issuer"], "sections": sections}


def plain_text(document: dict) -> str:
    """The document as text, in the layout a rates and fees table has on an issuer's page."""
    lines = [document["name"], document["issuer"], ""]
    for section in document["sections"]:
        if section["key"] == "letter":
            lines += [block["text"] + "\n" for block in section["blocks"] if block["text"]]
        elif section["key"] == "table":
            lines.append("RATES AND FEES")
            group = parent = None
            for block in section["blocks"]:
                if block["group"] != group:
                    group = block["group"]
                    lines += ["", group]
                if block["parent"] != parent:
                    parent = block["parent"]
                    if parent:
                        lines.append(parent)
                lines += [block["label"], block["text"] or "[not entered]"]
            lines.append("")
        else:
            lines.append({"rewards": "REWARDS SUMMARY", "notices": "NOTICES"}.get(section["key"], ""))
            lines += [block["text"] + "\n" for block in section["blocks"] if block["text"]]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"
