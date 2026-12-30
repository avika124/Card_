"""The request-size limit, enforced on the bytes that actually arrive, and the caller's address."""
import ipaddress
import json

from fastapi import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse


class BodyLimit:
    """
    Refuses a request whose body is larger than the limit.

    A declared Content-Length over the limit is refused before anything is read. A body sent without
    a length (chunked), or with a false one, is counted as it arrives and cut off at the limit: without
    that, anyone could make the service hold an arbitrarily large upload in memory, signed in or not.
    """

    def __init__(self, app, max_bytes: int, message: str):
        self.app, self.max_bytes, self.message = app, max_bytes, message

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope.get("headers") or []).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            await JSONResponse({"detail": self.message}, status_code=413)(scope, receive, send)
            return

        seen, over, answered = 0, False, False

        async def counted():
            nonlocal seen, over
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body") or b"")
                if seen > self.max_bytes:
                    over = True
                    # Stops whatever is reading the body. What the app makes of that does not matter:
                    # the answer below replaces its own.
                    raise HTTPException(413, self.message)
            return message

        async def answer():
            nonlocal answered
            if answered:
                return
            answered = True
            body = json.dumps({"detail": self.message}).encode()
            await send({"type": "http.response.start", "status": 413,
                        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                                    (b"connection", b"close")]})
            await send({"type": "http.response.body", "body": body})

        async def guarded(message):
            if not over:
                await send(message)
            elif message["type"] == "http.response.start":
                await answer()

        try:
            await self.app(scope, counted, guarded)
        except Exception:
            if not over:
                raise
        if over:
            await answer()


def _address(value: str) -> str:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return ""


def client_ip(request: Request) -> str:
    """
    The address a request came from, for the sign-in limits and the audit log. Always a real IP address or "".

    By default this is what the web server reports. Behind a hosting edge that passes along whatever
    X-Forwarded-For the caller sent, that value can be chosen by the caller; set CLIENT_IP_HEADER to a
    header the edge itself overwrites (for example CF-Connecting-IP) and that header is used instead.
    """
    from backend.app.platform.config import get_settings

    header = get_settings().client_ip_header
    if header:
        named = _address(request.headers.get(header, ""))
        if named:
            return named
    return _address(request.client.host) if request.client else ""
