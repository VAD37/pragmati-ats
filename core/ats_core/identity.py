"""Optional, deployment-local Cloudflare Access identity for the pilot. No demo cookie fallback."""
from __future__ import annotations

import asyncio
import os
import re
from contextvars import ContextVar
from pathlib import Path
from uuid import UUID

import jwt
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from ats_core.config import Tenant

# Only the private audit columns receive the Access subject. The event actor stays a role.
SUBJECT: ContextVar[UUID | None] = ContextVar("access_subject", default=None)
BOOT = {"/api/session", "/api/tenant", "/api/tenant.js"}
DEMO = {"/api/inspector/fault", "/api/jobs/sample-jd"}
OPTIONS = ("ATS_ACCESS_TEAM", "ATS_ACCESS_AUD", "ATS_PILOT_GRANTS_FILE")


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    subject: UUID
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    role: str
    pod: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")
    audience: str | None = None

    def matches(self, link: dict) -> bool:
        return (self.role == "guest" and self.audience == link.get("audience")
                and self.email.casefold() == (link.get("email") or "").casefold())


class Pilot:
    def __init__(self, tenant: Tenant):
        team, self.audience, path = (os.environ.get(key, "") for key in OPTIONS)
        self.origin = os.environ.get("PUBLIC_URL", "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", team) or not self.audience.strip():
            raise RuntimeError("Pilot requires ATS_ACCESS_TEAM and ATS_ACCESS_AUD")
        if not re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?", self.origin):
            raise RuntimeError("Pilot requires an HTTPS PUBLIC_URL origin without a trailing slash")
        self.issuer = f"https://{team}.cloudflareaccess.com"
        self.keys = jwt.PyJWKClient(f"{self.issuer}/cdn-cgi/access/certs", timeout=5)
        try:
            rows = TypeAdapter(list[Grant]).validate_json(Path(path).read_bytes())
        except (ValueError, OSError):
            raise RuntimeError("Pilot requires a valid ATS_PILOT_GRANTS_FILE") from None
        self.grants = {g.email.casefold(): g for g in rows}
        if len(self.grants) != len(rows) or len({g.subject for g in rows}) != len(rows):
            raise RuntimeError("Duplicate pilot email or subject")
        pods = (tenant.get("pod_isolation") or {}).get("roles") or []
        labels = [r["audience"] for r in tenant.guest.get("reviewers", [])]
        self.reviewers = {}
        for grant in rows:
            if grant.role == "guest":
                if grant.audience not in labels or grant.audience in self.reviewers or grant.pod is not None:
                    raise RuntimeError("Each pilot reviewer needs one distinct configured audience")
                self.reviewers[grant.audience] = grant
            elif (grant.role not in tenant.roles or grant.audience is not None
                  or (grant.role in pods) != bool(grant.pod)):
                raise RuntimeError("Invalid pilot staff role or pod assignment")
        if set(self.reviewers) != set(labels) or len(self.reviewers) == len(rows):
            raise RuntimeError("Pilot requires staff and one reviewer per configured audience")

    def verify(self, assertion: str) -> Grant | None:
        key = self.keys.get_signing_key_from_jwt(assertion)
        claims = jwt.decode(assertion, key.key, algorithms=["RS256"], issuer=self.issuer,
                            audience=self.audience, options={"require": [
                                "iss", "aud", "iat", "nbf", "exp", "sub", "email", "type"]})
        email = claims["email"]
        grant = self.grants.get(email.casefold()) if isinstance(email, str) else None
        if grant and claims["type"] == "app" and claims["sub"] == str(grant.subject):
            return grant
        return None

    def destinations(self, role: str) -> list[dict]:
        if role == "guest":
            return []
        return [{"audience": label, "email": grant.email} for label, grant in self.reviewers.items()]

    def require_recipients(self, recipients: list[dict] | None) -> None:
        for link in recipients or [{}]:
            grant = self.reviewers.get(link.get("audience"))
            if grant is None or not grant.matches(link):
                raise HTTPException(403, "Choose an assigned pilot reviewer")

    async def authorize(self, request: Request, call_next):
        path, method = request.scope["path"], request.method
        assertions = request.headers.getlist("cf-access-jwt-assertion")
        if not assertions and method == "GET" and path == "/api/health":
            return JSONResponse({"ok": True})  # container liveness, no tenant details
        try:
            if len(assertions) != 1:
                raise jwt.InvalidTokenError()
            grant = await asyncio.to_thread(self.verify, assertions[0])
        except jwt.PyJWKClientConnectionError:
            return JSONResponse({"detail": "Identity service unavailable"}, status_code=503)
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError):
            return JSONResponse({"detail": "Sign in with Access"}, status_code=401)
        if grant is None:
            return JSONResponse({"detail": "Pilot access required"}, status_code=403)
        if method != "GET" and request.headers.get("origin") != self.origin:
            return JSONResponse({"detail": "Pilot origin required"}, status_code=403)
        if (path in DEMO or path.startswith(("/api/admin/", "/mock/", "/api/telemetry/"))
                or path.endswith(("/demo-batch", "/intake/reset"))
                or (path == "/api/session" and method != "GET")):
            return JSONResponse({"detail": "Disabled in pilot"}, status_code=403)
        if grant.role == "guest" and not ((method == "GET" and path in BOOT) or path.startswith("/api/guest/")):
            return JSONResponse({"detail": "Staff access required"}, status_code=403)
        request.state.grant = grant
        token = SUBJECT.set(grant.subject)
        try:
            response = await call_next(request)
            response.headers["Cache-Control"] = "private, no-store"
            return response
        finally:
            SUBJECT.reset(token)


def configure(tenant: Tenant) -> Pilot | None:
    mode = os.environ.get("ATS_AUTH_MODE", "demo")
    if mode == "pilot":
        return Pilot(tenant)
    if mode != "demo" or any(key in os.environ for key in OPTIONS):
        raise RuntimeError("Use ATS_AUTH_MODE=pilot with pilot settings, or demo without them")
    return None


def require_recipient(request: Request, row: dict) -> None:
    if request.app.state.pilot and not request.state.grant.matches(row):
        raise HTTPException(403, "Sign in as the assigned reviewer")
