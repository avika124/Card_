"""Searchable reference text, stored per organisation.

Two libraries use this: the regulations knowledge base and the organisation's own
earlier communications ("company memory"). Text is split into overlapping chunks;
search ranks the chunks of a collection by TF-IDF similarity to the query.
"""
import hashlib
import re
from typing import Optional

from sqlalchemy import delete, func, insert, select, update

from backend.app.platform.db import now, tx
from backend.app.platform.schema import library_chunks as chunks

_META = ("source", "regulation", "product", "doc_type", "doc_date", "version", "tags", "section", "url")


_SENTENCE_END = re.compile(r"(?<=[.;:?!])\s+")


def _pack(parts: list, size: int, joiner: str) -> list:
    """Join consecutive parts into pieces of at most `size` characters."""
    out, current = [], ""
    for part in parts:
        if current and len(current) + len(joiner) + len(part) > size:
            out.append(current)
            current = part
        else:
            current = f"{current}{joiner}{part}" if current else part
    return out + [current] if current else out


def _fit(paragraph: str, size: int) -> list:
    """A paragraph as pieces no longer than `size`: whole if it fits, otherwise split at line
    breaks, then at sentence ends, and only as a last resort mid-sentence."""
    if len(paragraph) <= size:
        return [paragraph]
    pieces = []
    for line in _pack([line.strip() for line in paragraph.split("\n") if line.strip()], size, "\n"):
        if len(line) <= size:
            pieces.append(line)
            continue
        for sentence in _pack(_SENTENCE_END.split(line), size, " "):
            pieces.extend(sentence[start:start + size] for start in range(0, len(sentence), size))
    return pieces


def chunk_text(text: str, size: int, overlap: int, min_length: int) -> list:
    """Split text into overlapping chunks, keeping paragraphs together.

    A paragraph longer than `size` is itself split, so no chunk can be much longer than
    `size` plus the overlap. Text taken from a web page has no blank lines at all, and
    would otherwise be stored, and sent to the model, as a single passage.
    """
    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    out, current = [], ""
    for block in text.split("\n\n"):
        for paragraph in _fit(block.strip(), size):
            if not paragraph:
                continue
            if len(current) + len(paragraph) > size and current:
                out.append(current.strip())
                current = current[-overlap:] + "\n\n" + paragraph
            else:
                current = (current + "\n\n" + paragraph).strip()
    if current.strip():
        out.append(current.strip())
    return [c for c in out if len(c) > min_length]


def chunk_key(label: str, source: str, index: int, text: str, head: int) -> str:
    """A stable name for a chunk, so adding the same document again replaces it."""
    digest = hashlib.md5(f"{source}:{index}:{text[:head]}".encode(), usedforsecurity=False).hexdigest()[:8]
    return f"{label}_{index}_{digest}"


def upsert_chunks(org_id: str, library: str, collection: str, rows: list) -> int:
    """Store chunks. A chunk with a key that already exists is replaced in place."""
    with tx() as conn:
        existing = set(conn.execute(select(chunks.c.chunk_key).where(
            chunks.c.org_id == org_id, chunks.c.library == library, chunks.c.collection == collection,
            chunks.c.chunk_key.in_([r["chunk_key"] for r in rows]))).scalars()) if rows else set()
        for row in rows:
            values = {key: row.get(key, "") or "" for key in _META}
            values.update(text=row["text"], chunk_idx=row.get("chunk_idx", 0))
            where = (chunks.c.org_id == org_id, chunks.c.library == library,
                     chunks.c.collection == collection, chunks.c.chunk_key == row["chunk_key"])
            if row["chunk_key"] in existing:
                conn.execute(update(chunks).where(*where).values(**values))
            else:
                existing.add(row["chunk_key"])
                conn.execute(insert(chunks).values(
                    org_id=org_id, library=library, collection=collection, chunk_key=row["chunk_key"],
                    created_at=now(), **values))
    return len(rows)


def counts(org_id: str, library: str) -> dict:
    with tx() as conn:
        return dict(conn.execute(
            select(chunks.c.collection, func.count()).where(chunks.c.org_id == org_id, chunks.c.library == library)
            .group_by(chunks.c.collection)).all())


def load(org_id: str, library: str, collection: Optional[str] = None) -> list:
    """Every chunk, oldest first."""
    query = select(chunks).where(chunks.c.org_id == org_id, chunks.c.library == library).order_by(chunks.c.id)
    if collection:
        query = query.where(chunks.c.collection == collection)
    with tx() as conn:
        return [dict(row._mapping) for row in conn.execute(query)]


def delete_source(org_id: str, library: str, source: str) -> int:
    with tx() as conn:
        return conn.execute(delete(chunks).where(
            chunks.c.org_id == org_id, chunks.c.library == library, chunks.c.source == source)).rowcount


def rank(docs: list, query_text: str, top_k: int) -> list:
    """The top_k chunks most similar to the query, each paired with its score."""
    if not docs:
        return []
    try:
        import numpy as np
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        matrix = TfidfVectorizer(stop_words="english", max_features=5000).fit_transform(
            [d["text"] for d in docs] + [query_text])
        scores = cosine_similarity(matrix[-1], matrix[:-1])[0]
        order = np.argsort(scores)[::-1][:top_k]
        return [(docs[i], round(float(scores[i]), 3)) for i in order if scores[i] > 0]
    except (ImportError, ValueError):
        # No scikit-learn, or nothing but stop words to compare: fall back to word overlap.
        words = set(query_text.lower().split())
        scored = []
        for doc in docs:
            score = len(words & set(doc["text"].lower().split())) / (len(words) + 1)
            if score > 0:
                scored.append((doc, round(score, 3)))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]


def merge(results: list, top_k: int, key_length: int) -> list:
    """Combine per-collection results: best first, near-duplicates dropped."""
    results.sort(key=lambda r: r["score"], reverse=True)
    seen, unique = set(), []
    for result in results:
        key = result["text"][:key_length]
        if key not in seen:
            seen.add(key)
            unique.append(result)
    return unique[:top_k]
