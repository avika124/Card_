"""The list of regulations, the knowledge base, and the regulatory change monitor."""
from typing import Optional

from bs4 import BeautifulSoup
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from backend.app.documents.extraction import REFERENCE_TYPES, check_text_length, extract_text, read_upload
from backend.app.identity.deps import get_current_user, require_reviewer
from backend.app.platform.audit import log_action
from backend.app.platform.config import get_settings
from backend.app.platform.http import FetchError, check_url, fetch
from backend.app.regulations import kb, monitor
from backend.app.regulations.catalog import PRESETS, REGULATIONS
from backend.app.regulations.schemas import KBIngestUrlRequest, KBLoadPresetRequest, RegWatchRequest

router = APIRouter(prefix="/api", tags=["regulations"])


def _page_text(url: str) -> str:
    try:
        fetched = fetch(url, headers={"User-Agent": "Mozilla/5.0 ComplyLine/1.0"}, timeout=20, retries=1)
    except FetchError as error:
        if error.kind == "refused":
            raise HTTPException(400, f"That web address cannot be loaded ({error.message}).")
        raise HTTPException(502, f"Could not load that page: {error.message}.")
    if fetched.body[:5] == b"%PDF-":
        try:
            text = extract_text(fetched.body, ".pdf").strip()
        except Exception:
            raise HTTPException(422, "That PDF could not be read.") from None
    else:
        soup = BeautifulSoup(fetched.text(), "html.parser")
        for tag in soup.find_all(["script", "style", "nav", "footer"]):
            tag.decompose()
        text = (soup.find("main") or soup.body or soup).get_text(separator="\n", strip=True)
    if len(text) < 100:
        raise HTTPException(422, "Too little text extracted from that URL.")
    return text[:get_settings().max_document_chars]


@router.get("/regulations")
def list_regulations():
    return {"regulations": REGULATIONS}


# ── Knowledge base ──────────────────────────────────────────────────────────

@router.get("/kb/presets")
def kb_presets():
    return {"presets": [{"name": name, "url": url, "regulation": reg} for name, (url, reg) in PRESETS.items()]}


@router.get("/kb/stats")
def kb_stats(user: dict = Depends(get_current_user)):
    return kb.stats(user["org_id"])


@router.get("/kb/sources")
def kb_sources(user: dict = Depends(get_current_user)):
    return {"sources": kb.list_sources(user["org_id"])}


@router.get("/kb/retrieve")
def kb_retrieve(q: str, regulation: Optional[str] = None, top_k: int = 5, user: dict = Depends(get_current_user)):
    return {"query": q, "results": kb.retrieve(user["org_id"], q[:2000], regulation=regulation, top_k=top_k)}


@router.post("/kb/ingest")
async def kb_ingest(
    source: str = Form(...),
    regulation: str = Form("general"),
    doc_type: str = Form("regulation"),
    text: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    user: dict = Depends(require_reviewer),
):
    if not source.strip() or len(source) > 200:
        raise HTTPException(400, "Give the source a name of up to 200 characters.")
    if file is not None:
        _, text = await read_upload(file, allowed=REFERENCE_TYPES)
    if not text or not text.strip():
        raise HTTPException(400, "Provide a file or text.")
    added = kb.ingest_text(user["org_id"], check_text_length(text), source=source.strip(),
                           regulation=regulation[:64], doc_type=doc_type[:64])
    log_action(user["id"], user["email"], "kb_ingest", "kb", source)
    return {"status": "ok", "chunks_added": added}


@router.post("/kb/ingest-url")
def kb_ingest_url(body: KBIngestUrlRequest, user: dict = Depends(require_reviewer)):
    text = _page_text(body.url)
    added = kb.ingest_text(user["org_id"], text, source=body.source.strip(), regulation=body.regulation[:64],
                           doc_type=body.doc_type[:64], url=body.url)
    log_action(user["id"], user["email"], "kb_ingest_url", "kb", body.source, body.url)
    return {"status": "ok", "chunks_added": added, "chars_fetched": len(text)}


@router.post("/kb/load-preset")
def kb_load_preset(body: KBLoadPresetRequest, user: dict = Depends(require_reviewer)):
    if body.name not in PRESETS:
        raise HTTPException(404, "Unknown preset.")
    url, regulation = PRESETS[body.name]
    text = _page_text(url)       # fetched first: a source that cannot be read leaves the stored copy alone
    added = kb.replace_source(user["org_id"], text, source=body.name, regulation=regulation, url=url)
    log_action(user["id"], user["email"], "kb_load_preset", "kb", body.name)
    return {"status": "ok", "chunks_added": added}


@router.delete("/kb/sources/{source_name}")
def kb_delete_source(source_name: str, user: dict = Depends(require_reviewer)):
    removed = kb.delete_source(user["org_id"], source_name)
    log_action(user["id"], user["email"], "kb_delete_source", "kb", source_name)
    return {"status": "deleted", "chunks_removed": removed}


# ── Regulatory change monitor ───────────────────────────────────────────────

@router.get("/reg-monitor/watches")
def list_watches(user: dict = Depends(get_current_user)):
    return {"watches": monitor.get_watches(user["org_id"])}


@router.post("/reg-monitor/watches")
def add_watch(body: RegWatchRequest, user: dict = Depends(require_reviewer)):
    try:
        url = check_url(body.url)
    except FetchError as error:
        raise HTTPException(400, f"That web address cannot be watched ({error.message}).")
    if len(monitor.get_watches(user["org_id"])) >= monitor.MAX_WATCHES:
        raise HTTPException(400, f"An organisation can watch up to {monitor.MAX_WATCHES} pages. Remove one first.")
    watch_id = monitor.add_watch(user["org_id"], body.regulation[:64], url, body.name.strip(), user["id"])
    log_action(user["id"], user["email"], "add_reg_watch", "reg_watch", watch_id, body.name)
    return {"id": watch_id}


@router.post("/reg-monitor/seed-defaults")
def seed_defaults(user: dict = Depends(require_reviewer)):
    monitor.seed_default_watches(user["org_id"])
    return {"watches": monitor.get_watches(user["org_id"])}


@router.post("/reg-monitor/run-check")
def run_check(user: dict = Depends(require_reviewer)):
    results = monitor.run_once(user["org_id"])
    log_action(user["id"], user["email"], "run_reg_monitor_check", "reg_watch", "", str(results))
    return results
