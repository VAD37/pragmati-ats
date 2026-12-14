"""Roles and abuse limits. The role cookie is `<role>.<hmac>`; anything else is a `viewer` (read-only).

Ops roles (fde, admin) and every role that reads a restricted tier need the ops code once, at POST /api/session.
Recruiter-type roles are free (the demo needs them); RLS still applies to them.
"""
from __future__ import annotations

import hmac
import os
import secrets
import time
from collections import defaultdict, deque
from hashlib import sha256

from fastapi import Request

VIEWER = "viewer"
PUBLIC = "public"  # the role of anonymous exports: no restricted tier
FREE_ROLES = {VIEWER, "recruiter", "branch_manager", "pod_lead", "risk_committee"}
OPS_ROLES = ("fde", "admin")
_FALLBACK_KEY = secrets.token_hex(32)  # no APP_SECRET_KEY: cookies die with the process, never forgeable


def _key() -> bytes:
    return (os.environ.get("APP_SECRET_KEY") or _FALLBACK_KEY).encode()


def sign_role(role: str) -> str:
    return f"{role}.{hmac.new(_key(), role.encode(), sha256).hexdigest()[:32]}"


def verify_role(cookie: str | None) -> str | None:
    if not cookie or "." not in cookie:
        return None
    role, sig = cookie.rsplit(".", 1)
    return role if hmac.compare_digest(sig, sign_role(role).rsplit(".", 1)[1]) else None


def needs_ops_code(role: str) -> bool:
    return role not in FREE_ROLES


def ops_code_ok(given) -> bool:
    want = os.environ.get("ATS_OPS_CODE") or ""
    return bool(want) and isinstance(given, str) and hmac.compare_digest(given.encode(), want.encode())


def client_ip(request: Request) -> str:
    h = request.headers
    return (h.get("cf-connecting-ip") or (h.get("x-forwarded-for") or "").split(",")[0].strip()
            or (request.client.host if request.client else "?"))


def is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"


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
