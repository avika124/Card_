"""Reading uploaded documents safely: size and type limits, then text extraction."""
from __future__ import annotations

import io
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from backend.app.platform.config import get_settings

DOCUMENT_TYPES = (".txt", ".pdf", ".docx")
REFERENCE_TYPES = (".txt", ".md", ".pdf", ".docx")
MAX_PDF_PAGES = 1000
PANDOC_TIMEOUT_SECONDS = 60
PANDOC_MEMORY = "512m"                   # pandoc's own heap limit; it exits instead of growing past this
# A .docx is a zip. These bound what one may unpack to, whatever its size on the wire.
MAX_DOCX_UNPACKED_BYTES = 40 * 1024 * 1024
MAX_DOCX_TEXT_BYTES = 12 * 1024 * 1024    # the XML inside: the text itself, which is what the reader has to walk
MAX_DOCX_PARTS = 2000
_CHUNK = 1024 * 1024


def clean_filename(name: Optional[str]) -> str:
    base = os.path.basename((name or "upload").replace("\\", "/"))
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip() or "upload"
    return base[:200]


def check_text_length(text: str) -> str:
    limit = get_settings().max_document_chars
    if len(text) > limit:
        raise HTTPException(413, f"The document is too long ({len(text):,} characters). The limit is {limit:,}.")
    return text


async def read_upload(file: UploadFile, allowed: tuple[str, ...] = DOCUMENT_TYPES) -> tuple[str, str]:
    """Returns (file name, extracted text). Raises HTTPException for anything unacceptable."""
    name = clean_filename(file.filename)
    suffix = Path(name).suffix.lower()
    if suffix not in allowed:
        kinds = ", ".join(allowed)
        hint = " Save it as .docx or PDF first." if suffix == ".doc" else ""
        raise HTTPException(400, f"Unsupported file type: {suffix or 'none'}. Upload one of: {kinds}.{hint}")

    limit = get_settings().max_upload_mb * 1024 * 1024
    data = bytearray()
    while True:
        chunk = await file.read(_CHUNK)
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > limit:
            raise HTTPException(413, f"The file is larger than the {get_settings().max_upload_mb} MB limit.")
    if not data:
        raise HTTPException(400, "The uploaded file is empty.")

    # Reading a PDF or a Word file can take seconds: do it on a worker thread so other requests keep being served.
    text = await run_in_threadpool(extract_text, bytes(data), suffix)
    return name, check_text_length(text)


def extract_text(data: bytes, suffix: str) -> str:
    if suffix in (".txt", ".md"):
        if b"\x00" in data[:8192]:
            raise HTTPException(400, "That file is not plain text.")
        return data.decode("utf-8", errors="ignore")

    if suffix == ".pdf":
        if not data.lstrip()[:5].startswith(b"%PDF"):
            raise HTTPException(400, "That file is not a valid PDF.")
        return _with_temp_file(data, suffix, _pdf_text)

    if suffix == ".docx":
        if not data.startswith(b"PK"):
            raise HTTPException(400, "That file is not a valid Word (.docx) document.")
        _check_docx_size(data)
        return _with_temp_file(data, suffix, _docx_text)

    raise HTTPException(400, f"Unsupported file type: {suffix}")


def _check_docx_size(data: bytes) -> None:
    """Refuse a Word file built to unpack into far more than it weighs, before anything unpacks it."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            parts = archive.infolist()
    except (zipfile.BadZipFile, ValueError, OSError):
        raise HTTPException(400, "That file is not a valid Word (.docx) document.") from None
    markup = sum(part.file_size for part in parts if part.filename.lower().endswith((".xml", ".rels")))
    if (len(parts) > MAX_DOCX_PARTS or markup > MAX_DOCX_TEXT_BYTES
            or sum(part.file_size for part in parts) > MAX_DOCX_UNPACKED_BYTES):
        raise HTTPException(413, "That Word document is too large to read once unpacked. "
                                 "Save it as a PDF, or paste the text instead.")


def _with_temp_file(data: bytes, suffix: str, reader) -> str:
    path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(data)
            path = tmp.name
        return reader(path)
    finally:
        if path and os.path.exists(path):
            os.unlink(path)


def _pdf_text(path: str) -> str:
    from pypdf import PdfReader
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise HTTPException(400, "That PDF is password-protected. Remove the password and upload it again.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise HTTPException(413, f"That PDF has more than {MAX_PDF_PAGES} pages.")
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "That PDF could not be read. It may be damaged.") from None


def _docx_text(path: str) -> str:
    try:
        # Fixed command, no shell; pandoc runs sandboxed on a temp file we wrote.
        result = subprocess.run(["pandoc", "+RTS", f"-M{PANDOC_MEMORY}", "-RTS", "--sandbox", path, "-t", "plain"],  # noqa: S603,S607
                                capture_output=True, text=True, timeout=PANDOC_TIMEOUT_SECONDS)
    except FileNotFoundError:
        raise HTTPException(500, "Word documents cannot be read on this server (pandoc is not installed).") from None
    except subprocess.TimeoutExpired:
        raise HTTPException(400, "That Word document took too long to read.") from None
    if result.returncode != 0:
        raise HTTPException(400, "That Word document could not be read. It may be damaged.")
    return result.stdout
