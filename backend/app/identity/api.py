"""Sign-in, sessions and user management."""
import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from backend.app.identity import sso
from backend.app.identity.deps import create_token, get_current_user, require_roles, sanitize_user
from backend.app.identity.repo import (
    DEMO_PASSWORD,
    ROLES,
    EmailTaken,
    clear_failed_logins,
    count_active_admins,
    create_user,
    end_sessions,
    get_user,
    get_user_by_email,
    get_users,
    recent_failed_logins,
    record_login,
    record_login_attempt,
    require_password_change,
    set_password,
    set_user_active,
    unlink_sso,
)
from backend.app.identity.schemas import (
    ChangePasswordRequest,
    CreateUserRequest,
    LoginRequest,
    ResetPasswordRequest,
    SetActiveRequest,
    SSOExchangeRequest,
    SSOStartRequest,
)
from backend.app.platform.audit import log_action
from backend.app.platform.config import get_settings
from backend.app.platform.limits import client_ip
from backend.app.platform.security import burn_time, password_problem, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_BAD_LOGIN = "Invalid email or password."


_client_ip = client_ip


@router.post("/login")
def login(body: LoginRequest, request: Request):
    settings = get_settings()
    email = body.email.strip().lower()
    ip = _client_ip(request)

    too_many = (recent_failed_logins(settings.login_window_minutes, email=email) >= settings.login_max_failures
                or recent_failed_logins(settings.login_window_minutes, ip=ip) >= settings.login_max_failures * 6)
    if too_many:
        log_action(None, email, "login_blocked", ip=ip)
        raise HTTPException(429, f"Too many failed sign-in attempts. Try again in {settings.login_window_minutes} "
                                 "minutes, or ask an administrator to reset your password.")

    user = get_user_by_email(email)
    if user and user["is_active"]:
        matches, needs_rehash = verify_password(body.password, user["password_hash"], user["salt"])
    else:
        burn_time(body.password)
        matches, needs_rehash = False, False

    if not matches:
        record_login_attempt(email, ip, succeeded=False)
        log_action(user["id"] if user else None, email, "login_failed", ip=ip)
        raise HTTPException(401, _BAD_LOGIN)

    if settings.is_production and body.password == DEMO_PASSWORD:
        # That password is printed in the project's documentation. Letting it in, even
        # only to choose a new one, would hand the account to whoever tries it first.
        log_action(user["id"], email, "login_blocked_default_password", ip=ip)
        raise HTTPException(403, "This account still has the default password, so sign-in is blocked. "
                                 "An administrator must reset its password first.")

    if sso.password_sign_in_refused(user):
        # The password was right, so saying why reveals nothing a guesser could use.
        log_action(user["id"], email, "login_blocked_sso_required", ip=ip)
        raise HTTPException(403, "Your organisation signs in with its company account. "
                                 "Choose “Sign in with your company account”.")

    record_login_attempt(email, ip, succeeded=True)
    if needs_rehash:
        set_password(user["id"], body.password, must_change=bool(user["must_change_password"]), end_sessions=False)
    # A password that no longer meets the rules has to be replaced before anything else.
    if settings.is_production and password_problem(body.password, email):
        require_password_change(user["id"])
    record_login(user["id"])
    user = get_user(user["id"])
    log_action(user["id"], user["email"], "login", ip=ip)
    return {"token": create_token(user), "user": sanitize_user(user)}


# ── Single sign-on ──────────────────────────────────────────────────────────

@router.post("/sso/start")
def sso_start(body: SSOStartRequest, request: Request):
    """Where to send this person's browser to sign in at their organisation's identity provider."""
    try:
        return {"url": sso.start(body.email, body.browser_key_hash, _client_ip(request))}
    except sso.SSOError as error:
        if error.status != 404:
            log_action(None, body.email.strip().lower()[:320], "sso_start_failed", detail=error.reason,
                       ip=_client_ip(request))
        raise HTTPException(error.status, error.message) from None


@router.get("/sso/callback", include_in_schema=False)
def sso_callback(request: Request, state: str = "", code: str = "", error: str = ""):
    """The identity provider sends the browser back here. The web app gets a one-time code
    in the address fragment, which browsers never send to a server or write to its logs."""
    app, ip = get_settings().app_base_url, _client_ip(request)
    try:
        done = sso.finish(state, code, error)
    except sso.SSOError as problem:
        log_action(None, None, "sso_login_failed", detail=problem.reason, ip=ip, org_id=problem.org_id)
        return RedirectResponse(f"{app}/sso#error={quote(problem.message)}", status_code=303)
    user = done["user"]
    if done["created"]:
        log_action(user["id"], user["email"], "user_created_by_sso", "user", user["id"],
                   detail=f"role {user['role']}", ip=ip)
    return RedirectResponse(f"{app}/sso#code={quote(done['code'])}", status_code=303)


@router.post("/sso/exchange")
def sso_exchange(body: SSOExchangeRequest, request: Request):
    """The web app swaps its one-time code for a session."""
    ip = _client_ip(request)
    try:
        user = sso.exchange(body.code, body.browser_key)
    except sso.SSOError as error:
        log_action(None, None, "sso_login_failed", detail=error.reason, ip=ip)
        raise HTTPException(error.status, error.message) from None
    record_login(user["id"])
    user = get_user(user["id"])
    log_action(user["id"], user["email"], "login", detail="single sign-on", ip=ip)
    return {"token": create_token(user), "user": sanitize_user(user)}


@router.post("/logout")
def logout(user: dict = Depends(get_current_user)):
    # Signing out ends the session itself, on every device: a copied token stops working too.
    end_sessions(user["id"])
    log_action(user["id"], user["email"], "logout")
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return user


@router.post("/change-password")
def change_password(body: ChangePasswordRequest, request: Request, user: dict = Depends(get_current_user)):
    stored = get_user(user["id"])
    matches, _ = verify_password(body.current_password, stored["password_hash"], stored["salt"])
    if not matches:
        log_action(user["id"], user["email"], "change_password_failed", ip=_client_ip(request))
        raise HTTPException(400, "Your current password is not correct.")
    if body.new_password == body.current_password:
        raise HTTPException(400, "The new password must be different from the current one.")
    problem = password_problem(body.new_password, user["email"])
    if problem:
        raise HTTPException(400, problem)

    set_password(user["id"], body.new_password, must_change=False, end_sessions=True)
    log_action(user["id"], user["email"], "change_password", "user", user["id"], ip=_client_ip(request))
    fresh = get_user(user["id"])
    return {"token": create_token(fresh), "user": sanitize_user(fresh)}


@router.get("/users")
def list_users(user: dict = Depends(require_roles("admin"))):
    return {"users": [sanitize_user(u) for u in get_users(user["org_id"])]}


@router.post("/users")
def add_user(body: CreateUserRequest, user: dict = Depends(require_roles("admin"))):
    email = body.email.strip().lower()
    if not _EMAIL.match(email) or len(email) > 320:
        raise HTTPException(400, "Enter a valid email address.")
    if not body.name.strip():
        raise HTTPException(400, "Enter the person's name.")
    if body.role not in ROLES:
        raise HTTPException(400, f"Role must be one of: {', '.join(ROLES)}.")
    problem = password_problem(body.password, email)
    if problem:
        raise HTTPException(400, problem)
    try:
        # The administrator chose this password, so the new user must replace it at first sign-in.
        uid = create_user(email, body.name.strip(), body.role, user["org_id"], body.department.strip(),
                          body.password, must_change=True)
    except EmailTaken:
        raise HTTPException(400, "A user with that email address already exists.")
    log_action(user["id"], user["email"], "create_user", "user", uid, f"{email} as {body.role}")
    return {"id": uid}


def _managed_user(user_id: str, admin: dict) -> dict:
    target = get_user(user_id)
    if not target or target["org_id"] != admin["org_id"]:
        raise HTTPException(404, "User not found.")
    return target


@router.post("/users/{user_id}/active")
def set_active(user_id: str, body: SetActiveRequest, user: dict = Depends(require_roles("admin"))):
    target = _managed_user(user_id, user)
    if not body.active:
        if target["id"] == user["id"]:
            raise HTTPException(400, "You cannot deactivate your own account.")
        if target["role"] == "admin" and target["is_active"] and count_active_admins(user["org_id"]) <= 1:
            raise HTTPException(400, "At least one administrator must stay active.")
    set_user_active(target["id"], body.active)
    log_action(user["id"], user["email"], "activate_user" if body.active else "deactivate_user",
               "user", target["id"], target["email"])
    return {"ok": True}


@router.post("/users/{user_id}/unlink-sso")
def unlink_company_sign_in(user_id: str, user: dict = Depends(require_roles("admin"))):
    """Forget the provider identity an account is tied to, so the next company sign-in ties it afresh.
    For someone whose account at the provider was re-created."""
    target = _managed_user(user_id, user)
    if not target.get("sso_subject"):
        raise HTTPException(400, "That account is not linked to company sign-in.")
    unlink_sso(target["id"])
    log_action(user["id"], user["email"], "unlink_sso", "user", target["id"], target["email"])
    return {"ok": True}


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: str, body: ResetPasswordRequest, user: dict = Depends(require_roles("admin"))):
    target = _managed_user(user_id, user)
    problem = password_problem(body.password, target["email"])
    if problem:
        raise HTTPException(400, problem)
    # Ends the user's sessions; they must choose their own password at next sign-in.
    set_password(target["id"], body.password, must_change=target["id"] != user["id"], end_sessions=True)
    clear_failed_logins(target["email"])
    log_action(user["id"], user["email"], "reset_password", "user", target["id"], target["email"])
    return {"ok": True}
