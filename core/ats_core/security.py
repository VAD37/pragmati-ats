"""Roles and abuse limits. The role cookie is `<role>.<hmac>`; anything else is a `viewer` (read-only).

Demo: every tenant role is a plain choice at POST /api/session, with no code (DECISIONS 15 Dec, "open role switching").
What bounds the ops roles now: RLS per role, per-IP rate limits on every state-changing ops route, the tenant AI cap
(AI_BUDGET_USD, which approved allowance requests cannot lift) and ATS_AUTOMATED_AI=off on live.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import time
from collections import defaultdict, deque
from hashlib import sha256

from fastapi import Request

VIEWER = "viewer"
PUBLIC = "public"  # the role of anonymous exports: no restricted tier
OPS_ROLES = ("fde", "admin")  # money and demo-state routes stay limited to these roles; picking one needs no code
_same = hmac.compare_digest  # bound at import: a test that patches hmac.compare_digest for another module never sees cookie checks
_FALLBACK_KEY = secrets.token_hex(32)  # no APP_SECRET_KEY: cookies die with the process, never forgeable


def _key() -> bytes:
    return (os.environ.get("APP_SECRET_KEY") or _FALLBACK_KEY).encode()


def derived_key(label: str) -> bytes:
    """A key for one purpose (`webhook`, ...) derived from APP_SECRET_KEY, so cookies and webhooks never share a key.
    No APP_SECRET_KEY: derived from the per-process random key, never from a constant."""
    return hmac.new(_key(), f"ats:{label}:v1".encode(), sha256).digest()


def sign_role(role: str) -> str:
    return f"{role}.{hmac.new(_key(), role.encode(), sha256).hexdigest()[:32]}"


def verify_role(cookie: str | None) -> str | None:
    """The role in a signed cookie, else None. Never raises: a cookie with non-ASCII bytes (cookie tossing) is just not valid."""
    if not cookie or "." not in cookie:
        return None
    role, sig = cookie.rsplit(".", 1)
    try:
        return role if _same(sig.encode("ascii"), sign_role(role).rsplit(".", 1)[1].encode("ascii")) else None
    except (UnicodeError, TypeError, ValueError):
        return None


def client_ip(request: Request) -> str:
    h = request.headers
    return (h.get("cf-connecting-ip") or (h.get("x-forwarded-for") or "").split(",")[0].strip()
            or (request.client.host if request.client else "?"))


def is_https(request: Request) -> bool:
    """True when the visitor's browser talks HTTPS. Behind Cloudflare the tunnel and Caddy hop is plain HTTP and Caddy rewrites
    X-Forwarded-Proto to `http`, so the edge's `CF-Visitor: {"scheme":"https"}` (passed through untouched) or an https
    PUBLIC_URL also count. A spoofed header only makes the sender's own cookie Secure."""
    h = request.headers
    return (request.url.scheme == "https" or h.get("x-forwarded-proto", "").split(",")[0].strip() == "https"
            or '"https"' in h.get("cf-visitor", "") or os.environ.get("PUBLIC_URL", "").startswith("https://"))


def set_cookie(response, request: Request, name: str, value: str) -> None:
    """Every app cookie: HttpOnly, SameSite=Lax, path /, Secure whenever the visitor is on HTTPS."""
    response.set_cookie(name, value, httponly=True, samesite="lax", path="/", secure=is_https(request))


def mask_email(addr):
    """r***@e***.example: who got a link without the address a recruiter typed (for roles that may not read addresses)."""
    if not isinstance(addr, str) or "@" not in addr:
        return addr
    local, domain = addr.rsplit("@", 1)
    host, _, tld = domain.rpartition(".")
    return f"{local[:1]}***@{(host[:1] + '***.' + tld) if host else domain}"


# ---- request body caps (H1): the API is safe without the proxy ---------------------------------------------------
KB = 1024
BODY_DEFAULT = 64 * KB  # every JSON route: the largest real body (a send with recipients, a band reason) is a few KB
BODY_JOB_TEXT = 256 * KB  # POST /api/jobs and /api/jobs/draft carry the pasted job text (20,000 characters, up to 4 bytes each)
UPLOAD_OVERHEAD = 2 * KB * KB  # multipart boundaries and headers on top of the tenant's intake.max_total_mb
_UPLOAD_PATH = re.compile(r"^/api/jobs/[^/]+/cvs/?$")


def body_caps(upload_bytes: int):
    """`limit_for` for BodyLimit: the CV upload gets the tenant's own total (plus multipart overhead), job text 256 KB, the rest 64 KB.
    deploy/Caddyfile sets the same caps at the proxy."""
    def cap(path: str, method: str) -> int:
        if _UPLOAD_PATH.match(path):
            return upload_bytes + UPLOAD_OVERHEAD
        if path.rstrip("/") in ("/api/jobs", "/api/jobs/draft"):
            return BODY_JOB_TEXT
        return BODY_DEFAULT
    return cap


class BodyLimit:
    """Pure ASGI middleware, outermost: refuses a request body over its route's cap with 413 before any route reads it.

    `limit_for(path, method)` gives the cap in bytes. A declared Content-Length over the cap is refused at once. A body with no
    length (chunked) is read up to the cap before the app sees it when the cap is small (<= 1 MB), so a route that swallows read
    errors can never run on a cut body; on a large cap (the CV upload) the bytes are counted as the form parser reads them and
    the read fails with 413 past the cap (Starlette spools files to disk only after this check lets the bytes through)."""

    BUFFER_MAX = 1024 * KB

    def __init__(self, app, limit_for):
        self.app, self.limit_for = app, limit_for

    @staticmethod
    async def _refuse(send, limit: int):
        body = json.dumps({"detail": f"request body too large: at most {limit // KB} KB"}).encode()
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"connection", b"close")]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)
        limit = int(self.limit_for(scope.get("path") or "", scope.get("method") or ""))
        cl = next((v for k, v in scope.get("headers") or [] if k == b"content-length"), None)
        if cl is not None and (not cl.strip().isdigit() or int(cl) > limit):
            return await self._refuse(send, limit)
        if limit <= self.BUFFER_MAX:  # small cap: read it all first (bounded), then hand the app one message
            chunks, n = [], 0
            while True:
                m = await receive()
                if m["type"] != "http.request":
                    return  # client went away
                n += len(m.get("body") or b"")
                if n > limit:
                    return await self._refuse(send, limit)
                chunks.append(m.get("body") or b"")
                if not m.get("more_body"):
                    break
            done = False

            async def replay():
                nonlocal done
                if not done:
                    done = True
                    return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
                return await receive()

            return await self.app(scope, replay, send)
        seen = 0

        async def counted():
            nonlocal seen
            m = await receive()
            if m["type"] == "http.request":
                seen += len(m.get("body") or b"")
                if seen > limit:
                    from fastapi import (
                        HTTPException,  # raised inside the route's form read: the app answers 413
                    )

                    raise HTTPException(413, f"request body too large: at most {limit // (KB * KB)} MB")
            return m

        return await self.app(scope, counted, send)


def demo_role(tenant) -> str:
    """The role a fresh visitor gets: the tenant's default_role when it can write, else its recruiter role."""
    d = tenant.default_role
    if d in tenant.roles:
        return d
    return "recruiter" if "recruiter" in tenant.roles else (tenant.roles[0] if tenant.roles else VIEWER)


class RateLimit:
    """Sliding window per key, in memory (one process per tenant)."""

    def __init__(self, n: int, per_s: float):
        self.n, self.per_s, self.hits = n, per_s, defaultdict(deque)

    def allow(self, key: str) -> bool:
        now, q = time.monotonic(), self.hits[key]
        while q and now - q[0] > self.per_s:
            q.popleft()
        if len(q) >= self.n:
            return False
        q.append(now)
        if len(self.hits) > 5000:  # forget idle keys
            for k in [k for k, v in self.hits.items() if not v or now - v[-1] > self.per_s]:
                self.hits.pop(k, None)
        return True

    def full(self, key: str) -> bool:
        """True while `key` has used its n hits in the window (a peek: records nothing)."""
        now, q = time.monotonic(), self.hits.get(key)
        return bool(q) and sum(1 for t in q if now - t <= self.per_s) >= self.n


# What the browser may report. Every prop has a validator; the server builds the sentence and sets source=ui.
def _int(lo, hi):
    return lambda v: isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _enum(*vals):
    return lambda v: v in vals


def _slug(n):
    import re
    rx = re.compile(rf"^[A-Za-z0-9_.-]{{1,{n}}}$")
    return lambda v: isinstance(v, str) and bool(rx.match(v))


_bool = lambda v: isinstance(v, bool)
UI_EVENTS: dict[str, dict] = {
    "inspector.toggled": {"open": _bool, "reset": _bool},
    "core.viewed": {"pct": _int(0, 100)},
    "reason.opened": {"cv_id": _int(1, 10**9)},
    "span.opened": {"cv_id": _int(1, 10**9), "line_id": _slug(24)},
    "ai_input.opened": {"cv_id": _int(1, 10**9)},
    "band.viewed": {"job_id": _slug(40), "band": _enum("A", "B", "C", "D"), "n": _int(0, 100000), "rows": _int(0, 100000)},
    "rating.given": {"score": _int(1, 5), "screen": _enum("ranked", "evidence", "shortlist", "guest", "inspector", "core")},
    "guardrail.shown": {"kind": _enum("cost_modal"), "job_id": _slug(40)},
}


def clean_ui_event(name, props) -> dict | None:
    """Validated props for a whitelisted UI event, or None when anything is off (unknown name, key, type, length)."""
    spec = UI_EVENTS.get(name) if isinstance(name, str) else None
    if spec is None or not isinstance(props, dict):
        return None
    if len(props) > len(spec) or any(k not in spec or not spec[k](v) for k, v in props.items()):
        return None
    return dict(props)
