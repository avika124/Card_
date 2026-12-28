"""Company memory: an organisation's earlier marketing, policies and customer
communications, searched when a new document is checked for contradictions."""
from datetime import datetime
from typing import Optional

from backend.app.platform import library

LIBRARY = "memory"
CHUNK_SIZE = 600
CHUNK_OVERLAP = 120

DOC_TYPES = {
    "marketing":   "Marketing Materials",
    "policy":      "Internal Policies",
    "disclosure":  "Customer Disclosures",
    "script":      "Call / Collections Scripts",
    "settlement":  "Settlements / Consent Orders",
    "agreement":   "Cardholder Agreements",
    "other":       "Other Communications",
}


def _collection(doc_type: str) -> str:
    return doc_type if doc_type in DOC_TYPES else "other"


def add_document(org_id: str, text: str, source: str, doc_type: str = "marketing", product: str = "general",
                 date: str = "", version: str = "", tags: str = "", url: str = "") -> int:
    pieces = library.chunk_text(text, CHUNK_SIZE, CHUNK_OVERLAP, min_length=40)
    if not pieces:
        return 0
    doc_date = date or datetime.now().isoformat()[:10]
    rows = [{
        "chunk_key": library.chunk_key(f"cm_{source[:20]}", source, index, piece, head=40),
        "text": piece, "chunk_idx": index, "source": source, "doc_type": doc_type, "product": product,
        "doc_date": doc_date, "version": version, "tags": tags, "url": url,
    } for index, piece in enumerate(pieces)]
    return library.upsert_chunks(org_id, LIBRARY, _collection(doc_type), rows)


def _result(doc: dict, score: float) -> dict:
    return {"text": doc["text"], "source": doc["source"], "doc_type": doc["doc_type"], "product": doc["product"],
            "date": doc["doc_date"], "version": doc["version"], "score": score}


def retrieve_similar(org_id: str, query: str, doc_types: Optional[list] = None, product: Optional[str] = None,
                     top_k: int = 8) -> list:
    by_collection: dict = {}
    for doc in library.load(org_id, LIBRARY):
        by_collection.setdefault(doc["collection"], []).append(doc)
    results = []
    for doc_type in doc_types or list(DOC_TYPES):
        docs = by_collection.get(doc_type) or []
        if product and product != "general":
            docs = [d for d in docs if d["product"] in (product, "general")] or docs
        results.extend(_result(doc, score) for doc, score in library.rank(docs, query, top_k))
    return library.merge(results, top_k, key_length=80)


def build_conflict_context(org_id: str, company_name: str, query: str, product: Optional[str] = None,
                           top_k: int = 8) -> str:
    found = retrieve_similar(org_id, query, product=product, top_k=top_k)
    if not found:
        return ""
    lines = [
        "\n\n--- PRIOR COMPANY COMMUNICATIONS (check for conflicts) ---",
        f"The following are {company_name}'s prior marketing materials, ",
        "policies, and customer communications. Flag any conflicts, contradictions,",
        "or inconsistencies between the NEW document and these prior communications.\n",
    ]
    for chunk in found:
        label = DOC_TYPES.get(chunk["doc_type"], chunk["doc_type"])
        lines.append(f"[{label} | {chunk['source']} | {chunk['date']} | score:{chunk['score']}]")
        lines.append(chunk["text"])
        lines.append("")
    lines.append("--- END PRIOR COMMUNICATIONS ---\n")
    return "\n".join(lines)


def stats(org_id: str, company_name: str = "") -> dict:
    stored = library.counts(org_id, LIBRARY)
    out = {doc_type: stored.get(doc_type, 0) for doc_type in DOC_TYPES}
    out["total"] = sum(out.values())
    out["company"] = company_name
    return out


def total(org_id: str) -> int:
    return sum(library.counts(org_id, LIBRARY).values())


def list_documents(org_id: str, doc_type: Optional[str] = None) -> list:
    wanted = [doc_type] if doc_type else list(DOC_TYPES)
    by_collection: dict = {}
    for doc in library.load(org_id, LIBRARY):
        by_collection.setdefault(doc["collection"], []).append(doc)
    seen, documents = set(), []
    for collection in wanted:
        for doc in by_collection.get(collection, []):
            if doc["source"] not in seen:
                seen.add(doc["source"])
                documents.append({"source": doc["source"], "doc_type": doc["doc_type"], "product": doc["product"],
                                  "date": doc["doc_date"], "version": doc["version"]})
    return sorted(documents, key=lambda d: d.get("date", ""), reverse=True)


def delete_document(org_id: str, source: str) -> int:
    return library.delete_source(org_id, LIBRARY, source)
