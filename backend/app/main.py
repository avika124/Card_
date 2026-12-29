"""ComplyLine API.

Run locally:
  uvicorn backend.app.main:app --reload --port 8000
"""
import logging
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from backend.app.platform.config import REPO_ROOT

load_dotenv(REPO_ROOT / ".env")

from backend.app import registry  # noqa: E402,F401  (registers the background jobs)
from backend.app.compliance.api import router as compliance_router  # noqa: E402
from backend.app.compliance.jobs import requeue_lost_analyses  # noqa: E402
from backend.app.documents.api import router as documents_router  # noqa: E402
from backend.app.identity.api import router as identity_router  # noqa: E402
from backend.app.identity.repo import bootstrap_users  # noqa: E402
from backend.app.identity.security_api import router as security_router  # noqa: E402
from backend.app.market.api import router as market_router  # noqa: E402
from backend.app.offers.api import router as offers_router  # noqa: E402
from backend.app.platform import db, jobs, legacy_import  # noqa: E402
from backend.app.platform.api import router as platform_router  # noqa: E402
from backend.app.platform.config import get_settings  # noqa: E402
from backend.app.platform.logs import configure_logging  # noqa: E402
from backend.app.pricing.api import router as pricing_router  # noqa: E402
from backend.app.regulations.api import router as regulations_router  # noqa: E402

log = logging.getLogger("complyline.api")
VERSION = "2.0.0"


def prepare_data() -> None:
    """Bring the database up to date, carry over data from the previous version of
    the app if there is any, and make sure the first accounts exist."""
    db.migrate()
    legacy_import.copy_from_sqlite_file()   # only when moving from the SQLite file to Postgres
    legacy_import.run()
    bootstrap_users()
    jobs.ensure_schedules()
    requeue_lost_analyses(older_than_seconds=0)   # nothing else is running yet, so none is merely in flight


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    prepare_data()
    worker = None
    if settings.embedded_worker != "off":
        # Without a separate worker service the API runs the background jobs itself.
        worker = jobs.Worker(kind="embedded")
        worker.start_in_background()
    log.info("api started", extra={"env": settings.env, "database": "sqlite" if settings.is_sqlite else "postgres",
                                   "embedded_worker": settings.embedded_worker})
    yield
    if worker:
        worker.stop()


def create_app() -> FastAPI:
    settings = get_settings()   # fails here, at start-up, if the service is misconfigured
    configure_logging()
    app = FastAPI(
        title="ComplyLine API", version=VERSION, lifespan=lifespan,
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

    @app.exception_handler(OperationalError)
    async def _database_unavailable(request: Request, error: OperationalError):
        log.error("database unavailable during %s %s: %s", request.method, request.url.path, error)
        return JSONResponse({"detail": "The service is temporarily unavailable. Please try again in a moment."},
                            status_code=503, headers={"Retry-After": "10"})

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, error: Exception):
        log.error("unhandled error during %s %s", request.method, request.url.path, exc_info=error)
        return JSONResponse({"detail": "Something went wrong on the server. The error has been logged."},
                            status_code=500)

    @app.get("/")
    def root():
        return {"name": "ComplyLine API", "version": VERSION, "docs": "/docs" if settings.enable_api_docs else None}

    for router in (platform_router, identity_router, security_router, documents_router, compliance_router, regulations_router,
                   pricing_router, market_router, offers_router):
        app.include_router(router)
    return app


app = create_app()
