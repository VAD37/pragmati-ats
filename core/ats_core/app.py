"""FastAPI app. `uvicorn ats_core.app:app` (ATS_TENANT, DATABASE_URL, ATS_AI=mock|anthropic)."""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import os
import re
import threading
import unicodedata
from contextlib import asynccontextmanager

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from ats_core import (
    allowance,
    chase,
    criteria_lint,
    degraded,
    erasure,
    export,
    files,
    flow,
    handoff,
    identity,
    imports,
    linksec,
    locks,
    mailtpl,
    metrics,
    outbox,
    readcache,
    security,
    steps,
    submittals,
    support,
    views,
)
from ats_core import guest as guestmod
from ats_core import reset as resetmod
from ats_core import second_pass as secondpass
from ats_core.config import ROOT, Tenant, automated_ai, fixtures_dir, load_tenant
from ats_core.db import CURRENT_POD, DB, J, set_setting, setting
from ats_core.engine import Engine
from ats_core.pipeline import AnthropicAI, MockAI, jobdraft
from ats_core.pipeline.assess import cached_assessment
from ats_core.pipeline.extract import FAULT_REASON, NoAutomatedAI
from ats_core.ports import load_adapters
from ats_core.run_budget import LIMIT_MICROUSD
from ats_core.telemetry import emit
from ats_core.telemetry import events as tevents

STAGE: dict[str, str] = {}  # run_items.stage already uses the contract names (plus "queued" before parsing)
OVERRIDE_REASON_MAX = 1000  # a band change's reason: long enough for a paragraph, never a pasted CV


def make_ai(tenant: Tenant):
    mode = os.environ.get("ATS_AI", "mock")
    if mode == "anthropic":
        return AnthropicAI(model=tenant.model)
    if mode == "none":
        return None
    return MockAI(model=tenant.model)


def make_sp_ai(tenant: Tenant):
    """The second-check client: its own model and effort (tenant `second_pass`). No thinking field; no fallback to another model."""
    sp = tenant.second_pass
    if not sp["enabled"]:
        return None
    mode = os.environ.get("ATS_AI", "mock")
    if mode == "anthropic":
        return AnthropicAI(model=sp["model"], effort=sp["effort"], max_tokens=sp["max_tokens"], timeout=SECOND_PASS_TIMEOUT_S)
    if mode == "none":
        return None
    return MockAI(model=sp["model"])


SECOND_PASS_TIMEOUT_S = 90.0  # a stronger model at effort low with up to 8k output tokens takes longer than the first pass's 20 s


_reset_lock = threading.Lock()


log = logging.getLogger("ats.app")


def create_app(tenant: Tenant | None = None, database_url: str | None = None, ai=None, sp_ai=None) -> FastAPI:
    tenant = tenant or load_tenant()
    pilot = identity.configure(tenant)
    tevents.TENANT["name"] = tenant.name
    tevents.TENANT["hcm"] = bool((tenant.get("ui") or {}).get("showCoreHcmChrome"))
    tevents.TENANT["role_labels"] = tenant.role_labels
    tevents.TENANT["support_name"] = ((tenant.get("ui") or {}).get("terminology") or {}).get("support_name") or "Support"
    tevents.TENANT["hiring_manager"] = ((tenant.get("ui") or {}).get("terminology") or {}).get("hiring_manager") or "Hiring manager"
    tevents.TENANT.setdefault("audiences", set()).update(  # reviewer labels a summary may name (one tenant per process; a union in tests)
        r.get("audience") for r in tenant.guest.get("reviewers") or [] if isinstance(r, dict) and isinstance(r.get("audience"), str))
    ai_mode = os.environ.get("ATS_AI", "mock")
    criteria_lint.assert_rules(tenant.rules)  # a rule that caps a candidate may only read whitelisted fact kinds
    pod_roles = pilot.pod_roles if pilot else frozenset((tenant.get("pod_isolation") or {}).get("roles") or [])

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not os.environ.get("APP_SECRET_KEY"):
            log.error("APP_SECRET_KEY is not set: role cookies use a per-process key and reset on every restart")
        db = DB(database_url)
        db.pod_roles = pod_roles
        db.migrate()
        if pilot:
            try:
                pilot.provision(db)
            except Exception:
                db.close()
                raise
        resetmod.sync_rls_tiers(db, tenant)
        eng = Engine(tenant, db, ai if ai is not None else make_ai(tenant), ai_mode)
        eng.sp_ai = sp_ai if sp_ai is not None else make_sp_ai(tenant)
        resetmod.load_fixture_cache(eng, tenant)
        log.info("AI mode=%s model=%s provider_only=%s", ai_mode, tenant.model, allowance.provider_only())
        app.state.db, app.state.engine, app.state.tenant = db, eng, tenant
        app.state.ports = load_adapters(tenant.adapters, {"tenant": tenant, "get_app": lambda: app})
        for r in app.state.ports.routers:
            app.include_router(r, dependencies=[Depends(mock_guard)])
        app.state.outbox = outbox.Outbox(db, app.state.ports)
        app.state.tasks = set()
        eng.recover_uploads()

        async def probe_tick():
            """One probe-loop pass. With ATS_AUTOMATED_AI=off it does nothing: only the FDE's "Probe now" calls the provider."""
            if not automated_ai():
                return
            with db.tx() as cur:
                due = degraded.probe_due(cur)
            if due:
                await asyncio.to_thread(eng.probe_ai, None, True)
                await app.state.outbox.run_once()

        async def probe_loop():
            while True:
                await asyncio.sleep(30)
                try:
                    await probe_tick()
                except Exception:
                    log.exception("probe loop")

        app.state.probe_tick = probe_tick
        probe_task = asyncio.create_task(probe_loop()) if os.environ.get("ATS_PROBE_LOOP", "1") == "1" and automated_ai() else None
        loop_task = asyncio.create_task(app.state.outbox.loop()) if os.environ.get("ATS_OUTBOX_LOOP", "1") == "1" else None
        yield
        if loop_task:
            loop_task.cancel()
        if probe_task:
            probe_task.cancel()
        for t in list(app.state.tasks):
            t.cancel()
        db.close()

    app = FastAPI(title="ATS core", lifespan=lifespan)
    app.state.pilot = pilot
    # adapters mount mock routes at lifespan; FastAPI allows include_router after startup begins

    def st(request: Request):
        return request.app.state

    def role_of(request: Request) -> str:
        if pilot:
            return request.state.grant.role
        r = security.verify_role(request.cookies.get("ats_role"))
        return r if r in tenant.roles else security.VIEWER

    def pod_list() -> list[dict]:
        with app.state.db.tx(None) as cur:
            cur.execute("SELECT id, name FROM pods ORDER BY id")
            return cur.fetchall()

    def pod_of(request: Request) -> str | None:
        if pilot:
            return request.state.grant.pod
        if role_of(request) not in pod_roles:
            return None
        return request.cookies.get("ats_pod") or next((p["id"] for p in pod_list()), None)

    @app.middleware("http")
    async def pod_context(request: Request, call_next):
        # the session's pod rides a contextvar into db.tx(), which sets app.pod per transaction (RLS does the rest)
        CURRENT_POD.set(await asyncio.to_thread(pod_of, request) if pod_roles else None)
        return await call_next(request)

    read_cache = readcache.ReadCache()
    writes = 0

    @app.middleware("http")
    async def polled_reads(request: Request, call_next):
        # outermost: a kept answer returns before any DB work. Keyed by role and pod, emptied by every write (readcache.py)
        pod = request.state.grant.pod if pilot else request.cookies.get("ats_pod") if pod_roles else None
        # The demo uses one event loop. Reset recycles IDs, so it must never
        # overlap an upload or a late provider response for the previous seed.
        nonlocal writes
        modifying = request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path not in (
            "/api/admin/reset", "/api/session", "/api/events")
        if modifying:
            if _reset_lock.locked():
                return JSONResponse({"detail": "Demo reset in progress. Try again shortly."}, status_code=409)
            writes += 1
        try:
            return await read_cache.serve(request, call_next, (role_of(request), pod))
        finally:
            if modifying:
                writes -= 1

    # H1: body caps before anything reads a body (outermost; the proxy has the same caps). 413 past the route's cap.
    app.add_middleware(security.BodyLimit, limit_for=security.body_caps(imports.max_total_bytes(tenant)))

    @app.exception_handler(json.JSONDecodeError)
    async def bad_json(request: Request, exc: json.JSONDecodeError):
        return JSONResponse({"detail": "bad json"}, status_code=400)

    def need(*roles):
        def dep(request: Request) -> str:
            r = role_of(request)
            if roles and r not in roles:
                raise HTTPException(403, f"role {r} not allowed")
            return r
        return dep

    def need_ops(*roles):
        """Permission-key roles, narrowed to ops roles: money and state changes never go to a free role."""
        return need(*[r for r in roles if r in security.OPS_ROLES] or security.OPS_ROLES)

    def writer(request: Request) -> str:
        r = role_of(request)
        if r == security.VIEWER:
            raise HTTPException(403, "viewer is read-only: pick a role to make changes")
        return r

    def mock_guard(request: Request):
        """Mock downstream-system control routes (locks, clocks) change demo state: fde/admin only. GETs stay open."""
        if request.url.path.endswith("/placements"):  # signed webhook receiver, the adapter checks the HMAC (the outbox calls it in-process)
            return
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if role_of(request) not in security.OPS_ROLES:
                raise HTTPException(403, "ops role required")
            ops_limited(request)

    ev_limit, session_limit = security.RateLimit(60, 60), security.RateLimit(30, 60)  # nothing to guess any more: only spam
    # Open role switching (no ops code): every state-changing ops route is rate-limited per IP; reset also has a site-wide limit.
    # Site-wide reset is 120/hour so one IP (10 per 10 min = 60/hour at most) can never lock the presenter out.
    ops_limit, reset_limit, reset_all = security.RateLimit(30, 60), security.RateLimit(10, 600), security.RateLimit(120, 3600)
    draft_limit, job_limit, pool_limit = security.RateLimit(10, 600), security.RateLimit(5, 600), security.RateLimit(5, 600)
    # Open demo hardening (15 Dec): anything that can spend the tenant's AI budget or send mail is limited per IP.
    upload_limit, batch_limit, intake_limit = security.RateLimit(10, 600), security.RateLimit(5, 600), security.RateLimit(5, 600)
    link_limit, preview_limit = security.RateLimit(20, 600), security.RateLimit(10, 600)
    guard = linksec.Guard()  # guest routes: unknown-token flood -> 429, and a cap on all guest calls per IP
    # M3: one shared limiter for the writing routes that had none (shortlist, second check, band change, integrity review,
    # submittal move, shortlist item delete, revoke), 60 a minute per IP. Reads that log an event per hit (ranked list, CV
    # evidence) keep answering past their own 60 a minute, but stop writing events: a curl loop cannot grow `events`.
    write_limit, event_limit = security.RateLimit(60, 60), security.RateLimit(60, 60)

    def limited(lim, request: Request, key: str = ""):
        if not lim.allow(key or security.client_ip(request)):
            raise HTTPException(429, "too many requests: wait a few minutes")

    def write_limited(request: Request):
        limited(write_limit, request)

    def log_this_read(request: Request) -> bool:
        return event_limit.allow(security.client_ip(request))

    def for_viewer(cur, role: str, jid, rows: list[dict]) -> list[dict]:
        """M2: a visitor with no role (`viewer`) reads aliases, never names or file names (masked CV lines are applied in cv())."""
        if role != security.VIEWER:
            return rows
        refs = guestmod.job_refs(cur, tenant, jid) if jid else {}
        for r in rows:
            if "display_name" in r:
                r["display_name"] = refs.get(r.get("cv_id")) or f"cv-{r.get('cv_id')}"
            if "filename" in r:
                r["filename"] = ""
            if isinstance(r.get("override"), dict):  # the recruiter's typed reason stays with the roles that work the list
                r["override"] = {**r["override"], "reason": None, "note": f"Band changed by {r['override'].get('by_role')}"}
            r.pop("duplicate_note", None)
        return rows

    def ops_limited(request: Request):
        limited(ops_limit, request)

    def job_or_404(cur, job_id):
        j = views.get_job(cur, job_id)
        if not j:
            raise HTTPException(404, "job not found")
        return j

    # ---- basics ----------------------------------------------------------------------------
    @app.get("/api/health")
    def health(request: Request):
        ai_on, fault, deg = True, None, None
        with contextlib.suppress(Exception), request.app.state.db.tx() as cur:  # must answer even if the DB is briefly away
            ai_on, fault = bool(setting(cur, "ai_on", True)), setting(cur, "fault")
            deg = degraded.sync(cur)
        fault = fault or handoff.lock_on(request.app.state.ports)  # a downstream lock shows as the Inspector's fault, AI untouched
        return {"ok": True, "tenant_theme": tenant.theme, "commit": os.environ.get("GIT_COMMIT", "dev"), "ai_mode": ai_mode,
                "ai_on": ai_on, "fault": fault, "degraded": deg}

    @app.get("/api/tenant")
    def get_tenant(request: Request):
        limits = {"max_files": imports.max_files(tenant), "max_bytes": imports.max_total_bytes(tenant)}
        result = tenant.public() | {"hire_steps": steps.public(tenant), "upload_limits": limits}
        if pilot:
            result["pilot"] = True
            result["guest"] = {**tenant.guest, "reviewers": pilot.destinations(request.state.grant)}
        return result

    @app.get("/api/tenant.js")
    def tenant_js():
        js = f'document.documentElement.dataset.tenant="{tenant.theme}";' if tenant.theme else "/* default theme */"
        brand = ((tenant.get("ui") or {}).get("brand") or {}).get("productName")
        if brand:  # the tab title is the tenant's brand from the first paint, never another vendor's name
            js += f"document.title={json.dumps(brand)};"
        return Response(js, media_type="application/javascript")

    @app.get("/api/session")
    def get_session(request: Request, response: Response):
        """A browser with no valid role cookie gets the tenant's demo role here (the demo works on the first click, no sign-in)."""
        if pilot:
            role, pod = role_of(request), pod_of(request)
            view = {"role": role, "roles": [role], "ops_roles": [], "pilot": True}
            if pod_roles and role != "guest":
                view.update(pod=pod, pod_roles=sorted(pod_roles),
                            pods=[p for p in pod_list() if pod is None or p["id"] == pod])
            return view
        if security.verify_role(request.cookies.get("ats_role")) is None:
            r = security.demo_role(tenant)
            security.set_cookie(response, request, "ats_role", security.sign_role(r))
            pod = None
            if r in pod_roles:
                pods_ = [p["id"] for p in pod_list()]
                pod = pods_[0] if pods_ else None
                if pod:
                    security.set_cookie(response, request, "ats_pod", pod)
            return session_view(r, pod)
        return session_view(role_of(request), pod_of(request))

    def session_view(role: str, pod: str | None) -> dict:
        v = {"role": role, "roles": tenant.roles, "ops_roles": []}  # no role needs a code any more; the field stays for old clients
        if pod_roles:  # pod names only; the client behind a pod never leaves the server
            v.update({"pod": pod, "pod_roles": sorted(pod_roles), "pods": pod_list()})
        return v

    @app.post("/api/session")
    async def post_session(request: Request, response: Response):
        body = await request.json()
        r = body.get("role") if isinstance(body, dict) else None
        if r not in tenant.roles and r != security.VIEWER:
            raise HTTPException(400, "unknown role")
        if not session_limit.allow(security.client_ip(request)):
            raise HTTPException(429, "too many role switches: wait a minute")
        pod = None
        if r in pod_roles:
            pods_ = [p["id"] for p in pod_list()]
            pod = body.get("pod") or request.cookies.get("ats_pod") or (pods_[0] if pods_ else None)
            if pod not in pods_:
                raise HTTPException(400, "unknown pod")
            security.set_cookie(response, request, "ats_pod", pod)
        security.set_cookie(response, request, "ats_role", security.sign_role(r))
        return session_view(r, pod)

    @app.get("/api/core/manifest")
    def manifest():
        p = ROOT / "shared-core.report.json"  # report shape, written by scripts/shared_core.py
        if not p.exists():
            return JSONResponse({"error": "manifest missing"}, status_code=503)
        m = json.loads(p.read_text(encoding="utf-8"))
        if "axes" not in m:  # derive the contract shape (axes, total_core_pct) from the capability list, else from file units
            items = m.get("capabilities") or m.get("units") or []
            by: dict[str, dict[str, int]] = {}
            for it in items:
                by.setdefault(it["axis"], {"core": 0, "adapter": 0, "config": 0})[it["class"]] += 1
            pct = lambda n, t: round(100 * n / t, 1) if t else 0.0
            m["axes"] = [{"axis": ax, "core_pct": pct(c["core"], sum(c.values())), "adapter_pct": pct(c["adapter"], sum(c.values())),
                          "config_pct": pct(c["config"], sum(c.values()))} for ax, c in by.items()]
            m["total_core_pct"] = pct(sum(1 for it in items if it["class"] == "core"), len(items))
        return m

    # ---- jobs ------------------------------------------------------------------------------
    @app.get("/api/jobs")
    def jobs(request: Request, role: str = Depends(need())):
        with st(request).db.tx(role) as cur:
            return views.jobs_list(cur, tenant)

    # ---- new jobs: sample text, draft criteria, create, rank the existing pool -------------------
    @app.get("/api/jobs/sample-jd")
    def sample_jd():
        p = fixtures_dir() / "sample_jd" / f"{tenant.name}.json"
        if not p.exists():
            raise HTTPException(404, "no sample job text for this deployment")
        d = json.loads(p.read_text(encoding="utf-8"))
        return {"title": d.get("title"), "unit": d.get("unit"), "text": d.get("text")}

    def jd_text_of(body) -> str:
        t = body.get("text") if isinstance(body, dict) else None
        if not isinstance(t, str) or len(t.strip()) < jobdraft.TEXT_MIN:
            raise HTTPException(400, f"paste the job text (at least {jobdraft.TEXT_MIN} characters)")
        if len(t) > jobdraft.TEXT_MAX:
            raise HTTPException(413, f"job text is longer than {jobdraft.TEXT_MAX:,} characters")
        return t

    def client_names() -> list[str]:
        with app.state.db.tx(None) as cur:  # the pods' client names never reach the AI
            cur.execute("SELECT client_name FROM pods")
            return [r["client_name"] for r in cur.fetchall()] + list(tenant.employer_aliases)

    @app.post("/api/jobs/draft")
    async def draft_job(request: Request, role: str = Depends(writer)):
        """Masked job text -> draft criteria: AI (or its recorded reply), else keyword rules, else a similar job's criteria. Never an AI error."""
        limited(draft_limit, request)
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(400, "bad json") from None
        text = jd_text_of(body)
        s = st(request)
        d = await asyncio.to_thread(s.engine.draft_job, text, client_names(), role)
        out = {"title": d["title"], "unit": None, "criteria": d["criteria"], "source": d["source"], "similar_job_id": None,
               "cost_usd": d["cost_usd"], "masked": d["masked"], "fallback_reason": d["fallback_reason"]}
        if d["source"] != "ai" and not jobdraft.enough(d["criteria"]):
            with s.db.tx(role) as cur:  # only jobs this role can see
                cur.execute("SELECT id, unit, criteria FROM jobs ORDER BY id")
                best = max(cur.fetchall(), key=lambda j: jobdraft.similarity(d["cleaned"], j["criteria"] or {}), default=None)
            if best is not None:
                crit = {**jobdraft.normalize(best["criteria"]), "title": d["title"]}
                out.update(criteria=crit, source="similar", similar_job_id=best["id"], unit=best["unit"])
        with s.db.tx(role) as cur:  # what `Create and rank` would copy for a new job: the caller's visible pool
            out["pool_size"] = len(s.engine.pool_sources(cur))
        return out

    def slug(title: str) -> str:
        t = unicodedata.normalize("NFD", title.lower().replace("đ", "d"))
        t = "".join(c for c in t if unicodedata.category(c) != "Mn")
        return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:36].strip("-") or "job"

    def criteria_reasons(title, crit) -> list[str]:
        out = []
        if not isinstance(title, str) or not title.strip() or len(title) > 120:
            out.append("title is required (at most 120 characters)")
        if not isinstance(crit, dict):
            return [*out, "criteria must be an object"]
        mh = crit.get("must_haves")
        if not isinstance(mh, list) or not mh:
            out.append("add at least one must-have")
        elif len(mh) > jobdraft.MAX_MUST:
            out.append(f"at most {jobdraft.MAX_MUST} must-haves")
        else:
            out += [f"must-have {i} has no text" for i, m in enumerate(mh, 1)
                    if not str((m.get("text") if isinstance(m, dict) else m) or "").strip()]
        try:
            y = float(crit.get("required_years") or 0)
            if not 0 <= y <= 40:
                out.append("required years must be 0 to 40")
        except (TypeError, ValueError):
            out.append("required years must be a number")
        try:
            criteria_lint.assert_criteria(crit)
        except criteria_lint.LintError as e:
            out += [f["message"] for f in e.findings]
        return out

    def body_pod(body: dict) -> str | None:
        """A role that is not pod-scoped may name the pod a new job belongs to (the pod control); an import from the job source
        lands in the pod its unit names. None: no pod."""
        pods_ = {p["id"]: p["name"] for p in pod_list()} if pod_roles else {}
        want = body.get("pod_id")
        if isinstance(want, str) and want in pods_:
            return want
        ref, src = body.get("source_ref"), app.state.ports.job_source
        item = src.get(ref.strip()) if isinstance(ref, str) and ref.strip() and src is not None and pods_ else None
        unit = str((item or {}).get("unit") or "").strip().lower()
        return next((i for i, n in pods_.items() if n.lower() == unit), None) if unit else None

    @app.post("/api/jobs", status_code=201)
    async def create_job(request: Request, role: str = Depends(writer)):
        """A recruiter confirms criteria: a new standard job in the caller's pod (pod roles) or no pod. Gone at the next demo reset."""
        limited(job_limit, request)
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(400, "bad json") from None
        if not isinstance(body, dict):
            raise HTTPException(400, "body must be an object")
        title, crit, unit, jd = body.get("title"), body.get("criteria"), body.get("unit"), body.get("jd_text")
        if isinstance(jd, str) and len(jd) > jobdraft.TEXT_MAX:
            raise HTTPException(413, f"job text is longer than {jobdraft.TEXT_MAX:,} characters")
        why = criteria_reasons(title, crit)
        if why:
            return JSONResponse({"detail": "criteria refused", "reasons": why}, status_code=422)
        title = title.strip()
        crit = jobdraft.normalize({**crit, "title": title})
        if not crit["must_haves"]:
            return JSONResponse({"detail": "criteria refused", "reasons": ["every must-have needs words a CV can contain"]}, status_code=422)
        unit = unit.strip()[:120] if isinstance(unit, str) and unit.strip() else None
        masked_jd = jobdraft.clean(jd, client_names())[0] if isinstance(jd, str) and jd.strip() else None
        pod = pod_of(request) if role in pod_roles else body_pod(body)
        if pilot and pod_roles and pod is None:
            raise HTTPException(400, "Choose an assigned pod")
        base = slug(title)
        with st(request).db.tx(role) as cur:
            try:
                ref = imports.claim_ref(cur, st(request).ports, body.get("source_ref"))  # imported from the job source: once per ref
            except imports.AlreadyImported as e:
                return JSONResponse(e.body, status_code=409)
            jid = None
            for n in range(1, 50):
                cand = base if n == 1 else f"{base}-{n}"
                cur.execute("INSERT INTO jobs(id, title, unit, pod_id, confidentiality, criteria, created_by, jd_text)"
                            " VALUES (%s,%s,%s,%s,'standard',%s,%s,%s) ON CONFLICT (id) DO NOTHING RETURNING id",
                            (cand, title, unit, pod, J(crit), role, masked_jd))
                r = cur.fetchone()
                if r:
                    jid = r["id"]
                    break
            if jid is None:
                raise HTTPException(409, "could not name this job: change the title")
            emit(cur, "job.created", {"job_id": jid, "n_must": len(crit["must_haves"]), "pod_id": pod}, actor=role)
            imports.mark_imported(cur, tenant, st(request).ports, jid, ref, role)
        return {"id": jid, "title": title, "unit": unit, "source_ref": ref}

    @app.post("/api/jobs/{job_id}/score-pool")
    async def score_pool(job_id: str, request: Request, role: str = Depends(writer)):
        """Copy the latest CV of every candidate the caller can see into this job and score it for this job. Idempotent."""
        limited(pool_limit, request)
        s = st(request)
        with s.db.tx(role) as cur:
            j = job_or_404(cur, job_id)
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"pool:{job_id}",))  # two quick presses never copy twice
            src, have = s.engine.pool_plan(cur, j)
            cur.execute("SELECT d.id, d.parsed_meta->>'pool_from' AS src FROM cv_documents d WHERE d.job_id=%s AND d.extraction IS NULL"
                        " AND d.parsed_meta ? 'pool_from' AND NOT EXISTS (SELECT 1 FROM runs r WHERE r.id=d.run_id AND r.status IN ('queued','running'))",
                        (job_id,))
            stale = cur.fetchall()  # copies whose scoring run died: score them again
            if not src and not stale:
                return {"run_id": None, "n": 0, "already": have, "est_cost_usd": 0}
            names = [f"cv-{r['id']}" for r in src] + [f"cv-{r['src']}" for r in stale]
            cur.execute("INSERT INTO runs(job_id, status, total, kind) VALUES (%s,'queued',%s,'pool') RETURNING id", (job_id, len(names)))
            rid = cur.fetchone()["id"]
            for nm in names:
                cur.execute("INSERT INTO run_items(run_id, filename) VALUES (%s,%s)", (rid, nm))
            ids = s.engine.pool_copy(cur, j, [r["id"] for r in src], rid)
            for r in stale:
                cur.execute("UPDATE run_items SET cv_id=%s WHERE run_id=%s AND filename=%s", (r["id"], rid, f"cv-{r['src']}"))
                ids.append(r["id"])
            cur.execute("DELETE FROM run_items WHERE run_id=%s AND cv_id IS NULL", (rid,))
            cur.execute("UPDATE runs SET total=%s WHERE id=%s", (len(ids), rid))
            est = round(len(ids) * tenant.est_cost_per_cv(), 4)
            emit(cur, "job.pool_scored", {"job_id": job_id, "run_id": rid, "n": len(ids), "already": have, "estimate_usd": est}, actor=role)
        t = asyncio.create_task(s.engine.score_pool_async(rid, j, ids))
        s.tasks.add(t)
        t.add_done_callback(s.tasks.discard)
        return JSONResponse({"run_id": rid, "n": len(ids), "already": have, "est_cost_usd": est}, status_code=202)

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str, request: Request, role: str = Depends(need())):
        with st(request).db.tx(role) as cur:
            j = job_or_404(cur, job_id)
            pos = flow.position(st(request).ports, j)  # only where a position-budget adapter is loaded
            return {"id": j["id"], "title": j["title"], "unit": j["unit"], "criteria": j["criteria"], "confirmed": j["confirmed"],
                    "confidentiality": j["confidentiality"], "source_ref": j.get("source_ref")} | ({"position": pos} if pos else {})

    @app.get("/api/jobs/{job_id}/ranked")
    def ranked(job_id: str, request: Request, role: str = Depends(need())):
        q = dict(request.query_params)
        try:
            ms = float(q["min_score"]) if q.get("min_score") else None
        except ValueError:
            raise HTTPException(400, "min_score must be a number") from None
        with st(request).db.tx(role) as cur:
            j = job_or_404(cur, job_id)
            out = views.ranked(cur, tenant, j, views.weights_from(q), q.get("band"), ms,
                               None if role == security.VIEWER else q.get("q"),  # a viewer cannot probe names by search
                               q.get("include_bench") in ("1", "true", "True"), emit_event=log_this_read(request))
            for_viewer(cur, role, j["id"], out.get("rows") or [])
            return out

    def batch_estimate(s, job, n, files=None):
        keys = [s.engine.preview_keys(name, data, job["criteria"]) for name, data in files] if files is not None else []
        manual = keys.count(())
        with s.db.tx() as cur:
            # A slow_ai window describes earlier calls. Only active controls prevent a new call.
            deg = degraded.current(cur)
            fault = setting(cur, "fault")
            blocked = None
            if not setting(cur, "ai_on", True) or s.engine.ai is None:
                blocked = "kill_switch"
            elif setting(cur, "provider_hold") or fault == "provider_limit":
                blocked = "provider_limit"
            elif not allowance.provider_only() and s.engine.spent(cur) >= allowance.cap(cur, tenant):
                blocked = "tenant_budget"
            elif fault in FAULT_REASON:
                blocked = fault
            flat_keys = list({key for document_keys in keys for key in document_keys})
            rows = s.engine.cache.get_many(flat_keys, cur) if flat_keys else {}
        ctx = s.engine.cache_context()
        hits = {document_keys for document_keys in keys if any(cached_assessment(rows.get(key), key, ctx) for key in document_keys)}
        cached = sum(document_keys in hits for document_keys in keys)
        cold = n - manual - cached
        uncached_calls = len({document_keys[0] for document_keys in keys if document_keys and document_keys not in hits}) if files is not None else cold
        limit = LIMIT_MICROUSD / 1_000_000
        result = {"n_files": n, "manual_files": manual, "cached_files": cached, "cold_files": cold,
                  "ceiling_usd": tenant.cost.get("cold_batch_ceiling_usd"), "run_limit_usd": None if allowance.provider_only() else limit}
        if blocked:
            return result | {"est_cost_usd": 0.0, "cold": False, "modal": False, "modal_kind": "degraded_notice",
                             "degraded": True, "cause": blocked}
        result.update(degraded=bool(deg), est_cost_usd=min(float("inf") if allowance.provider_only() else limit, round(uncached_calls * tenant.est_cost_per_cv(), 4)),
                      cold=cold > 0, modal=not allowance.provider_only() and tenant.cost.get("cold_batch_modal") == "always" and cold > 0)
        if deg:
            result["cause"] = deg["cause"]
        if files is not None and result["modal"]:
            # Bind the confirmation to the actual batch and its price, never to a client-supplied count.
            docs = [(name, hashlib.sha256(data).hexdigest(), key, key in hits)
                    for (name, data), key in zip(files, keys, strict=True)]
            payload = json.dumps([tenant.name, job["id"], docs, result["est_cost_usd"], limit]).encode()
            result["confirmation"] = hmac.digest(security.derived_key("batch-spend"), payload, "sha256").hex()
        return result

    @app.post("/api/jobs/{job_id}/estimate")
    async def estimate(job_id: str, request: Request, role: str = Depends(need())):
        body = await request.json()
        s = st(request)
        with s.db.tx(role) as cur:
            j = job_or_404(cur, job_id)
        if body.get("demo_batch"):
            files = [(f, resetmod.cv_bytes(tenant, f)) for f in j["demo_batch"]]
            return await asyncio.to_thread(batch_estimate, s, j, len(files), files)
        return batch_estimate(s, j, max(0, int(body.get("n_files", 0))))

    async def launch(s, job, files, role, confirmation=None):
        ai = None
        if not allowance.provider_only() and tenant.cost.get("cold_batch_modal") == "always" and s.engine.ai_mode == "anthropic":
            estimate = await asyncio.to_thread(batch_estimate, s, job, len(files), [(n, d) for n, d, _ in files])
            if not estimate["modal"]:
                # A hold can clear or a cache entry disappear after the check. Keep this run free.
                ai = NoAutomatedAI()
            elif not isinstance(confirmation, str) or not hmac.compare_digest(confirmation.encode(), estimate["confirmation"].encode()):
                raise HTTPException(409, {"needs_batch_confirmation": True})
        rid = s.engine.create_run(job["id"], [f[0] for f in files], role)
        t = asyncio.create_task(s.engine.run_async(rid, job, files, ai=ai))
        s.tasks.add(t)
        t.add_done_callback(s.tasks.discard)
        return rid

    @app.post("/api/jobs/{job_id}/cvs", status_code=202)
    async def upload(job_id: str, request: Request, dry_run: bool = False, role: str = Depends(writer)):
        limited(preview_limit if dry_run else upload_limit, request)
        max_files = imports.max_files(tenant)
        s = st(request)
        form = await request.form(max_files=max_files + 1, max_fields=20)  # the body cap (BodyLimit) ran before any byte was spooled
        ups = form.getlist("files[]") + form.getlist("files")
        if not ups:
            raise HTTPException(400, "no files")
        if len(ups) > max_files:
            raise HTTPException(413, f"at most {max_files} files per upload")
        src, _agency = _source(form)
        with s.db.tx(role) as cur:
            j = job_or_404(cur, job_id)
        got, skipped = await imports.unpack(ups, tenant)
        if not got:
            imports.none_left(skipped)
        if dry_run:
            estimate = await asyncio.to_thread(batch_estimate, s, j, len(got), got)
            return JSONResponse(estimate | {"skipped": skipped})
        # Manual uploads cannot inherit a fixture's identity, agency or bench status from a matching filename.
        files = [(name, data, src.copy()) for name, data in got]
        return {"run_id": await launch(s, j, files, role, form.get("confirm_spend"))} | ({"skipped": skipped} if skipped else {})

    SOURCES = ("internal_bench", "external_direct", "external_agency")

    def _source(form) -> tuple[dict, str | None]:
        """Manual uploads default to direct. An agency upload names the agency."""
        st_, agency = (form.get("source_type") or "").strip(), (form.get("agency") or "").strip()
        if not st_:
            return {}, None
        if st_ not in SOURCES:
            raise HTTPException(400, f"source_type must be one of {', '.join(SOURCES)}")
        if st_ == "external_agency" and not agency:
            raise HTTPException(400, "agency name is required for an agency upload")
        return {"source_type": st_, "agency": agency if st_ == "external_agency" else None}, agency

    async def _meta(s):
        with s.db.tx() as cur:
            return setting(cur, "file_meta", {}) or {}

    @app.post("/api/jobs/{job_id}/demo-batch", status_code=202)
    async def demo_batch(job_id: str, request: Request, role: str = Depends(writer), confirm_spend: str | None = Body(None, embed=True)):
        limited(batch_limit, request)
        s = st(request)
        meta = await _meta(s)
        with s.db.tx(role) as cur:
            j = job_or_404(cur, job_id)
        files = [(f, resetmod.cv_bytes(tenant, f), meta.get(f)) for f in j["demo_batch"]]
        if not files:
            raise HTTPException(404, "no demo batch for this job")
        return {"run_id": await launch(s, j, files, role, confirm_spend)}

    @app.get("/api/runs/{run_id}")
    def run(run_id: int, request: Request, role: str = Depends(need())):
        with st(request).db.tx(role) as cur:
            cur.execute("SELECT * FROM runs WHERE id=%s", (run_id,))
            r = cur.fetchone()
            if not r:
                raise HTTPException(404, "run not found")
            cur.execute("SELECT id, cv_id, filename, stage, ingest FROM run_items WHERE run_id=%s ORDER BY id", (run_id,))
            items = [{"item_id": i["id"], "cv_id": i["cv_id"], "filename": i["filename"], "stage": STAGE.get(i["stage"], i["stage"]),
                      "ingest": i["ingest"] if i["stage"] != "queued" else "partial"} for i in cur.fetchall()]
            status = r["status"]
            cur.execute("SELECT count(*) FILTER (WHERE cache_hit) AS cached, count(*) FILTER (WHERE NOT cache_hit AND screened_by='ai') AS fresh,"
                        " count(*) FILTER (WHERE fallback_reason IS NOT NULL) AS fallbacks FROM ai_calls WHERE run_id=%s", (run_id,))
            a = cur.fetchone()
            cur.execute("SELECT count(*) FILTER (WHERE pii_counts <> '{}'::jsonb) AS pii, count(*) FILTER (WHERE flags ? 'prompt_injection') AS inj,"
                        " count(*) FILTER (WHERE parsed_meta->>'integrity_status'='flagged') AS flagged FROM cv_documents WHERE run_id=%s", (run_id,))
            g = cur.fetchone()
            return {"id": r["id"], "status": status, "total": r["total"], "done": r["done"], "cost_usd": float(r["cost_usd"]), "items": items,
                    "cached": a["cached"], "fresh": a["fresh"], "fallbacks": a["fallbacks"],
                    "pii_masked": g["pii"], "injection_flagged": g["inj"], "flagged": g["flagged"]}

    # ---- evidence, override ---------------------------------------------------------------
    files.mount(app, tenant, need)  # GET /api/cvs/{cv_id}/file: the original document (core/ats_core/files.py)

    @app.get("/api/cvs/{cv_id}")
    def cv(cv_id: int, request: Request, job_id: str | None = None, role: str = Depends(need())):
        with st(request).db.tx(role) as cur:
            cur.execute("SELECT * FROM cv_documents WHERE id=%s", (cv_id,))
            d = cur.fetchone()
            if not d:
                raise HTTPException(404, "cv not found")
            jid = job_id or d["job_id"]
            cur.execute("SELECT * FROM scores WHERE cv_id=%s AND job_id=%s", (cv_id, jid))
            sc = cur.fetchone()
            if not sc:
                raise HTTPException(404, "no score for this job")
            cur.execute("SELECT line_id AS id, raw_text AS text, masked_text FROM cv_lines WHERE cv_id=%s ORDER BY page, n", (cv_id,))
            ls = cur.fetchall()
            cur.execute("SELECT band, reason, role, created_at FROM overrides WHERE cv_id=%s AND job_id=%s ORDER BY id DESC LIMIT 1", (cv_id, jid))
            o = cur.fetchone()
            inj_span = None
            if "prompt_injection" in d["flags"]:
                from ats_core.pipeline import Line, ParsedDoc, scan_injection
                doc = ParsedDoc(lines=[Line(id=l["id"], page=0, n=0, text=l["text"]) for l in ls], pages=1, needs_ocr=False, hidden_spans=[], meta={})
                inj_span = next((f.line_id for f in scan_injection(doc) if f.line_id), None)
            ex = d["extraction"] or {}
            flags = list(d["flags"])
            job_row = views.get_job(cur, jid)
            integ = views.document_integrity(cur, tenant, job_row, d)
            second = secondpass.shape(secondpass.latest(cur, jid).get(cv_id), tenant, (sc["detail"] or {}).get("score", sc["score"]), sc["band"])
            secondpass.bind_review(integ, second, views.reviews_for(cur, jid).get(cv_id))
            if log_this_read(request):
                emit(cur, "cv.opened", {"cv_id": cv_id, "job_id": jid})
            anon = role == security.VIEWER  # M2: no role picked: masked lines and the alias only, never the raw text or the name
            name = (guestmod.job_refs(cur, tenant, jid).get(cv_id) or f"cv-{cv_id}") if anon else d["display_name"]
            if anon and o:
                o = {**o, "reason": None}
            return {"cv_id": cv_id, "job_id": jid, "candidate_id": d["candidate_id"], "display_name": name,
                    "alias": views.aliases(cur, tenant, jid).get(cv_id), "score": sc["detail"],
                    "extraction": {"screened_by": ex.get("screened_by"), "model": ex.get("model"), "cache_hit": ex.get("cache_hit"),
                                   "cost_usd": ex.get("cost_usd"), "fallback_reason": ex.get("fallback_reason")},
                    "lines": [{"id": l["id"], "text": l["masked_text"] if anon else l["text"]} for l in ls],
                    "masked_lines": [{"id": l["id"], "text": l["masked_text"]} for l in ls],
                    "pii_counts": d["pii_counts"], "flags": flags, "original_band": sc["band"],
                    "ingest": d["ingest"], "ingest_facts": views.ingest_facts(cur, [d]).get(cv_id),
                    "file": files.info(cur, d, role in files.roles(tenant)),
                    "overridden_band": o["band"] if o else None, "injection_span": inj_span, "integrity": integ,
                    "lock": views.lock_for(cur, tenant, d["candidate_id"], (job_row or {}).get("pod_id")) if d["candidate_id"] else None,
                    "second_pass": second,
                    "override": {"band": o["band"], "reason": o["reason"], "by_role": o["role"], "at": o["created_at"].isoformat()} if o else None}

    # ---- automated intake (job-board feed) and the integrity review --------------------------
    def intake_on():
        if not tenant.intake["enabled"]:
            raise HTTPException(404, "automated intake is not enabled for this deployment")

    @app.post("/api/jobs/{job_id}/intake/pull")
    async def intake_pull(job_id: str, request: Request, role: str = Depends(need(*tenant.intake["pull_roles"]))):
        """A person pulls the feed: new items become one normal run. With ATS_AUTOMATED_AI=off the feed never calls the provider:
        recorded replies (fixtures/ai_cache) or keyword rules, so a pull costs $0 on live."""
        limited(intake_limit, request)
        intake_on()
        s = st(request)
        if s.ports.intake is None:
            raise HTTPException(404, "no intake source configured")
        with s.db.tx(role) as cur:
            j = job_or_404(cur, job_id)
            cur.execute("SELECT item_key FROM intake_items WHERE job_id=%s AND source='jobboard'", (job_id,))
            seen = frozenset(r["item_key"] for r in cur.fetchall())
        items = await asyncio.to_thread(s.ports.intake.fetch_new, job_id, seen)
        items = [i for i in items if i["key"] not in seen]
        label = tenant.intake["source_label"] or (items[0].get("source_label") if items else "")
        if not items:
            return {"run_id": None, "received": 0, "already_ingested": len(seen), "source_label": label}
        seed_meta = await _meta(s)
        rid, n, already = imports.claim_batch(s, j, role, "jobboard", label, items, seed_meta,
                                               {"source_type": "external_direct"}, board_pull=True)
        return JSONResponse({"run_id": rid, "received": n, "already_ingested": already, "source_label": label},
                            status_code=202 if rid else 200)

    @app.post("/api/jobs/{job_id}/intake/reset")
    def intake_reset(job_id: str, request: Request, role: str = Depends(need("fde", "admin"))):
        """Demo only: remove the feed's CVs from this job and forget the feed cursor, so the next pull is fresh."""
        ops_limited(request)
        intake_on()
        with st(request).db.tx(role) as cur:
            job_or_404(cur, job_id)
            n = intake_forget(cur, job_id)
            emit(cur, "intake.reset", {"job_id": job_id, "n": n}, actor=role)
        return {"ok": True, "removed": n}

    @app.get("/api/jobs/{job_id}/integrity")
    def job_integrity(job_id: str, request: Request, role: str = Depends(need(*tenant.permission("integrity", ("recruiter", "fde", "admin"))))):
        with st(request).db.tx(role) as cur:
            return views.integrity_view(cur, tenant, job_or_404(cur, job_id))

    @app.post("/api/cvs/{cv_id}/integrity/review")
    async def integrity_review(cv_id: int, request: Request, role: str = Depends(need(*tenant.permission("integrity", ("recruiter", "fde", "admin"))))):
        write_limited(request)
        body = {}
        with contextlib.suppress(Exception):
            body = await request.json()
        if not isinstance(body, dict) or body.get("decision") not in ("confirmed", "cleared"):
            raise HTTPException(400, "decision must be confirmed or cleared")
        note = body.get("note") if isinstance(body.get("note"), str) else ""
        note = note.strip()[:500]
        with st(request).db.tx(role) as cur:
            cur.execute("SELECT * FROM cv_documents WHERE id=%s", (cv_id,))
            d = cur.fetchone()
            if not d:
                raise HTTPException(404, "cv not found")
            job = job_or_404(cur, d["job_id"])
            report = views.document_integrity(cur, tenant, job, d)
            second = secondpass.shape(secondpass.latest(cur, job["id"]).get(cv_id), tenant, None, None)
            secondpass.bind_review(report, second, None)
            scope = report.get("review_scope")
            if not scope or (body["decision"] == "cleared" and body.get("review_scope") != scope):
                raise HTTPException(409, "review the current findings before saving a decision")
            cur.execute("INSERT INTO integrity_reviews(cv_id, job_id, decision, note, role, finding_scope)"
                        " VALUES (%s,%s,%s,%s,%s,%s) RETURNING created_at",
                        (cv_id, d["job_id"], body["decision"], note or None, role, scope))
            at = cur.fetchone()["created_at"]
            emit(cur, "cv.integrity_reviewed", {"cv_id": cv_id, "job_id": d["job_id"], "decision": body["decision"]}, actor=role)
        return {"ok": True, "reviewed": {"decision": body["decision"], "by": role, "at": at.isoformat(), "note": note or None}}

    @app.post("/api/candidates/{cid}/erase")
    async def erase_candidate(cid: int, request: Request, role: str = Depends(need_ops())):
        ops_limited(request)
        body = {}
        with contextlib.suppress(Exception):
            body = await request.json()
        s = st(request)
        try:
            with s.db.tx(role) as cur:
                return erasure.erase(cur, tenant, s.engine, cid, role, body.get("confirm_name") if isinstance(body, dict) else None)
        except erasure.ErasureError as e:
            raise HTTPException(e.status, e.msg) from None

    @app.get("/api/erasure-receipts")
    def erasure_receipts(request: Request, role: str = Depends(need_ops())):
        with st(request).db.tx(role) as cur:
            return erasure.receipts(cur)

    @app.post("/api/cvs/{cv_id}/override")
    async def override(cv_id: int, request: Request, role: str = Depends(writer)):
        write_limited(request)
        body = await request.json()
        if not isinstance(body, dict) or body.get("band") not in ("A", "B", "C", "D"):
            raise HTTPException(400, "band must be A-D")
        reason = (body.get("reason") or "").strip() if isinstance(body.get("reason"), str) else ""
        if len(reason) < 10:
            raise HTTPException(400, "reason is required (at least 10 characters)")
        if len(reason) > OVERRIDE_REASON_MAX:
            raise HTTPException(400, f"reason is at most {OVERRIDE_REASON_MAX} characters")
        with st(request).db.tx(role) as cur:
            cur.execute("SELECT s.band FROM scores s WHERE s.cv_id=%s AND s.job_id=%s", (cv_id, body.get("job_id")))
            sc = cur.fetchone()
            if not sc:
                raise HTTPException(404, "cv not found for job")
            cur.execute("INSERT INTO overrides(cv_id, job_id, band, original_band, reason, role) VALUES (%s,%s,%s,%s,%s,%s)",
                        (cv_id, body["job_id"], body["band"], sc["band"], reason, role))
            emit(cur, "band.overridden", {"cv_id": cv_id, "job_id": body["job_id"], "from": sc["band"], "to": body["band"], "reason": reason})
        return {"ok": True}

    # ---- shortlists, links, guest ----------------------------------------------------------
    def shortlist_view(cur, sid, ports=None, *, staff=False):
        cur.execute("SELECT * FROM shortlists WHERE id=%s", (sid,))
        sl = cur.fetchone()
        if not sl:
            raise HTTPException(404, "shortlist not found")
        ports = ports if ports is not None else app.state.ports
        j = views.get_job(cur, sl["job_id"])
        cur.execute("SELECT cv_id, rationale FROM shortlist_items WHERE shortlist_id=%s ORDER BY position", (sid,))
        notes = {r["cv_id"]: r["rationale"] for r in cur.fetchall()}
        ids = list(notes)
        by = {r["cv_id"]: r for r in views.ranked(cur, tenant, j, emit_event=False, include_bench=True, cv_ids=ids)["rows"]}  # these rows only
        link_rows = flow.link_rows(cur, sid)
        links = chase.with_sla(cur, tenant, sid, link_rows, flow.public_links(cur, link_rows))  # reviewer SLA facts per link
        # guest answers by ref ("<prefix> #NN", one number per CV of the job: guest.job_refs); latest wins
        cur.execute("SELECT a.ref, a.action, a.reason, a.created_at FROM guest_answers a JOIN guest_links l ON l.id=a.link_id"
                    " WHERE l.shortlist_id=%s ORDER BY a.id", (sid,))
        latest = {a["ref"]: {"action": a["action"], "reason": a["reason"], "at": a["created_at"].isoformat()} for a in cur.fetchall()}
        refs = guestmod.cv_refs(cur, tenant, sid)
        held = {p["ref"]: p.get("held_reason") for p in guestmod.profiles(cur, tenant, sid, True, notify=False, live=by)[0] if p.get("held")}
        items = []
        for i in ids:
            if i in by:
                ref = refs.get(i)
                items.append({**by[i], "ref": ref, "answer": latest.get(ref),
                              "held": ref in held, "held_reason": held.get(ref)})
        gone = locks.withdrawn_on(cur, sid, tenant)
        for it in items:
            if staff and notes[it["cv_id"]]:
                it["rationale"] = notes[it["cv_id"]]
            it["withdrawn"] = gone.get(it["cv_id"])  # {at, reason} when hard-locked or placed through another job; null otherwise
        # per reviewer: decisions, decided, and the submittal with its next step (flow.py). `answer`/`answers` stay for old clients
        n_decided = flow.item_fields(cur, tenant, ports, j, sid, items, link_rows)
        return {"id": sid, "job_id": sl["job_id"], "job_title": j["title"], "unit": j["unit"], "created_at": sl["created_at"].isoformat(),
                "sent_at": min(l["created_at"] for l in link_rows).isoformat() if link_rows else None, "decided_count": n_decided,
                "items": items, "links": links,
                "answers": [{"ref": k, **v} for k, v in latest.items()], "check": secondpass.check(items, tenant)}

    def shortlist_reasons(body: dict) -> dict[str, str]:
        notes = body.get("rationales", {})
        if not isinstance(notes, dict) or any(
            not isinstance(v, str) or len(v.strip()) < 20 or "\x00" in v for v in notes.values()
        ):
            raise HTTPException(422, "Each shortlist reason must be at least 20 characters")
        return {key: value.strip() for key, value in notes.items()}

    @app.post("/api/shortlists")
    async def make_shortlist(request: Request, role: str = Depends(writer)):
        write_limited(request)
        body = await request.json()
        if not isinstance(body, dict) or not isinstance(body.get("job_id"), str) or not isinstance(body.get("cv_ids", []), list):
            raise HTTPException(400, "job_id and cv_ids are required")
        ids = list(dict.fromkeys(int(i) for i in body.get("cv_ids", [])
                                 if (isinstance(i, int) and not isinstance(i, bool)) or (isinstance(i, str) and i.isdigit() and len(i) < 12)))
        s = st(request)
        with s.db.tx(role) as cur:
            j = job_or_404(cur, body["job_id"])
            ids = job_cv_ids(cur, j["id"], ids)  # only CVs of this job: another job's CV never lands on the shortlist
            # Legacy callers omit the map. The recruiter UI sends it even when empty.
            notes = shortlist_reasons(body)
            if "rationales" in body:
                rows = views.ranked(cur, tenant, j, emit_event=False, include_bench=True, cv_ids=ids)["rows"]
                if any(r["band"] in ("C", "D") and str(r["cv_id"]) not in notes for r in rows):
                    raise HTTPException(422, "A shortlist reason is required for each band C or D candidate")
            cur.execute("INSERT INTO shortlists(job_id) VALUES (%s) RETURNING id", (body["job_id"],))
            sid = cur.fetchone()["id"]
            for pos, cid in enumerate(ids, 1):
                cur.execute("INSERT INTO shortlist_items(shortlist_id, cv_id, position, rationale) VALUES (%s,%s,%s,%s)",
                            (sid, cid, pos, notes.get(str(cid))))
            emit(cur, "shortlist.added", {"job_id": body["job_id"], "shortlist_id": sid, "n": len(ids)})
        sp, started = tenant.second_pass, None
        if sp["enabled"] and sp["on_shortlist"] and ids:  # the second check starts with the shortlist, on CVs without a current result
            with s.db.tx(role) as cur:
                todo, done = secondpass.plan(cur, s.engine, j, job_cv_ids(cur, j["id"], ids))
            todo = todo[: sp["max_cvs"]]
            started = {"run_id": None, "pending": 0, "already_done": len(done)}
            if todo:
                got = await launch_second_pass(s, j, todo, role, "shortlist", sid)
                started.update(run_id=got["run_id"], pending=got["pending"], n=got["n"], cached=got["cached"], estimate_usd=got["estimate_usd"])
        with s.db.tx(role) as cur:
            view = shortlist_view(cur, sid)
        return {**view, "second_pass": started}

    def job_cv_ids(cur, job_id: str, ids: list) -> list[int]:
        """The given ids that are CVs of this job, in the given order."""
        cur.execute("SELECT id FROM cv_documents WHERE job_id=%s AND id = ANY(%s)", (job_id, [i for i in ids if isinstance(i, int)]))
        mine = {r["id"] for r in cur.fetchall()}
        return [i for i in ids if i in mine]

    async def launch_second_pass(s, job: dict, todo: list[int], role: str, trigger: str, sid: int | None = None) -> dict:
        """Pending rows and second_pass.started now; the checks run in the background (inline with ATS_SECOND_PASS_SYNC=1, tests only)."""
        with s.db.tx(role) as cur:
            est = secondpass.estimate(cur, s.engine, job, todo, trigger)
        rid = await asyncio.to_thread(secondpass.start, s.engine, job, todo, role, trigger, sid, est)
        work = asyncio.to_thread(secondpass.run, s.engine, job, todo, rid, trigger, sid, role,
                                 replay_only=est["cache_only"] or not est["cold"])
        if os.environ.get("ATS_SECOND_PASS_SYNC") == "1":
            await work
            return {"run_id": rid, "pending": 0, **est}
        t = asyncio.create_task(work)
        s.tasks.add(t)
        t.add_done_callback(s.tasks.discard)
        return {"run_id": rid, "pending": len(todo), **est}

    def second_pass_on():
        if not tenant.second_pass["enabled"]:
            raise HTTPException(404, "the second check is not enabled for this deployment")

    @app.post("/api/jobs/{job_id}/second-pass")
    async def run_second_pass(job_id: str, request: Request, role: str = Depends(need(*tenant.second_pass["roles"]))):
        """A person asks for the second check on one CV or a batch. dry_run: the estimate only. A deployment can allow a manual cache miss to use the provider."""
        second_pass_on()
        write_limited(request)
        body = {}
        with contextlib.suppress(Exception):
            body = await request.json()
        raw = body.get("cv_ids") if isinstance(body, dict) else None
        if not isinstance(raw, list) or not raw or not all(isinstance(i, int) and not isinstance(i, bool) for i in raw):
            raise HTTPException(400, "cv_ids must be a non-empty list of CV ids")
        ids = list(dict.fromkeys(raw))
        mx = tenant.second_pass["max_cvs"]
        if len(ids) > mx:
            raise HTTPException(400, f"at most {mx} CVs per second check")
        s = st(request)
        with s.db.tx(role) as cur:
            j = job_or_404(cur, job_id)
            mine = job_cv_ids(cur, job_id, ids)
            if len(mine) != len(ids):
                raise HTTPException(404, "cv not found for this job")
            todo, done = secondpass.plan(cur, s.engine, j, ids)
            est = secondpass.estimate(cur, s.engine, j, todo, "manual")
        if body.get("dry_run") is True:
            return {"run_id": None, "dry_run": True, **est, "todo_cv_ids": todo, "already_done": len(done)}
        if not todo:
            return JSONResponse({"run_id": None, **est, "already_done": len(done)}, status_code=202)
        got = await launch_second_pass(s, j, todo, role, "manual")
        return JSONResponse({**got, "already_done": len(done)}, status_code=202)

    @app.delete("/api/shortlists/{sid}/items/{cv_id}")
    def remove_shortlist_item(sid: int, cv_id: int, request: Request, role: str = Depends(writer)):
        """Take a CV off a shortlist (the way through a `confirmed` manipulation finding). Refused once a review link exists:
        guest answers are keyed by position, and a sent link must not change under the guest."""
        write_limited(request)
        with st(request).db.tx(role) as cur:
            cur.execute("SELECT job_id FROM shortlists WHERE id=%s FOR NO KEY UPDATE", (sid,))
            if not cur.fetchone():
                raise HTTPException(404, "shortlist not found")
            cur.execute("SELECT 1 FROM guest_links WHERE shortlist_id=%s LIMIT 1", (sid,))
            if cur.fetchone():
                return JSONResponse({"link_exists": True, "detail": "a review link was already made from this shortlist; make a new shortlist instead"},
                                    status_code=409)
            cur.execute("DELETE FROM shortlist_items WHERE shortlist_id=%s AND cv_id=%s RETURNING position", (sid, cv_id))
            gone = cur.fetchone()
            if not gone:
                raise HTTPException(404, "cv is not on this shortlist")
            cur.execute("UPDATE shortlist_items SET position=position-1 WHERE shortlist_id=%s AND position>%s", (sid, gone["position"]))
            return shortlist_view(cur, sid, staff=True)

    @app.get("/api/shortlists")
    def list_shortlists(request: Request, all: int = 0, role: str = Depends(need())):
        """Sent shortlists the caller can see, newest first, with reviewers and counts (?all=1: also the ones with no link yet)."""
        with st(request).db.tx(role) as cur:
            return flow.list_shortlists(cur, tenant, include_unsent=bool(all))

    @app.get("/api/shortlists/{sid}")
    def get_shortlist(sid: int, request: Request, role: str = Depends(need())):
        with st(request).db.tx(role) as cur:
            view = shortlist_view(cur, sid, staff=role != security.VIEWER)
            if role == security.VIEWER:  # no role picked: aliases, and reviewer addresses masked (the sending team reads them)
                for_viewer(cur, role, view["job_id"], view["items"])
                for l in view.get("links") or []:
                    l["email"] = security.mask_email(l.get("email"))
            return view

    def send_notices(request: Request, job_id: str) -> list[dict]:
        """What the downstream systems say about this send, asked through their ports. Empty when no such adapter is loaded."""
        ports, out = st(request).ports, []
        if ports.budget is not None:
            with st(request).db.tx() as cur:
                j = views.get_job(cur, job_id) or {"id": job_id}
            b = ports.budget.check(handoff.position_ref(j))
            if b.get("blocked") or b.get("slots_free", 1) < 1:
                out.append({"kind": "budget", "slots_free": b.get("slots_free"), "reason": b.get("reason")})
        held = ports.hire.held() if ports.hire is not None and hasattr(ports.hire, "held") else None
        if held:
            out.append({"kind": "sync_locked", **held})
        return out

    @app.post("/api/shortlists/{sid}/links")
    async def make_link(sid: int, request: Request, role: str = Depends(writer)):
        limited(link_limit, request)
        body = await request.json()
        hours = int(body.get("expiry_hours") or tenant.guest.get("default_hours", 72))
        if hours not in (24, 48, 72):
            raise HTTPException(400, "expiry_hours must be 24, 48 or 72")
        blind = bool(body.get("blind")) or bool(tenant.guest.get("always_blind"))
        s, recips, keys = st(request), None, []
        if body.get("recipients") is not None:  # one link per named reviewer, delivered through the outbox to the mail port
            try:
                recips = flow.clean_recipients(body["recipients"])
            except flow.RecipientError as e:
                raise HTTPException(400, str(e)) from None
            if s.ports.mail is None:
                raise HTTPException(503, "mail delivery is not set up")
        base_url = linksec.public_base(request)  # never a host the client picked
        with s.db.tx(role) as cur:
            # Serialize sends so two partial sends cannot assign one destination to different required roles.
            cur.execute("SELECT job_id FROM shortlists WHERE id=%s FOR NO KEY UPDATE", (sid,))
            sl = cur.fetchone()
            if not sl:
                raise HTTPException(404, "shortlist not found")
            if recips:
                try:
                    flow.check_assignments(cur, tenant, sid, recips)
                except flow.RecipientError as e:
                    raise HTTPException(400, str(e)) from None
            job_row = views.get_job(cur, sl["job_id"])
            if pilot:
                pilot.require_recipients(request.state.grant, job_row, recips)
            cur.execute("SELECT cv_id, rationale FROM shortlist_items WHERE shortlist_id=%s ORDER BY position", (sid,))
            saved = {r["cv_id"]: r["rationale"] for r in cur.fetchall()}
            ids = list(saved)
            if blk := locks.send_blocked(cur, sid, sl["job_id"], tenant):  # a person locked for another pod or job is not sent
                return JSONResponse(blk, status_code=409)
            rk = {r["cv_id"]: r for r in views.ranked(cur, tenant, job_row, emit_event=False, include_bench=True, cv_ids=ids)["rows"]}
            chk = secondpass.check([rk[i] for i in ids if i in rk], tenant)  # the integrity gate: no override flag for a failed check
            if chk["status"] == "failed":
                secondpass.emit_check(cur, tenant, sid, sl["job_id"], chk, actor=role, blocked=True)
                return JSONResponse({"needs_review": True, "check": chk}, status_code=409)
            if chk["status"] == "pending":
                return JSONResponse({"pending": True, "check": chk}, status_code=409)
            unchecked = chk["n"] if chk["status"] == "unavailable" else 0
            unchecked_reasons = {str(r["cv_id"]): r["kind"] for r in chk["reasons"]} if unchecked else {}
            reviewed_reasons = body.get("unchecked_reasons", unchecked_reasons)
            if unchecked and (body.get("confirm_unchecked") is not True or reviewed_reasons != unchecked_reasons):
                return JSONResponse({"needs_confirm_unchecked": True, "n": unchecked, "check": chk}, status_code=409)
            kw = [i for i in ids if rk.get(i, {}).get("keyword_only")]
            if kw and body.get("confirm_keyword_only") is not True:
                return JSONResponse({"needs_confirm": True, "keyword_only_count": len(kw)}, status_code=409)
            # A draft can outlive a band change. Validate against the same current rows as the send.
            notes = shortlist_reasons(body)
            needed = [i for i in ids if rk.get(i, {}).get("band") in ("C", "D") and not saved[i]]
            missing = [i for i in needed if str(i) not in notes]
            if missing:
                return JSONResponse({"reason": "rationale_required", "cv_ids": missing}, status_code=409)
            for cid in needed:
                cur.execute("UPDATE shortlist_items SET rationale=%s WHERE shortlist_id=%s AND cv_id=%s",
                            (notes[str(cid)], sid, cid))
            # every gate above ran once for the whole send; from here one link per reviewer (or the one old-style link)
            made = [guestmod.new_link(cur, sid, hours, blind, kw, rc and rc["audience"], rc and rc["email"]) for rc in (recips or [None])]
            link, held_cvs = made[0], set()
            if kw:
                emit(cur, "shortlist.keyword_confirm", {"job_id": sl["job_id"], "k": len(kw), "n": len(ids), "choice": "send"})
            if blind:
                profs, comp = guestmod.profiles(cur, tenant, sid, True)
                by_ref = {r: i for i, r in guestmod.cv_refs(cur, tenant, sid).items()}
                held_cvs = {by_ref[p_["ref"]] for p_ in profs if p_.get("held") and p_["ref"] in by_ref}  # held back: not sent, so not submitted
                removed = sum(v for p_ in profs for v in (p_.get("removed") or {}).values() if isinstance(v, int)) or comp.get("pii_tokens_masked_count", 0)
                emit(cur, "identity.hidden", {"job_id": sl["job_id"], "shortlist_id": sid, "removed": removed})
            if chk["status"] == "passed":
                secondpass.emit_check(cur, tenant, sid, sl["job_id"], chk, actor=role, link_id=link["id"])
            if unchecked:
                emit(cur, "shortlist.sent_unchecked", {"job_id": sl["job_id"], "shortlist_id": sid, "link_id": link["id"], "n": unchecked,
                                                       "reasons": sorted({r["kind"] for r in chk["reasons"]})}, actor=role)
            emit(cur, "guest.link_sent", {"job_id": sl["job_id"], "shortlist_id": sid, "link_id": link["id"], "blind": blind, "expiry_hours": hours,
                                       "keyword_only_count": len(kw), "n_items": len(ids)}
                 | ({"link_ids": [m["id"] for m in made], "audiences": [m["audience"] for m in made]} if recips else {}))
            if recips:
                keys = [flow.queue_mail(cur, m, job_row, len(ids), base_url, tenant, s.ports) for m in made]
            subs = flow.submit_shortlist(cur, sid, job_row, held_cvs)  # the next step needs something to act on (pod lock, status route)
            soft = locks.soft_elsewhere(cur, tenant, sid, sl["job_id"])  # in a final interview elsewhere, not blocking here: told, not refused
            common = {"keyword_only_count": len(kw), "unchecked_count": unchecked, "check": chk,
                      "notices": send_notices(request, sl["job_id"]) + ([{"kind": "soft_locked", "cv_ids": soft}] if soft else []),
                      "submittals": subs}
        if not recips:
            link.pop("shortlist_id", None)
            return {**link, "delivery": {"status": "none", "at": None}, **common}
        await flow.deliver_now(s.outbox, keys)  # the reply already says whether the mail port took each link
        with s.db.tx(role) as cur:
            dv = flow.delivery(cur, flow.link_rows(cur, sid))
        for m in made:
            m.pop("shortlist_id", None)
        return {"links": [{**m, "delivery": dv.get(m["id"], {"status": "queued", "at": None})} for m in made], **common}

    @app.post("/api/links/{lid}/revoke")
    def revoke(lid: int, request: Request, role: str = Depends(writer)):
        write_limited(request)
        with st(request).db.tx(role) as cur:
            cur.execute("UPDATE guest_links SET revoked=true WHERE id=%s RETURNING *", (lid,))
            l = cur.fetchone()
            if not l:
                raise HTTPException(404, "link not found")
            linksec.scrub_mail(cur, lid)  # a mail still queued for this link never goes out, and its key leaves the outbox
            emit(cur, "link.revoked", {"link_id": lid, "shortlist_id": l["shortlist_id"]})
            return flow.public_links(cur, [l])[0]

    def live_link(cur, token, request):
        """Inside the request's transaction, after guard.link() passed: a link revoked in between still gets its 410."""
        l = guestmod.find(cur, token)
        if not l:
            raise HTTPException(404, "link not found")
        identity.require_recipient(cur, request, l)
        if guestmod.link_status(l) != "active":
            raise HTTPException(410, guestmod.gone_info(cur, l))
        return l

    @app.get("/api/guest/{token}")
    def guest_get(token: str, request: Request):
        guard.link(st(request).db, token, "open", request)  # 429 / 404 / 410 (a dead link's attempt is logged on the link)
        with st(request).db.tx("admin") as cur:  # token-authenticated; no recruiter role involved
            l = live_link(cur, token, request)
            cur.execute("SELECT s.job_id, j.title, j.unit FROM shortlists s JOIN jobs j ON j.id=s.job_id WHERE s.id=%s", (l["shortlist_id"],))
            sl = cur.fetchone()
            kwids = list(l["keyword_cv_ids"] or [])
            profs, comp = guestmod.profiles(cur, tenant, l["shortlist_id"], l["blind"], keyword_ids=kwids, link_id=l["id"])
            profs = locks.mask_withdrawn(cur, tenant, l, profs)  # a person locked elsewhere: {ref, withdrawn: true}, nothing else
            disclosure = {"keyword_only_count": l["keyword_only_count"], "text_key": "keyword_screened"} if l["keyword_only_count"] else None
            emit(cur, "guest.opened", {"job_id": sl["job_id"], "link_id": l["id"], "blind": l["blind"]}, actor="guest")
            linksec.record(cur, l["id"], "open", "ok", request)
            return {"job_title": sl["title"], "unit": sl["unit"], "expires_at": l["expires_at"].isoformat(), "blind": l["blind"],
                    "audience": l.get("audience"),  # who this link was prepared for; never the address, never another reviewer's answers
                    "scope": {"view": "blind" if l["blind"] else "named", "actions": list(linksec.ACTIONS), "people": len(profs)},
                    "actions": tenant["ui"]["guestActions"], "profiles": profs, "compliance": comp, "disclosure": disclosure}

    @app.post("/api/guest/{token}/answer")
    async def guest_answer(token: str, request: Request):
        guard.link(st(request).db, token, "answer", request)
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001  not JSON: refused below like any bad body
            body = {}
        body = body if isinstance(body, dict) else {}
        ref = body.get("ref") if isinstance(body.get("ref"), str) else None
        with st(request).db.tx("admin") as cur:
            l = live_link(cur, token, request)
            if blk := locks.answer_blocked(cur, tenant, l, ref):
                linksec.record(cur, l["id"], "answer", "refused", request, ref)
                return JSONResponse(blk, status_code=409)
            try:
                out = guestmod.record_answer(cur, tenant, l, body)
            except guestmod.AnswerError as e:  # outside the link's scope or a bad body: logged on the link, nothing else kept
                linksec.record(cur, l["id"], "answer", "refused", request, ref if ref in guestmod.shortlist_refs(cur, tenant, l["shortlist_id"]) else None)
                return JSONResponse({"detail": e.msg}, status_code=e.status)
            linksec.record(cur, l["id"], "answer", "ok", request, ref)
            flow.after_answer(cur, tenant, l, ref)  # decision.logged once when the reviewer set has answered
            return out

    # ---- pod locks, submittals -------------------------------------------------------------
    @app.get("/api/candidates/{cid}/locks")
    def cand_locks(cid: int, request: Request, job_id: str | None = None, role: str = Depends(need())):
        with st(request).db.tx(role) as cur:
            pod = None
            if job_id:
                pod = job_or_404(cur, job_id).get("pod_id")
            lk = views.lock_for(cur, tenant, cid, pod)
            return lk or {"status": "AVAILABLE", "message": "", "blocks": False}

    @app.post("/api/submittals/{sid}/status")
    async def submittal_status(sid: int, request: Request, role: str = Depends(need(*tenant.permission("submittal_status")))):
        write_limited(request)
        body = await request.json()
        body = body if isinstance(body, dict) else {}
        status = body.get("status")
        if status not in submittals.SETTABLE:
            raise HTTPException(400, f"status must be one of {', '.join(sorted(submittals.SETTABLE))}")
        with st(request).db.tx(role) as cur:
            locks.hold_for_submittal(cur, sid)  # the person first, then the submittal: two pods on one person queue, never deadlock
            cur.execute("SELECT * FROM submittals WHERE id=%s FOR UPDATE", (sid,))
            s = cur.fetchone()
            if not s:  # pod RLS hides other pods' submittals: not yours reads the same as not found
                raise HTTPException(404, "submittal not found")
            why = submittals.verdict(s["status"], status)
            if why not in ("ok", "noop"):
                raise HTTPException(409, why)
            cols: dict = {}
            if why == "ok" and status in submittals.FLOW:  # a forward step: its data, every reviewer's approval, the budget (steps.py)
                try:
                    cols = steps.fields(tenant, status, body)
                except steps.StepError as e:
                    raise HTTPException(e.status, e.msg) from None
                if blk := steps.gate(cur, tenant, s):
                    return JSONResponse(blk, status_code=409)
                if blk := steps.budget_refusal(cur, st(request).ports, s["job_id"], cols.get("offer_amount")):
                    return JSONResponse(blk, status_code=409)
            if why == "ok" and (blk := locks.move_blocked(cur, s, status, tenant)):
                return JSONResponse(blk, status_code=409)
            if why == "ok" and status == "PLACED":
                cur.execute("SELECT id FROM candidate_submittals(%s) WHERE status='PLACED' AND id<>%s", (s["candidate_id"], sid))
                if cur.fetchone():
                    raise HTTPException(409, "already placed with another pod")
            if why == "ok":
                why_out = ""
                if status in submittals.EXITS:
                    note = body.get("reason")
                    if not isinstance(note, str) or not 1 <= len(note.strip()) <= 200:
                        raise HTTPException(400, "A reason of 1 to 200 characters is required")
                    why_out = note.strip()
                cur.execute("UPDATE submittals SET status=%s, exit_reason=%s WHERE id=%s", (status, why_out or None, sid))
                steps.write(cur, sid, cols)
                emit(cur, "submittal.moved", {"submittal_id": sid, "candidate_id": s["candidate_id"], "job_id": s["job_id"],
                                              "from": s["status"], "to": status, **steps.event_props(cols)})
            key = flow.placement_key(s["candidate_id"], sid)
            if status == "PLACED":  # a repeat of PLACED re-runs the cancel, the bind and the keyed enqueue: all no-ops the second time
                cur.execute("SELECT cancel_other_submittals(%s, %s)", (s["candidate_id"], sid))
                handoff.place(cur, st(request).ports, s)  # position bound, hire event with the downstream refs queued (handoff.py)
            # sync: what the downstream system did with the hire event (queued, or held while it is locked); null before PLACED
            sync = flow.sync_states(cur, st(request).ports, [key]).get(key) if status == "PLACED" else None
            now = locks.recompute(cur, s["candidate_id"])
            if why == "ok":
                locks.released(cur, tenant, s, status, now)  # a finalist or offer let go: free in every pod again
            cur.execute("SELECT * FROM submittals WHERE id=%s", (sid,))
            return {"id": sid, "status": status, "global_lock_status": now,
                    "next_status": submittals.next_of(status), "moved": why == "ok", "sync": sync, **steps.facts(tenant, role, cur.fetchone())}

    # ---- degraded mode: health, probe, allowance, re-score ---------------------------------------
    @app.get("/api/inspector/health")
    def insp_health(request: Request, role: str = Depends(need("fde", "admin"))):
        with st(request).db.tx(role) as cur:
            cur_state = degraded.sync(cur)
            m = degraded.shares(cur)
            return {"current": cur_state, "windows": degraded.windows(cur), "incidents": degraded.incidents(cur), **m}

    @app.get("/api/inspector/outbox/dead")
    def outbox_dead(request: Request, role: str = Depends(need("fde", "admin"))):
        with st(request).db.tx(role) as cur:
            return {"max_attempts": outbox.MAX_ATTEMPTS, "items": outbox.dead_letters(cur)}

    @app.post("/api/inspector/outbox/{oid}/retry")
    async def outbox_retry(oid: int, request: Request, role: str = Depends(need("fde"))):
        ops_limited(request)
        s = st(request)
        with s.db.tx(role) as cur:
            if not outbox.retry_dead(cur, oid):
                raise HTTPException(409, "not a dead letter")
        await s.outbox.run_once()
        return {"ok": True}

    @app.post("/api/ai/probe")
    async def probe(request: Request, role: str = Depends(need("fde"))):
        ops_limited(request)
        s = st(request)
        r = await asyncio.to_thread(s.engine.probe_ai, role)
        await s.outbox.run_once()
        return r

    @app.post("/api/ai/incidents/updates")
    async def incident_update(request: Request, role: str = Depends(need("fde"))):
        ops_limited(request)
        body = await request.json()
        note = str(body.get("note") or "").strip()
        if not note:
            raise HTTPException(400, "note required")
        s = st(request)
        with s.db.tx(role) as cur:
            hold = setting(cur, "provider_hold")
            if not hold or not support.post_update(cur, hold["ref"], note, role):
                raise HTTPException(409, "no open incident")
        await s.outbox.run_once()
        return {"ok": True}

    @app.get("/api/allowance")
    def get_allowance(request: Request, role: str = Depends(need(*tenant.permission("show_cost")))):
        with st(request).db.tx(role) as cur:
            return allowance.overview(cur, tenant)

    @app.post("/api/allowance/requests", status_code=201)
    async def allowance_request(request: Request, role: str = Depends(need_ops(*tenant.permission("allowance_request", ("admin",))))):
        ops_limited(request)
        body = await request.json()
        try:
            amount = round(float(body.get("amount_usd")), 2)
        except (TypeError, ValueError):
            raise HTTPException(400, "amount_usd must be a number") from None
        reason = str(body.get("reason") or "").strip()
        if amount <= 0 or amount > allowance.limits(tenant)[0]:
            raise HTTPException(400, f"amount_usd must be between 0 and {allowance.limits(tenant)[0]:.2f}")
        if len(reason) < allowance.MIN_REASON:
            raise HTTPException(422, "reason too short")
        s = st(request)
        with s.db.tx(role) as cur:
            r = allowance.request(cur, amount, reason, role, tenant)
        await s.outbox.run_once()  # the ticket id comes back through the outbox
        with s.db.tx(role) as cur:
            cur.execute("SELECT * FROM allowance_requests WHERE id=%s", (r["id"],))
            return allowance.row_view(cur, cur.fetchone(), tenant)

    async def _decide(rid: int, approve: bool, request: Request, role: str):
        body = {}
        with contextlib.suppress(Exception):
            body = await request.json()
        s = st(request)
        with s.db.tx(role) as cur:
            try:
                done = allowance.decide(cur, tenant, rid, approve, (body.get("note") or None), role)
            except allowance.AllowanceError as e:
                raise HTTPException(e.status, e.msg) from None
            if not done:
                raise HTTPException(409, "request not pending")
            if approve and allowance.month_spent(cur) < allowance.cap(cur, tenant):
                set_setting(cur, "budget_held", False)  # the hold lifts at approval, not at the next scoring call
            degraded.sync(cur)
        await s.outbox.run_once()
        with s.db.tx(role) as cur:
            cur.execute("SELECT * FROM allowance_requests WHERE id=%s", (rid,))
            return allowance.row_view(cur, cur.fetchone(), tenant)

    @app.post("/api/allowance/requests/{rid}/approve")
    async def allowance_approve(rid: int, request: Request, role: str = Depends(need_ops(*tenant.permission("allowance_approve", ("fde",))))):
        ops_limited(request)
        return await _decide(rid, True, request, role)

    @app.post("/api/allowance/requests/{rid}/decline")
    async def allowance_decline(rid: int, request: Request, role: str = Depends(need_ops(*tenant.permission("allowance_approve", ("fde",))))):
        ops_limited(request)
        return await _decide(rid, False, request, role)

    @app.post("/api/jobs/{job_id}/rescore-ai", status_code=202)
    async def rescore_ai(job_id: str, request: Request, role: str = Depends(need_ops(*tenant.permission("rescore_ai")))):
        ops_limited(request)
        body = await request.json()
        if body.get("scope") != "fallback":
            raise HTTPException(400, "scope must be 'fallback'")
        s = st(request)
        with s.db.tx(role) as cur:
            j = job_or_404(cur, job_id)
            deg = degraded.sync(cur)
            if deg:
                return JSONResponse({"detail": "AI is still unavailable", "degraded": deg["cause"]}, status_code=409)
            rows = s.engine.fallback_rows(cur, job_id)
        if not rows:
            raise HTTPException(409, "nothing to re-score")
        est_cv = tenant.est_cost_per_cv()
        n_cred = sum(1 for r in rows if r["reason"] == "ai_quota")  # incident rows are credited, the rest count against the allowance
        with s.db.tx(role) as cur:
            left, cleft = max(0.0, allowance.cap(cur, tenant) - allowance.month_spent(cur)), allowance.credited_left(cur, tenant)
        if not allowance.provider_only() and ((len(rows) - n_cred) * est_cv > left or n_cred * est_cv > cleft):
            return JSONResponse({"detail": "estimate is over what is left of the AI allowance", "est_cost_usd": round(len(rows) * est_cv, 4),
                                 "allowance_left_usd": round(left, 4), "credited_left_usd": round(cleft, 4)}, status_code=409)
        rid = s.engine.create_run(job_id, [f"cv-{r['id']}" for r in rows], role, emit_upload=False)
        with s.db.tx(role) as cur:
            cur.execute("UPDATE runs SET kind='rescore' WHERE id=%s", (rid,))
        t = asyncio.create_task(s.engine.rescore_async(rid, j, rows, role))
        s.tasks.add(t)
        t.add_done_callback(s.tasks.discard)
        return {"run_id": rid, "n": len(rows), "est_cost_usd": round(len(rows) * tenant.est_cost_per_cv(), 4)}

    if os.environ.get("ATS_TEST_HOOKS") == "1":  # e2e only; never set on a node
        @app.post("/api/admin/test/allowance-cap")
        async def test_allowance_cap(request: Request, role: str = Depends(need("fde"))):
            body = await request.json()
            v = body.get("cap_usd")
            s = st(request)
            with s.db.tx(role) as cur:
                set_setting(cur, "test_cap_usd", None if v is None else float(v))
                degraded.sync(cur)
            return {"ok": True, "cap_usd": v}

    export.register(app)
    chase.register(app, tenant, st=st, writer=writer, reader=need(), limit=lambda r: limited(link_limit, r), shortlist_view=shortlist_view)
    steps.register(app, tenant, st=st, need=need, limit=lambda r: limited(link_limit, r))  # ask a reviewer again, change the offer amount
    mailtpl.register(app, tenant, st=st, reader=need(), writer=writer)  # review email: preview before send, the sent copy per reviewer
    linksec.register(app, tenant, st=st, writer=writer, reader=need(), limit=lambda r: limited(link_limit, r), job_of=job_or_404)
    __import__("ats_core.pool", fromlist=["register"]).register(app, tenant, st=st, need=need, limited=limited, rate=security.RateLimit(60, 60))  # GET /api/pool

    # ---- inspector -------------------------------------------------------------------------
    @app.get("/api/inspector/events")
    def insp_events(request: Request, after: int = 0, role: str = Depends(need("fde", "admin", "viewer"))):
        with st(request).db.tx(role) as cur:
            cur.execute("SELECT id, ts, name, props, metric, summary, cost_usd, cached, level, actor, run_id, cv_id FROM events WHERE id>%s ORDER BY id LIMIT 500", (after,))
            rows = export.visible(cur, cur.fetchall())  # events of jobs this role cannot see (restricted tier) stay out
            if role == security.VIEWER:  # typed reasons, notes and audiences are for the ops roles' Inspector only
                rows = [{**r, "props": tevents.public_props(r["name"], r["props"] or {})} for r in rows]
            return [{**r, "ts": r["ts"].isoformat(), "cost_usd": None if r["cost_usd"] is None else float(r["cost_usd"])} for r in rows]

    @app.get("/api/inspector/runs")
    def insp_runs(request: Request, role: str = Depends(need("fde", "admin", "viewer"))):
        with st(request).db.tx(role) as cur:
            cur.execute("""SELECT r.id, r.id AS run_id, r.job_id, r.created_at AS started, r.finished_at AS finished, r.status, r.total AS cvs, r.cost_usd,
                 extract(epoch FROM (COALESCE(r.finished_at, now()) - r.created_at)) AS duration_s,
                 (SELECT count(*) FROM ai_calls a WHERE a.run_id=r.id AND a.cache_hit) AS cache_hits,
                 (SELECT count(*) FROM ai_calls a WHERE a.run_id=r.id AND NOT a.cache_hit AND a.screened_by='ai') AS ai_calls
                 FROM runs r ORDER BY r.id DESC LIMIT 100""")
            return [{**r, "started": r["started"].isoformat(), "finished": r["finished"].isoformat() if r["finished"] else None,
                     "cost_usd": float(r["cost_usd"]), "duration_s": round(float(r["duration_s"]), 1)} for r in cur.fetchall()]

    @app.get("/api/inspector/ai-calls")
    def insp_ai_calls(request: Request, run_id: int | None = None, role: str = Depends(need("fde", "admin", "viewer"))):
        with st(request).db.tx(role) as cur:
            cur.execute("""SELECT id, ts, run_id, cv_id, job_id, model, tokens_in, tokens_out, cost_usd, cache_hit, latency_ms, screened_by, fallback_reason
                 FROM ai_calls WHERE screened_by='ai' AND (job_id IS NULL OR job_id IN (SELECT id FROM jobs))
                 AND (%s::bigint IS NULL OR run_id=%s) ORDER BY id DESC LIMIT 500""", (run_id, run_id))  # jobs this role cannot see stay out
            return [{**r, "ts": r["ts"].isoformat(), "cost_usd": float(r["cost_usd"])} for r in cur.fetchall()]

    @app.get("/api/inspector/metrics")
    def insp_metrics(request: Request, role: str = Depends(need())):  # aggregates only (public in /api/telemetry/export?what=metrics): every role, free roles included
        with st(request).db.tx(role) as cur:
            m = metrics.compute(cur, tenant)
            m["ai_on"] = bool(setting(cur, "ai_on", True))
            m["fault"] = setting(cur, "fault") or handoff.lock_on(st(request).ports)
            return m

    @app.post("/api/inspector/kill")
    async def kill(request: Request, role: str = Depends(need("fde", "admin"))):
        ops_limited(request)
        body = await request.json()
        on = bool(body.get("ai_on"))
        if pilot and on:
            raise HTTPException(403, "AI reactivation is disabled in pilot")
        with st(request).db.tx(role) as cur:
            set_setting(cur, "ai_on", on)
            set_setting(cur, "kill_reason", None if on else body.get("reason"))
            emit(cur, "ai.on" if on else "ai.off", {"reason": body.get("reason"), "role": role})
            degraded.sync(cur)
        return {"ai_on": on}

    @app.post("/api/inspector/fault")
    async def fault(request: Request, role: str = Depends(need("fde"))):
        ops_limited(request)
        body = await request.json()
        f = body.get("fault")
        s = st(request)
        lock = handoff.lock_fault(s.ports)  # this deployment's downstream lock (payroll, ERP), named by its adapter
        if f not in (None, "ai_timeout", "low_confidence", "provider_limit") and (f is None or f != lock):
            raise HTTPException(400, "unknown fault")
        with s.db.tx(role) as cur:
            # one fault at a time, as the Inspector shows it: a lock clears an AI fault, an AI fault or clear releases the lock
            set_setting(cur, "fault", None if f == lock else f)
            due = handoff.set_lock(cur, s.ports, f is not None and f == lock)
            emit(cur, "fault.set", {"fault": f, **({"system": handoff.system_name(s.ports)} if f is not None and f == lock else {})})
            if f == "provider_limit":
                degraded.open_provider(cur, actor=role, reason="injected fault")
            degraded.sync(cur)
        await flow.deliver_now(s.outbox, due)  # released: the held hire events go now, not at their next backoff
        return {"fault": f}

    # ---- hand-offs: what each downstream system did with a placed person ------------------------------
    @app.get("/api/handoffs")
    def handoffs(request: Request, role: str = Depends(need())):
        with st(request).db.tx(role) as cur:
            return handoff.rows(cur, tenant, st(request).ports)

    @app.post("/api/handoffs/{oid}/retry")
    async def handoff_retry(oid: int, request: Request, role: str = Depends(need(*tenant.permission("submittal_status")))):
        """Send a failed hand-off again (the dead-letter retry, from the hand-off list). Same key: the receiver still dedupes."""
        ops_limited(request)
        s = st(request)
        with s.db.tx(role) as cur:
            row = handoff.visible(cur, oid)
            if not row:
                raise HTTPException(404, "hand-off not found")
            if not outbox.retry_dead(cur, oid):
                raise HTTPException(409, "not failed")
        await flow.deliver_now(s.outbox, [row["idempotency_key"]])
        with s.db.tx(role) as cur:
            return next((i for i in handoff.rows(cur, tenant, s.ports)["items"] if i["id"] == oid), {"id": oid})

    @app.post("/api/events")
    async def post_event(request: Request, role: str = Depends(need())):
        """UI telemetry only: whitelisted names, typed props, a server-built sentence. Viewers record nothing."""
        if not ev_limit.allow(security.client_ip(request)):
            raise HTTPException(429, "too many events")
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(400, "bad json")
        name = body.get("name") if isinstance(body, dict) else None
        props = security.clean_ui_event(name, (body.get("props") or {}) if isinstance(body, dict) else None)
        if props is None:
            raise HTTPException(400, "event not accepted from the browser")
        if role == security.VIEWER:  # anonymous visitors must not move judged metrics
            return {"ok": True, "ignored": True}
        with st(request).db.tx(role) as cur:
            emit(cur, name, {**props, "source": "ui"})
        return {"ok": True}

    reset_complete = False

    @app.post("/api/admin/reset")
    async def admin_reset(request: Request, wait: int = 0, role: str = Depends(need("fde"))):
        """202 and a background reset (a `demo.reset` event marks the end); GET polls `running`. ?wait=1 runs inline.
        Rate-limited per IP and site-wide: with open role switching anyone can press it."""
        s = st(request)
        if writes or any(not task.done() for task in s.tasks):
            raise HTTPException(409, "A run is in progress. Retry reset when it finishes.")
        limited(reset_limit, request)
        limited(reset_all, request, "all")
        if not _reset_lock.acquire(blocking=False):
            return JSONResponse({"ok": True, "running": True}, status_code=202)
        nonlocal reset_complete
        reset_complete = False

        def restore():
            nonlocal reset_complete
            try:
                result = resetmod.reset(s.db, s.engine, tenant, s.ports)
                if not result.get("demo_pool", {}).get("ok", True):
                    raise RuntimeError("Incomplete demo package replay")
                reset_complete = True
                return result
            finally:
                _reset_lock.release()

        if wait:
            return await asyncio.to_thread(restore)

        def work():
            try:
                restore()
            except Exception:
                logging.getLogger("ats.reset").exception("background reset failed")

        threading.Thread(target=work, daemon=True, name="demo-reset").start()
        return JSONResponse({"ok": True, "running": True}, status_code=202)

    @app.get("/api/admin/reset")
    def admin_reset_status(role: str = Depends(need("fde"))):
        return {"running": _reset_lock.locked(), "ok": reset_complete}

    imports.register(app, tenant, need=need, writer=writer, limited=limited, job_or_404=job_or_404, launch=launch, meta=_meta, intake_on=intake_on)
    if pilot:  # outermost: establish identity before the read cache or any role/pod lookup
        app.middleware("http")(pilot.authorize)
    return app


def intake_forget(cur, job_id: str) -> int:
    """Delete the CVs the feed brought into this job (scores, lines, overrides, reviews cascade; shortlist entries go); forget the cursor."""
    imports.lock_source(cur, job_id, "jobboard")
    cur.execute("SELECT 1 FROM runs WHERE job_id=%s AND source='jobboard' AND status IN ('queued','running')", (job_id,))
    if cur.fetchone():
        raise HTTPException(409, "Wait for the job board import to finish")
    cur.execute("SELECT id FROM cv_documents WHERE job_id=%s AND parsed_meta->>'source'='job_board'", (job_id,))
    ids = [d["id"] for d in cur.fetchall()]
    if ids:  # the candidate master rows stay (other jobs or submittals may hold them); a re-pull finds the same person again
        cur.execute("DELETE FROM shortlist_items WHERE cv_id = ANY(%s)", (ids,))
        files.forget(cur, ids)  # their original bytes too, unless another document uses them
        cur.execute("DELETE FROM cv_documents WHERE id = ANY(%s)", (ids,))
    cur.execute("DELETE FROM intake_items WHERE job_id=%s AND source='jobboard'", (job_id,))
    return len(ids)


def _lazy():
    return create_app()


def __getattr__(name):  # `uvicorn ats_core.app:app` builds the app on first access
    if name == "app":
        a = create_app()
        globals()["app"] = a
        return a
    raise AttributeError(name)
