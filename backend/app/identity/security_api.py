"""Administrator routes for sign-in and security: the single sign-on connection, the
settings in force, and the evidence pack."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from backend.app.accuracy import repo as accuracy_runs
from backend.app.identity import repo, sso
from backend.app.identity.deps import require_roles, sanitize_user
from backend.app.identity.schemas import SSOConnectionRequest, SSOTestRequest
from backend.app.platform import audit, db, evidence
from backend.app.platform.audit import log_action
from backend.app.platform.config import get_settings
from backend.app.platform.limits import client_ip
from backend.app.platform.security import MIN_PASSWORD_LENGTH
from backend.app.regulations import kb

router = APIRouter(prefix="/api/admin", tags=["security"])
admin = require_roles("admin")


_ip = client_ip


@router.get("/sso")
def get_sso(user: dict = Depends(admin)):
    return sso.public_view(sso.get_connection(user["org_id"]))


@router.post("/sso")
def save_sso(body: SSOConnectionRequest, request: Request, user: dict = Depends(admin)):
    try:
        saved = sso.save_connection(user["org_id"], issuer=body.issuer, client_id=body.client_id,
                                    client_secret=body.client_secret, domains=body.domains,
                                    default_role=body.default_role, enabled=body.enabled, required=body.required,
                                    by=user["id"])
    except sso.SSOError as error:
        raise HTTPException(error.status, error.message) from None
    log_action(user["id"], user["email"], "sso_connection_saved", "sso", user["org_id"], ip=_ip(request),
               detail=f"issuer {saved['issuer']}; domains {', '.join(saved['domains'])}; new people start as "
                      f"{saved['default_role']}; {'on' if saved['enabled'] else 'off'}; "
                      f"{'required' if saved['required'] else 'optional'}"
                      f"{'; client secret replaced' if body.client_secret.strip() else ''}")
    return sso.public_view(saved)


@router.delete("/sso")
def delete_sso(request: Request, user: dict = Depends(admin)):
    if not sso.delete_connection(user["org_id"]):
        raise HTTPException(404, "No company sign-in is set up.")
    log_action(user["id"], user["email"], "sso_connection_removed", "sso", user["org_id"], ip=_ip(request))
    return sso.public_view(None)


@router.post("/sso/test")
def test_sso(body: SSOTestRequest, user: dict = Depends(admin)):
    return sso.check(body.issuer)


def _settings_in_force(org_id: str) -> dict:
    settings = get_settings()
    connection = sso.public_view(sso.get_connection(org_id))
    return {
        "passwords": {
            "minimum_length": MIN_PASSWORD_LENGTH, "stored_as": "Argon2id hash",
            "rules": "At least the minimum length; not the email address, the product name or a common password.",
        },
        "sign_in": {
            "session_length_hours": settings.session_ttl_hours,
            "lockout_after_failed_attempts": settings.login_max_failures,
            "lockout_window_minutes": settings.login_window_minutes,
            "sessions_end_on": "password change, password reset by an administrator, deactivation",
        },
        "single_sign_on": {key: connection.get(key) for key in
                           ("configured", "issuer", "domains", "default_role", "enabled", "required")},
        "organisation_separation": db.isolation_status(),
        "review": {"second_person_required": settings.second_person_review,
                   "decisions_wait_for_analysis": True},
        "audit_log": {"append_only": True, "sealed": "SHA-256 hash chain per organisation"},
        "transport": {
            "https_required": settings.is_production, "browser_origins_allowed": list(settings.frontend_origins),
            "api_headers": ["Strict-Transport-Security", "X-Content-Type-Options: nosniff", "X-Frame-Options: DENY",
                            "Referrer-Policy", "Cache-Control: no-store"],
        },
        "environment": "production" if settings.is_production else "development",
        "database": "SQLite file" if settings.is_sqlite else "PostgreSQL",
    }


@router.get("/security")
def security_overview(user: dict = Depends(admin)):
    """What protects this organisation's data, as configured right now."""
    return {"settings": _settings_in_force(user["org_id"]), "audit_chain": audit.verify_chain(user["org_id"]),
            "sso": sso.public_view(sso.get_connection(user["org_id"]))}


def _latest_accuracy(org_id: str):
    run = accuracy_runs.latest_finished(org_id)
    if not run:
        return None
    return {"run_at": run["started_at"], "set_version": run["set_version"], "model": run["model"],
            "regulation_library_loaded": bool(run["library_loaded"]), "summary": run["summary"],
            "documents": [{"document": result["title"], "status": result["status"],
                           "planted_problems": [{"problem": problem["what"], "rule": problem["citation"],
                                                 "caught": problem["caught"], "rated": problem.get("severity")}
                                                for problem in result["problems"]],
                           "false_alarms": [finding["issue"] for finding in result["false_alarms"]]}
                          for result in run["results"] or []]}


@router.get("/evidence-pack")
def evidence_pack(request: Request, days: int = 90, user: dict = Depends(admin)):
    """A ZIP for an auditor: the sealed audit log for the period, who has access, the settings in force."""
    days = max(1, min(int(days), 366))
    log_action(user["id"], user["email"], "evidence_pack_exported", "evidence", user["org_id"],
               detail=f"last {days} days", ip=_ip(request))
    people = [sanitize_user(person) for person in repo.get_users(user["org_id"])]
    pack = evidence.build(
        organisation=user.get("company") or "", org_id=user["org_id"], prepared_by=user["email"], days=days,
        since=db.now() - timedelta(days=days), people=people, settings_in_force=_settings_in_force(user["org_id"]),
        sources=kb.list_sources(user["org_id"]), accuracy=_latest_accuracy(user["org_id"]))
    name = f"complyline-evidence-{db.now():%Y-%m-%d}.zip"
    return Response(pack, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
