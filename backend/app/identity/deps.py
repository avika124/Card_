"""Signed session tokens and the signed-in user.

A token carries the user's token_version. Changing or resetting a password, or
deactivating the account, raises that version, which ends every older session.
"""
import time

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.app.identity import repo
from backend.app.platform import tenancy
from backend.app.platform.config import get_settings

ALGORITHM = "HS256"
PASSWORD_CHANGE_REQUIRED = "password_change_required"  # noqa: S105 (an error code, not a password)
# What an account that must change its password is still allowed to call.
_ALLOWED_WHILE_CHANGE_REQUIRED = ("/api/auth/me", "/api/auth/change-password", "/api/auth/logout")
_PRIVATE_FIELDS = ("password_hash", "salt", "token_version", "sso_subject", "auth_method")

bearer_scheme = HTTPBearer(auto_error=False)


def sanitize_user(user: dict) -> dict:
    clean = {k: v for k, v in user.items() if k not in _PRIVATE_FIELDS}
    clean["must_change_password"] = bool(user.get("must_change_password"))
    # How this person can sign in: with a password, through the company's identity provider, or both.
    ways = [name for name, has in (("password", user.get("password_hash")), ("sso", user.get("sso_subject"))) if has]
    clean["sign_in"] = "both" if len(ways) == 2 else (ways[0] if ways else user.get("auth_method") or "password")
    return clean


def create_token(user: dict) -> str:
    settings = get_settings()
    issued = int(time.time())
    payload = {
        "sub": user["id"],
        "email": user["email"],
        "role": user["role"],
        "company": user["company"],
        "tv": int(user.get("token_version") or 0),
        "iat": issued,
        "exp": issued + settings.session_ttl_hours * 3600,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def _decode(token: str) -> dict:
    try:
        return jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM],
                          options={"require": ["sub", "exp"]})
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session token.")


def _signed_in_user(path: str, token: str) -> dict:
    payload = _decode(token)
    user = repo.get_user(str(payload["sub"]))
    if not user or not user["is_active"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or deactivated.")
    if int(payload.get("tv", 0)) != int(user["token_version"] or 0):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session ended, please sign in again.")
    if user["must_change_password"] and path not in _ALLOWED_WHILE_CHANGE_REQUIRED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, PASSWORD_CHANGE_REQUIRED)
    return sanitize_user(user)


async def get_current_user(request: Request,
                           creds: HTTPAuthorizationCredentials = Depends(bearer_scheme)) -> dict:
    """The signed-in user. From here on, the request is bound to that user's organisation.

    This is a coroutine on purpose: it runs in the request's own task, so the binding is
    seen by everything the request does afterwards. (A plain function would run in a
    worker thread, and its binding would end with it.)
    """
    if not creds:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated.")
    user = await run_in_threadpool(_signed_in_user, request.url.path, creds.credentials)
    tenancy.bind(user["org_id"])
    return user


def require_roles(*roles: str):
    def _dep(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't have permission to do this.")
        return user
    return _dep


require_reviewer = require_roles(*repo.REVIEWER_ROLES)
