"""The only way the service reads pages from the internet.

Every outbound fetch goes through fetch(), which refuses anything that is not
a public https address, so a URL typed into the app cannot be used to reach
internal services (server-side request forgery). Redirects are followed by
hand so each hop is checked too, and the response size is capped.
"""
from __future__ import annotations

import ipaddress
import socket
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urljoin, urlsplit

import requests

DEFAULT_TIMEOUT = 25
DEFAULT_MAX_BYTES = 8 * 1024 * 1024
MAX_REDIRECTS = 5
TOTAL_TIMEOUT_FACTOR = 3        # the whole fetch may take this many times the per-wait timeout
# Addresses that reach a private network through a translating gateway although they look public.
_TRANSLATED = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
_BLOCKED_SUFFIXES = (".local", ".localhost", ".internal", ".lan", ".home", ".corp", ".intranet")


class FetchError(Exception):
    """kind is one of: refused, blocked, http, timeout, network, too_large."""

    def __init__(self, kind: str, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status


@dataclass(frozen=True)
class Page:
    url: str
    status: int
    body: bytes
    content_type: str

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


def _uses_proxy(url: str) -> bool:
    try:
        return bool(requests.utils.get_environ_proxies(url, no_proxy=None).get("https"))
    except Exception:
        return False


def check_url(url: str) -> str:
    """Return the URL if it is safe to fetch, otherwise raise FetchError('refused')."""
    if not isinstance(url, str) or len(url) > 2000:
        raise FetchError("refused", "refused: not a valid web address")
    parts = urlsplit(url.strip())
    if parts.scheme.lower() != "https":
        raise FetchError("refused", "refused: only https URLs are fetched")
    if parts.username or parts.password:
        raise FetchError("refused", "refused: web addresses with embedded sign-in details are not fetched")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise FetchError("refused", "refused: the web address has no host name")
    try:
        port = parts.port
    except ValueError:
        raise FetchError("refused", "refused: not a valid web address") from None
    if port not in (None, 443):
        raise FetchError("refused", "refused: only the standard https port is fetched")
    if host == "localhost" or host.endswith(_BLOCKED_SUFFIXES):
        raise FetchError("refused", "refused: internal addresses are not fetched")

    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        if "." not in host:
            raise FetchError("refused", "refused: internal addresses are not fetched") from None
        try:
            infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            addresses = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]
        except socket.gaierror:
            if _uses_proxy(url):
                return url.strip()      # name resolution happens at the egress proxy, which enforces its own policy
            raise FetchError("refused", "refused: the host name could not be resolved") from None
    if not addresses or any(not address.is_global or any(address in block for block in _TRANSLATED if address.version == 6)
                            for address in addresses):
        raise FetchError("refused", "refused: internal addresses are not fetched")
    return url.strip()


def fetch(url: str, *, headers: Optional[dict] = None, timeout: int = DEFAULT_TIMEOUT,
          max_bytes: int = DEFAULT_MAX_BYTES, retries: int = 2) -> Page:
    """GET a public https page. Raises FetchError; never returns a partial page.

    `timeout` bounds each wait for the server. The whole fetch, retries included, is bounded as well
    (three times that): a server that sends a byte now and then never trips the first limit, and
    would otherwise hold a worker for as long as it liked."""
    last: Optional[FetchError] = None
    deadline = time.monotonic() + timeout * TOTAL_TIMEOUT_FACTOR
    for attempt in range(retries + 1):
        try:
            return _fetch_once(url, headers or {}, timeout, max_bytes, deadline)
        except FetchError as error:
            if error.kind not in ("timeout", "network"):
                raise
            last = error
        if attempt < retries:
            if time.monotonic() + 2 ** attempt >= deadline:
                break
            time.sleep(2 ** attempt)
    assert last is not None
    raise last


def _fetch_once(url: str, headers: dict, timeout: int, max_bytes: int, deadline: Optional[float] = None) -> Page:
    current = check_url(url)
    with requests.Session() as session:
        for _ in range(MAX_REDIRECTS + 1):
            try:
                resp = session.request("GET", current, headers=headers, timeout=timeout,
                                       allow_redirects=False, stream=True)
            except requests.exceptions.Timeout:
                raise FetchError("timeout", f"timed out after {timeout}s") from None
            except requests.exceptions.RequestException as error:
                raise FetchError("network", f"fetch failed: {type(error).__name__}") from None

            try:
                if resp.is_redirect or resp.is_permanent_redirect:
                    target = resp.headers.get("Location", "")
                    current = check_url(urljoin(current, target))
                    continue
                if resp.status_code in (401, 403, 429):
                    raise FetchError("blocked", f"blocked by the site (HTTP {resp.status_code})", resp.status_code)
                if resp.status_code >= 400:
                    raise FetchError("http", f"page not available (HTTP {resp.status_code})", resp.status_code)

                chunks, size = [], 0
                try:
                    for chunk in resp.iter_content(64 * 1024):
                        size += len(chunk)
                        if deadline is not None and time.monotonic() > deadline:
                            raise FetchError("timeout", "the page was sent too slowly to read")
                        if size > max_bytes:
                            raise FetchError("too_large", f"page larger than {max_bytes // (1024 * 1024)} MB cap")
                        chunks.append(chunk)
                except requests.exceptions.Timeout:
                    raise FetchError("timeout", f"timed out after {timeout}s") from None
                except requests.exceptions.RequestException as error:
                    raise FetchError("network", f"fetch failed: {type(error).__name__}") from None
                return Page(url=current, status=resp.status_code, body=b"".join(chunks),
                            content_type=resp.headers.get("Content-Type", ""))
            finally:
                resp.close()
    raise FetchError("refused", "refused: too many redirects")


def post_form(url: str, data: dict, *, auth: Optional[tuple] = None, timeout: int = 15,
              max_bytes: int = 1024 * 1024) -> Page:
    """POST a form to a public https address and return the reply, whatever its status.

    Used to exchange a sign-in code with an identity provider. The same address rules apply
    as for fetch(); a redirect is refused rather than followed, so the form (which carries
    a secret) can only ever go to the address that was checked.
    """
    target = check_url(url)
    try:
        with requests.Session() as session:
            resp = session.request("POST", target, data=data, auth=auth, timeout=timeout, allow_redirects=False,
                                   stream=True, headers={"Accept": "application/json"})
            try:
                if resp.is_redirect or resp.is_permanent_redirect:
                    raise FetchError("refused", "refused: the address answered with a redirect")
                body = resp.raw.read(max_bytes + 1, decode_content=True) if resp.raw is not None else resp.content
                if len(body) > max_bytes:
                    raise FetchError("too_large", "the reply was larger than expected")
                return Page(url=target, status=resp.status_code, body=body,
                            content_type=resp.headers.get("Content-Type", ""))
            finally:
                resp.close()
    except requests.exceptions.Timeout:
        raise FetchError("timeout", f"timed out after {timeout}s") from None
    except requests.exceptions.RequestException as error:
        raise FetchError("network", f"request failed: {type(error).__name__}") from None
