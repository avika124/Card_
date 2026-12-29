"""The offer builder: start an offer from the template, price it, choose its wording,
see every check as you go, send it for review, and export it."""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from backend.app.compliance import repo as results
from backend.app.compliance.jobs import KIND as ANALYZE
from backend.app.documents.repo import create_submission
from backend.app.identity.deps import get_current_user, require_reviewer
from backend.app.market import repo as market
from backend.app.market import sources
from backend.app.offers import copy, export, reference, render, repo, rules
from backend.app.offers.template import BLOCKS, BY_KEY, SECTIONS, TEMPLATE_VERSION, applies, describe
from backend.app.platform import jobs, llm
from backend.app.platform.audit import log_action
from backend.app.regulations.catalog import REGULATIONS

router = APIRouter(prefix="/api/offers", tags=["offers"])

LIMITS_NOTE = ("The builder enforces the federal rules listed in its checks and flags risky wording. It does not cover "
               "state law or your bank's own policies, and it does not replace sign-off by qualified counsel.")
REOPENABLE = (None, "rejected", "failed")

_cache: dict = {}


def _cached(name: str, make):
    """Market figures change with the daily read, or when an administrator changes the list of cards."""
    stamp = (market.last_run_at(), frozenset(source["card_key"] for source in sources.list_sources(active_only=True)))
    if name not in _cache or _cache[name][0] != stamp:
        _cache[name] = (stamp, make())
    return _cache[name][1]


def _library() -> dict:
    return _cached("library", reference.library)


def _industry(tier: str) -> dict:
    return _cached(f"industry:{tier}", lambda: reference.industry(tier))


def _iso(value) -> Optional[str]:
    return value.isoformat() if hasattr(value, "isoformat") else value


def _load(offer_id: str, user: dict) -> dict:
    row = repo.get(offer_id, user["org_id"])
    if not row:
        raise HTTPException(404, "Offer not found.")
    if user["role"] == "submitter" and row["created_by"] != user["id"]:
        raise HTTPException(403, "You can only open your own offers.")
    return row


def _choices(offer: dict, document: dict, house: list) -> list:
    """For each block whose wording can be chosen: the options, written out with this offer's figures."""
    values, library, out = rules.variables(offer), _library(), []
    chosen = {block["key"]: block["variant"] for section in document["sections"] for block in section["blocks"]}
    for block in BLOCKS:
        own = [item for item in house if item["block_key"] == block.key and not render.house_problem(block, item["text"])]
        if block.choose or block.free_text or not applies(block, offer) or (len(block.variants) < 2 and not own):
            continue
        options = []
        for key, label, template, source in (
                [(variant.key, variant.label, variant.text, "template") for variant in block.variants]
                + [(render.HOUSE + item["id"], "Your wording", item["text"], "house") for item in own]):
            text, incomplete = render._fill(template, values)
            options.append({"key": key, "label": label, "text": text or template, "incomplete": incomplete,
                            "source": source, "usage": reference.usage(block.clause_type, text, library)})
        out.append({"block": block.key, "title": block.title, "section": block.section, "chosen": chosen.get(block.key, ""),
                    "citation": block.citation, "options": options})
    return out


def _approval(row: dict) -> Optional[dict]:
    if row["status"] != "submitted" or row["submission_status"] != "approved":
        return None
    review = next((item for item in results.get_reviews(row["submission_id"]) if item["decision"] == "approved"), {})
    return {"by": review.get("reviewer_name") or "a reviewer", "at": _iso(review.get("reviewed_at") or row["reviewed_at"])}


def _view(row: dict, user: dict) -> dict:
    offer = rules.clean(row["data"])
    house = repo.wordings(user["org_id"])
    submitted = row["status"] == "submitted"
    if submitted and row["submitted_document"]:
        document, checks = row["submitted_document"], row["submitted_checks"] or []
    else:
        document = render.build(offer, house)
        checks = rules.run(offer, document)
    owner_or_reviewer = row["created_by"] == user["id"] or user["role"] != "submitter"
    return {
        "offer": {
            "id": row["id"], "name": row["name"], "status": row["status"], "data": offer,
            "template_version": row["template_version"], "rules_version": row["rules_version"],
            "created_by_name": row["created_by_name"], "created_at": _iso(row["created_at"]),
            "updated_at": _iso(row["updated_at"]), "submission_id": row["submission_id"],
            "submission_status": row["submission_status"] if submitted else None,
            "approval": _approval(row),
            "editable": not submitted and owner_or_reviewer,
            "can_reopen": submitted and owner_or_reviewer and row["submission_status"] in REOPENABLE,
        },
        "document": document, "checks": checks, "summary": rules.summary(checks),
        "choices": [] if submitted else _choices(offer, document, house),
        "industry": _industry(offer["product"]["tier"]),
    }


def _field(key: str, spec: tuple) -> dict:
    label, unit, low, high, _term, limit, citation = spec
    return {"key": key, "label": label, "unit": unit, "min": low, "max": high, "limit": limit, "citation": citation}


@router.get("/options")
def options(user: dict = Depends(get_current_user)):
    return {
        "tiers": [{"key": key, "label": label} for key, label in rules.TIERS.items()],
        "card_types": [{"key": key, "label": label} for key, label in rules.CARD_TYPES.items()],
        "fields": [_field(key, spec) for key, spec in {**rules.PRICING_FIELDS, **rules.FEATURE_FIELDS}.items()],
        "check_groups": [{"key": key, "label": label} for key, label in rules.GROUPS],
        "template_version": TEMPLATE_VERSION, "rules_version": rules.RULES_VERSION,
        "ai_available": llm.is_configured(), "note": LIMITS_NOTE,
    }


# ── The template and an organisation's own wording ───────────────────────────

def _sample() -> dict:
    """An offer with every feature on, so every block's wording can be written out."""
    offer = rules.blank("mid_fee", "cash_back", "Sample card", "Sample bank")
    offer["pricing"].update(penalty_apr=29.99, min_interest_charge=1.0)
    offer["features"]["intro_purchase"]["enabled"] = offer["features"]["intro_bt"]["enabled"] = True
    offer["features"]["rewards"]["bonus_amount"] = 200.0
    return offer


@router.get("/template")
def template(user: dict = Depends(get_current_user)):
    """Every block of the template: whether it is required, by what rule, and its wording."""
    values, library = rules.variables(_sample()), _library()
    values["reward_points"] = values.get("reward_points", "1.5 points")
    house = repo.wordings(user["org_id"])
    sections = []
    for key, title in SECTIONS:
        blocks = []
        for block in BLOCKS:
            if block.section != key:
                continue
            entry = describe(block)
            for variant in entry["variants"]:
                variant["usage"] = reference.usage(block.clause_type, render._fill(variant["text"], values)[0], library)
            entry["house_wordings"] = [
                {"id": item["id"], "text": item["text"], "created_by_name": item["created_by_name"],
                 "created_at": _iso(item["created_at"]), "problem": render.house_problem(block, item["text"])}
                for item in house if item["block_key"] == block.key]
            blocks.append(entry)
        sections.append({"key": key, "title": title, "blocks": blocks})
    return {"version": TEMPLATE_VERSION, "rules_version": rules.RULES_VERSION, "sections": sections,
            "note": LIMITS_NOTE, "wording_as_of": _iso(market.last_run_at())}


class WordingRequest(BaseModel):
    block_key: str = Field(max_length=64)
    text: str = Field(max_length=2000)


@router.post("/wordings")
def add_wording(body: WordingRequest, user: dict = Depends(require_reviewer)):
    block = BY_KEY.get(body.block_key)
    if not block:
        raise HTTPException(404, "Unknown block.")
    text = " ".join(body.text.split())
    problem = render.house_problem(block, text)
    if problem:
        raise HTTPException(400, problem)
    if sum(item["block_key"] == block.key for item in repo.wordings(user["org_id"])) >= 10:
        raise HTTPException(400, "A block can have ten wordings of your own at most. Remove one first.")
    wording_id = repo.add_wording(user["org_id"], user["id"], block.key, text)
    log_action(user["id"], user["email"], "add_offer_wording", "offer_wording", wording_id, f"{block.title}: {text[:160]}")
    return {"id": wording_id}


@router.delete("/wordings/{wording_id}")
def delete_wording(wording_id: str, user: dict = Depends(require_reviewer)):
    if not repo.remove_wording(wording_id, user["org_id"]):
        raise HTTPException(404, "That wording no longer exists.")
    log_action(user["id"], user["email"], "delete_offer_wording", "offer_wording", wording_id)
    return {"status": "deleted"}


# ── Offers ───────────────────────────────────────────────────────────────────

class NewOffer(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    tier: str
    card_type: str


class SaveOffer(BaseModel):
    data: dict


@router.get("")
def list_offers(user: dict = Depends(get_current_user)):
    rows = repo.list_for(user["org_id"], created_by=user["id"] if user["role"] == "submitter" else None)
    return {"offers": [{
        "id": row["id"], "name": row["name"], "status": row["status"],
        "tier": rules.clean(row["data"])["product"]["tier"], "created_by_name": row["created_by_name"],
        "updated_at": _iso(row["updated_at"]), "submission_id": row["submission_id"],
        "submission_status": row["submission_status"] if row["status"] == "submitted" else None,
    } for row in rows]}


@router.post("")
def create_offer(body: NewOffer, user: dict = Depends(get_current_user)):
    if body.tier not in rules.TIERS or body.card_type not in rules.CARD_TYPES:
        raise HTTPException(400, "Unknown card tier or type.")
    name = " ".join(body.name.split())
    if not name:
        raise HTTPException(400, "Give the card a name.")
    data = reference.starting_offer(body.tier, body.card_type, name, user.get("company") or "")
    offer_id = repo.create(user["org_id"], user["id"], name, data, TEMPLATE_VERSION, rules.RULES_VERSION)
    log_action(user["id"], user["email"], "create_offer", "offer", offer_id, name)
    return _view(repo.get(offer_id, user["org_id"]), user)


@router.get("/{offer_id}")
def get_offer(offer_id: str, user: dict = Depends(get_current_user)):
    return _view(_load(offer_id, user), user)


@router.post("/{offer_id}")
def save_offer(offer_id: str, body: SaveOffer, user: dict = Depends(get_current_user)):
    row = _load(offer_id, user)
    if row["status"] != "draft":
        raise HTTPException(409, "This offer has been sent for review and can no longer be changed.")
    data = rules.clean(body.data)
    repo.save(offer_id, user["org_id"], data=data, name=data["product"]["name"] or "Untitled offer",
              template_version=TEMPLATE_VERSION, rules_version=rules.RULES_VERSION)
    return _view(repo.get(offer_id, user["org_id"]), user)


@router.delete("/{offer_id}")
def delete_offer(offer_id: str, user: dict = Depends(get_current_user)):
    row = _load(offer_id, user)
    if row["status"] != "draft":
        raise HTTPException(409, "An offer that has been sent for review is kept as a record.")
    repo.remove(offer_id, user["org_id"])
    log_action(user["id"], user["email"], "delete_offer", "offer", offer_id, row["name"])
    return {"status": "deleted"}


@router.post("/{offer_id}/draft-copy")
def draft_copy(offer_id: str, user: dict = Depends(get_current_user)):
    """An AI draft of the headline and opening. Nothing is saved: the writer decides whether to keep it."""
    row = _load(offer_id, user)
    if row["status"] != "draft":
        raise HTTPException(409, "This offer has been sent for review and can no longer be changed.")
    try:
        return copy.draft(rules.clean(row["data"]), user["org_id"])
    except copy.CopyError as error:
        raise HTTPException(502, str(error)) from None


@router.post("/{offer_id}/submit")
def submit_offer(offer_id: str, user: dict = Depends(get_current_user)):
    """Send the offer to the review queue. The AI review and the comparison with earlier
    communications run on it exactly as on an uploaded document."""
    row = _load(offer_id, user)
    if row["status"] != "draft":
        raise HTTPException(409, "This offer has already been sent for review.")
    offer = rules.clean(row["data"])
    document = render.build(offer, repo.wordings(user["org_id"]))
    checks = rules.run(offer, document)
    failed = [check for check in checks if check["status"] == "fail"]
    if failed:
        raise HTTPException(400, f"{len(failed)} check{'s' if len(failed) != 1 else ''} failed, starting with "
                                 f"“{failed[0]['label']}”. Fix {'them' if len(failed) != 1 else 'it'} before sending.")
    if not llm.is_configured():
        raise HTTPException(500, "Server is not configured with an ANTHROPIC_API_KEY.")
    text = render.plain_text(document)
    submission_id = create_submission(
        org_id=user["org_id"], title=f"Offer: {offer['product']['name']}"[:300], document_text=text,
        document_name="Offer builder", doc_type="offer", product=offer["product"]["name"][:200], channel="general",
        submitted_by=user["id"], regulations=list(REGULATIONS), run_conflict=True, priority="normal",
        status="analyzing")
    repo.save(offer_id, user["org_id"], status="submitted", submission_id=submission_id, submitted_text=text,
              submitted_document=document, submitted_checks=checks, template_version=TEMPLATE_VERSION,
              rules_version=rules.RULES_VERSION)
    jobs.enqueue(ANALYZE, {"submission_id": submission_id}, org_id=user["org_id"],
                 dedupe_key=f"analyze:{submission_id}")
    log_action(user["id"], user["email"], "submit_offer", "offer", offer_id,
               f"{row['name']} (template {TEMPLATE_VERSION}, rules {rules.RULES_VERSION})")
    return _view(repo.get(offer_id, user["org_id"]), user)


@router.post("/{offer_id}/reopen")
def reopen_offer(offer_id: str, user: dict = Depends(get_current_user)):
    """Back to a draft after the review rejected it or the analysis failed."""
    row = _load(offer_id, user)
    if row["status"] != "submitted" or row["submission_status"] not in REOPENABLE:
        raise HTTPException(409, "Only an offer whose review was rejected or failed can be reopened.")
    repo.save(offer_id, user["org_id"], status="draft", submission_id=None, submitted_text=None,
              submitted_document=None, submitted_checks=None)
    log_action(user["id"], user["email"], "reopen_offer", "offer", offer_id, row["name"])
    return _view(repo.get(offer_id, user["org_id"]), user)


@router.get("/{offer_id}/export")
def export_offer(offer_id: str, format: str = "docx", user: dict = Depends(get_current_user)):
    """Word or PDF. Marked as a draft on every page until a reviewer has approved the offer."""
    if format not in ("docx", "pdf"):
        raise HTTPException(400, "Export as docx or pdf.")
    row = _load(offer_id, user)
    view = _view(row, user)
    approval = view["offer"]["approval"]
    when = (approval or {}).get("at") or ""
    meta = {
        "approved": bool(approval),
        "status_line": (f"APPROVED by {approval['by']} on {when[:10]}" if approval
                        else "DRAFT: NOT APPROVED. Requires compliance sign-off before use."),
        "template_version": row["template_version"], "rules_version": row["rules_version"],
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "summary": view["summary"],
    }
    make, media = ((export.docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                   if format == "docx" else (export.pdf, "application/pdf"))
    content = make(view["document"], view["checks"], meta)
    safe = "".join(char if char.isalnum() else "-" for char in row["name"]).strip("-")[:60] or "offer"
    log_action(user["id"], user["email"], "export_offer", "offer", offer_id,
               f"{format}, {'approved' if approval else 'draft'}")
    return Response(content, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{safe}{"" if approval else "-DRAFT"}.{format}"'})
