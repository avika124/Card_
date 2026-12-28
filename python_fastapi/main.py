"""
python_fastapi/main.py — ComplyLine REST API

Full authenticated backend for the Credit Card Compliance Platform:
auth/sessions, submissions & review workflow, company memory, regulatory
knowledge base training, regulatory change monitoring, analytics, audit log.

Run:
  uvicorn python_fastapi.main:app --reload --port 8000
Docs at http://localhost:8000/docs
"""
import sys
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from core.database import init_db
from core.settings import get_settings
from python_fastapi.routers import (
    auth as auth_router,
    submissions as submissions_router,
    memory as memory_router,
    kb as kb_router,
    reg_monitor as reg_monitor_router,
    analytics as analytics_router,
    notifications as notifications_router,
    audit as audit_router,
    settings as settings_router,
    revenue as revenue_router,
)

settings = get_settings()   # fails here, at start-up, if the service is misconfigured

app = FastAPI(
    title="ComplyLine Compliance Platform API", version="1.0.0",
    docs_url="/docs" if settings.enable_api_docs else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.enable_api_docs else None,
)


@app.middleware("http")
async def _limits_and_headers(request: Request, call_next):
    """Refuse oversized requests before they are read, and set safe response headers."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > settings.max_request_mb * 1024 * 1024:
        return JSONResponse({"detail": f"Request is larger than the {settings.max_request_mb} MB limit."},
                            status_code=413)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


# Only the sites listed in FRONTEND_ORIGIN may call the API from a browser. Sessions
# travel in the Authorization header, not in cookies, so credentials are not allowed.
# FRONTEND_ORIGIN_REGEX is an opt-in for preview sites of one named project.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.frontend_origins),
    allow_origin_regex=settings.frontend_origin_regex,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,
)


@app.on_event("startup")
def _startup():
    init_db()


@app.get("/")
def root():
    return {"name": "ComplyLine API", "version": "1.0.0", "docs": "/docs" if settings.enable_api_docs else None}


app.include_router(auth_router.router)
app.include_router(submissions_router.router)
app.include_router(memory_router.router)
app.include_router(kb_router.router)
app.include_router(reg_monitor_router.router)
app.include_router(analytics_router.router)
app.include_router(notifications_router.router)
app.include_router(audit_router.router)
app.include_router(settings_router.router)
app.include_router(revenue_router.router)
