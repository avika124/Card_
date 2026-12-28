"""The regulations knowledge base: reference text the analysis quotes from.

Three collections per organisation: official regulatory text, internal policies,
and cardholder agreements.
"""
from typing import Optional

from backend.app.platform import library

LIBRARY = "regulations"
CHUNK_SIZE = 800
CHUNK_OVERLAP = 150
COLLECTIONS = ("regulations", "policies", "agreements")
_BY_DOC_TYPE = {"regulation": "regulations", "policy": "policies", "agreement": "agreements"}


def _collection(doc_type: str) -> str:
    return _BY_DOC_TYPE.get(doc_type, "policies")


def ingest_text(org_id: str, text: str, source: str, regulation: str = "general", doc_type: str = "regulation",
                section: str = "", url: str = "") -> int:
    pieces = library.chunk_text(text, CHUNK_SIZE, CHUNK_OVERLAP, min_length=50)
    if not pieces:
        return 0
    rows = [{
        "chunk_key": library.chunk_key(source, source, index, piece, head=50),
        "text": piece, "chunk_idx": index, "source": source, "regulation": regulation, "doc_type": doc_type,
        "section": section, "url": url,
    } for index, piece in enumerate(pieces)]
    return library.upsert_chunks(org_id, LIBRARY, _collection(doc_type), rows)


def retrieve(org_id: str, query: str, regulation: Optional[str] = None, doc_type: Optional[str] = None,
             top_k: int = 5) -> list:
    top_k = max(1, min(int(top_k), 50))
    by_collection: dict = {}
    for doc in library.load(org_id, LIBRARY):
        by_collection.setdefault(doc["collection"], []).append(doc)
    results = []
    for collection in ([_collection(doc_type)] if doc_type else COLLECTIONS):
        docs = by_collection.get(collection) or []
        if regulation and regulation != "general":
            docs = [d for d in docs if d["regulation"] in (regulation, "general")] or docs
        results.extend({"text": doc["text"], "source": doc["source"], "regulation": doc["regulation"],
                        "section": doc["section"], "url": doc["url"], "score": score}
                       for doc, score in library.rank(docs, query, top_k))
    return library.merge(results, top_k, key_length=100)


def build_context_block(org_id: str, query: str, reg_ids: list, top_k: int = 4) -> str:
    found = retrieve(org_id, query, top_k=top_k * max(1, len(reg_ids)))
    if not found:
        return ""
    lines = ["\n\n--- RETRIEVED REGULATORY CONTEXT ---",
             "Use the following authoritative regulatory text when analyzing the document:\n"]
    for chunk in found[:top_k * 2]:
        lines.append(f"[{chunk['regulation'].upper()} | {chunk['source']}]")
        lines.append(chunk["text"])
        lines.append("")
    lines.append("--- END REGULATORY CONTEXT ---\n")
    return "\n".join(lines)


def stats(org_id: str) -> dict:
    stored = library.counts(org_id, LIBRARY)
    out = {collection: stored.get(collection, 0) for collection in COLLECTIONS}
    out["total_chunks"] = sum(out.values())
    return out


def list_sources(org_id: str) -> list:
    return sorted({doc["source"] or "unknown" for doc in library.load(org_id, LIBRARY)})


def delete_source(org_id: str, source: str) -> int:
    return library.delete_source(org_id, LIBRARY, source)
