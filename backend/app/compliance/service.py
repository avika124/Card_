"""Checking a document: against the selected regulations, and optionally against the
organisation's own earlier communications.

The model reads and explains; it does not decide numbers or legal limits, and every
result goes to a person for sign-off.
"""
import logging
from typing import Optional

from backend.app.documents import memory
from backend.app.platform import llm
from backend.app.regulations import kb
from backend.app.regulations.catalog import describe

log = logging.getLogger("complyline.compliance")

RAG_TOP_K = 6

COMPLIANCE_SYSTEM = """You are an expert credit card compliance attorney. Analyze the provided content and return ONLY valid JSON.

{{
  "overall_risk": "high|medium|low|pass",
  "summary": "2-3 sentence executive summary",
  "findings": [
    {{
      "regulation": "regulation name",
      "severity": "high|medium|low|pass",
      "issue": "short title",
      "detail": "detailed explanation",
      "regulatory_citation": "e.g. 12 CFR 1026.16(b)",
      "excerpt": "quoted text from analyzed document",
      "recommendation": "specific action",
      "suggested_wording": "wording to put in place of the excerpt, or an empty string"
    }}
  ]
}}

suggested_wording is a draft a reviewer will check. Give wording that could replace the excerpt word for word and resolve the finding. Keep every rate, fee, amount, date and term the document already states. Never invent a rate, fee, amount, date, term or legal conclusion the document does not give: where the fix needs one, write a placeholder in square brackets, such as [standard purchase APR]. Give an empty string when the excerpt is empty, when the severity is pass, or when the fix is not a change of wording.{context}"""

CONFLICT_SYSTEM = """You are a senior compliance attorney specializing in consumer financial products. Your task is to compare a NEW document against a company's PRIOR communications and identify conflicts, contradictions, and inconsistencies.

A conflict exists when:
- The new document states a rate, fee, or term differently than prior materials
- The new document promises or implies something that prior policies prohibit or restrict
- The new document changes customer rights or procedures without clear notice
- Marketing claims in the new document contradict what disclosures or agreements state
- The new document uses language that would create a different customer expectation than prior communications

Analyze carefully and return ONLY valid JSON — no markdown, no preamble:

{
  "has_conflicts": true|false,
  "conflict_risk": "high|medium|low|none",
  "summary": "2-3 sentence summary of conflict findings",
  "conflicts": [
    {
      "severity": "high|medium|low",
      "category": "rate_fee|rewards|benefits|eligibility|process|legal_rights|policy_change|promise",
      "title": "short title of the conflict",
      "new_document_says": "exact language or paraphrase from the new document",
      "prior_communication_says": "exact language or paraphrase from the prior communication",
      "prior_source": "name/date of the prior document",
      "explanation": "why this is a conflict and why it matters",
      "recommendation": "specific action to resolve this conflict"
    }
  ],
  "consistent_items": [
    "Brief description of areas where new doc is consistent with prior communications"
  ]
}

If no conflicts are found, return has_conflicts: false, conflict_risk: none, and an empty conflicts array."""


def _object(properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


_TEXT = {"type": "string"}

COMPLIANCE_SCHEMA = _object({
    "overall_risk": {"type": "string", "enum": ["high", "medium", "low", "pass"]},
    "summary": _TEXT,
    "findings": {"type": "array", "items": _object({
        "regulation": _TEXT,
        "severity": {"type": "string", "enum": ["high", "medium", "low", "pass"]},
        "issue": _TEXT, "detail": _TEXT, "regulatory_citation": _TEXT, "excerpt": _TEXT, "recommendation": _TEXT,
        "suggested_wording": _TEXT,
    })},
})

CONFLICT_SCHEMA = _object({
    "has_conflicts": {"type": "boolean"},
    "conflict_risk": {"type": "string", "enum": ["high", "medium", "low", "none"]},
    "summary": _TEXT,
    "conflicts": {"type": "array", "items": _object({
        "severity": {"type": "string", "enum": ["high", "medium", "low"]},
        "category": {"type": "string", "enum": ["rate_fee", "rewards", "benefits", "eligibility", "process",
                                                "legal_rights", "policy_change", "promise"]},
        "title": _TEXT, "new_document_says": _TEXT, "prior_communication_says": _TEXT, "prior_source": _TEXT,
        "explanation": _TEXT, "recommendation": _TEXT,
    })},
    "consistent_items": {"type": "array", "items": _TEXT},
})

_RISK_ORDER = {"high": 3, "medium": 2, "low": 1, "pass": 0, "none": 0}


def check_compliance(org_id: str, text: str, reg_ids: list, purpose: str = "compliance_check") -> dict:
    context = ""
    has_reference_text = kb.stats(org_id)["total_chunks"] > 0
    if has_reference_text:
        try:
            context = kb.build_context_block(org_id, text[:500], reg_ids, top_k=RAG_TOP_K)
        except Exception:   # reference text is a help, not a requirement
            log.exception("could not retrieve regulatory context")
    system = COMPLIANCE_SYSTEM.format(
        context=f"\n\nCheck against:\n{describe(reg_ids)}" + (f"\n{context}" if context else ""))
    result = llm.complete_json(purpose=purpose, system=system, user=f"Analyze:\n---\n{text}\n---",
                               schema=COMPLIANCE_SCHEMA, org_id=org_id)
    result.setdefault("findings", [])
    result["rag_enhanced"] = has_reference_text
    result["rag_chunks_retrieved"] = RAG_TOP_K if has_reference_text else 0
    return result


def check_conflicts(org_id: str, company_name: str, text: str, product: Optional[str] = None,
                    top_k: int = 10) -> dict:
    """Compare a new document with the organisation's earlier communications."""
    prior_total = memory.total(org_id)
    if prior_total == 0:
        return {"has_conflicts": False, "conflict_risk": "none",
                "summary": "No prior company communications in memory. Upload marketing materials and "
                           "policies to enable conflict detection.",
                "conflicts": [], "consistent_items": [], "memory_empty": True}
    prior = memory.build_conflict_context(org_id, company_name, text[:600], product=product, top_k=top_k)
    if not prior.strip():
        return {"has_conflicts": False, "conflict_risk": "none",
                "summary": "No relevant prior communications found for this product/content area.",
                "conflicts": [], "consistent_items": [], "memory_empty": False}
    user = (f"COMPANY: {company_name}\n\nNEW DOCUMENT TO CHECK:\n{'─' * 60}\n{text[:4000]}\n{'─' * 60}\n{prior}")
    result = llm.complete_json(purpose="conflict_check", system=CONFLICT_SYSTEM, user=user,
                               schema=CONFLICT_SCHEMA, org_id=org_id)
    result.setdefault("conflicts", [])
    result["prior_docs_checked"] = prior_total
    result["company"] = company_name
    return result


def analyze(org_id: str, company_name: str, text: str, reg_ids: list, product: Optional[str] = None,
            run_conflict_check: bool = True) -> dict:
    """The full check. If either part cannot be completed this raises: a check that
    did not run must never look like a check that found nothing."""
    result = check_compliance(org_id, text, reg_ids)
    conflict = None
    if run_conflict_check:
        try:
            conflict = check_conflicts(org_id, company_name, text, product=product)
        except llm.LLMError as error:
            # The check was asked for. Reporting "no conflicts" when it did not run would be a false pass.
            raise llm.LLMError(
                f"The check against prior company communications could not be completed. {error}") from error
    if conflict:
        result["conflict_check"] = conflict
        result["has_prior_conflicts"] = conflict.get("has_conflicts", False)
        result["conflict_risk"] = conflict.get("conflict_risk", "none")
        if _RISK_ORDER.get(result["conflict_risk"], 0) > _RISK_ORDER.get(result.get("overall_risk", "pass"), 0):
            result["overall_risk"] = result["conflict_risk"]
            result["summary"] = result.get("summary", "") + " " + conflict.get("summary", "")
    else:
        result["conflict_check"] = None
        result["has_prior_conflicts"] = False
    return result
