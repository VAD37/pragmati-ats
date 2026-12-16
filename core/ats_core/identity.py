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
from pydantic import BaseModel, ConfigDict, Field

from ats_core.config import Tenant

# Only the private audit columns receive the Access subject. The event actor stays a role.
SUBJECT: ContextVar[UUID | None] = ContextVar("access_subject", default=None)
BOOT = {"/api/session", "/api/tenant", "/api/tenant.js"}
DISABLED = {"/api/inspector/fault", "/api/jobs/sample-jd", "/api/ai/probe"}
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


class Pod(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1)
    client_name: str = Field(min_length=1)


class Directory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    people: list[Grant]
    pods: list[Pod] = Field(default_factory=list)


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
            directory = Directory.model_validate_json(Path(path).read_bytes())
        except (ValueError, OSError):
            raise RuntimeError("Pilot requires a valid ATS_PILOT_GRANTS_FILE") from None
        rows = directory.people
        self.grants = {g.email.casefold(): g for g in rows}
        if len(self.grants) != len(rows) or len({g.subject for g in rows}) != len(rows):
            raise RuntimeError("Duplicate pilot email or subject")
        self.pods = {p.id: p for p in directory.pods}
        scoped = (tenant.get("pod_isolation") or {}).get("roles") or []
        if len(self.pods) != len(directory.pods) or bool(scoped) != bool(self.pods):
            raise RuntimeError("Declare unique pilot pods only for tenants with pod isolation")
        self.pod_roles = frozenset([*scoped, "recruiter"] if scoped else [])
        labels = [r["audience"] for r in tenant.guest.get("reviewers", [])]
        required = {(pod, label) for pod in (self.pods or [None]) for label in labels}
        self.reviewers = {}
        for grant in rows:
            if grant.role == "guest":
                key = (grant.pod, grant.audience)
                if key not in required or key in self.reviewers:
                    raise RuntimeError("Each pilot reviewer needs one distinct configured audience and pod")
                self.reviewers[key] = grant
            elif (grant.role not in tenant.roles or grant.audience is not None
                  or (grant.role in self.pod_roles) != bool(grant.pod)
                  or (grant.pod and grant.pod not in self.pods)):
                raise RuntimeError("Invalid pilot staff role or pod assignment")
        if not required or set(self.reviewers) != required or len(self.reviewers) == len(rows):
            raise RuntimeError("Pilot requires staff and one reviewer per configured audience and pod")

    def provision(self, db) -> None:
        """Provision declared pods on a fresh deployment. Never relabel existing customer records."""
        with db.tx() as cur:
            for pod in self.pods.values():
                cur.execute("INSERT INTO pods(id,name,client_name) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                            (pod.id, pod.name, pod.client_name))
            cur.execute("SELECT id,name,client_name FROM pods")
            if {p["id"]: p for p in cur.fetchall()} != {k: v.model_dump() for k, v in self.pods.items()}:
                raise RuntimeError("Pilot pod directory differs from the database")
            cur.execute("SELECT 1 FROM events WHERE name='demo.reset' LIMIT 1")
            if cur.fetchone():
                raise RuntimeError("Pilot requires a dedicated database without demo resets")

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

    def destinations(self, staff: Grant) -> list[dict]:
        if staff.role == "guest":
            return []
        return [{"audience": label, "email": grant.email} for (pod, label), grant in self.reviewers.items() if pod == staff.pod]

    def require_recipients(self, staff: Grant, job: dict, recipients: list[dict] | None) -> None:
        if not recipients or job["pod_id"] != staff.pod:
            raise HTTPException(403, "Choose an assigned pilot reviewer")
        for link in recipients:
            grant = self.reviewers.get((staff.pod, link.get("audience")))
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
        if (path in DISABLED or path.startswith(("/api/admin/", "/mock/", "/api/telemetry/", "/api/allowance/requests"))
                or path.endswith(("/demo-batch", "/intake/reset", "/rescore-ai"))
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


def require_recipient(cur, request: Request, row: dict) -> None:
    if not request.app.state.pilot:
        return
    reviewer = request.state.grant
    if reviewer.matches(row):
        cur.execute("SELECT j.pod_id FROM shortlists s JOIN jobs j ON j.id=s.job_id WHERE s.id=%s",
                    (row["shortlist_id"],))
        if (job := cur.fetchone()) and job["pod_id"] == reviewer.pod:
            return
    raise HTTPException(403, "Sign in as the assigned reviewer")
