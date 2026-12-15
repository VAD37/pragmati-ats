"""GET /api/pool: the shared talent pool. Who exists, where they were ranked, who is locked. Tenant-agnostic; read-only.

Every query runs in the caller's RLS transaction (db.tx(role)), so a pod-scoped role sees only its pod's demands and the people ranked
there. Lock state is read only (candidates.global_lock_status and candidate_submittals()); a lock held by a pod the caller may not see
shows its status with `pod: null`. Pods are named by `pods.name`, never `client_name`.
"""
from __future__ import annotations

from fastapi import Depends, FastAPI, Request

from ats_core import views
from ats_core.engine import load_extraction

STATUSES = ("available", "soft_locked", "hard_locked", "placed", "bench")
LOCKERS = views.LOCKERS
RANK = views.RANK_STATUS
SEEN_MAX, SKILLS_MAX, LIMIT_MAX = 5, 5, 500
SOURCE_LABEL = {"internal_bench": "Internal bench", "external_direct": "Direct", "external_agency": "Agency"}


def _ref(tenant, cand: dict) -> str:
    """Blind tenants: `{ref_prefix} #NN`, NN = the person's candidate id (stable for the pool page, the same for every role and filter).
    Other tenants: the name."""
    if tenant.guest.get("always_blind"):
        return f"{tenant.guest.get('ref_prefix') or 'Candidate'} #{cand['id']:02d}"
    return cand["display_name"]


def _profile(docs: list[dict]) -> tuple[str, float | None, list[str]]:
    """role, years, skills from the stored CV extraction (the newest document that has one): latest role title, else the role family."""
    for d in sorted(docs, key=lambda d: d["id"], reverse=True):
        if not d.get("extraction"):
            continue
        try:
            ex = load_extraction(d["extraction"])
        except Exception:  # noqa: BLE001, S112 - an unreadable extraction just leaves the profile blank
            continue
        roles = [f.value for f in ex.facts if f.kind == "role" and f.value.get("title")]
        roles.sort(key=lambda v: (str(v.get("end") or "9999") in ("", "present", "Present", "now"), str(v.get("start") or "")), reverse=True)
        role = roles[0]["title"] if roles else (ex.role_family or "").replace("_", " ").strip()
        skills: list[str] = []
        for f in ex.facts:
            n = f.value.get("name") if f.kind == "skill" else None
            if n and n not in skills:
                skills.append(n)
        years = round(float(ex.total_years), 1) if ex.total_years else None
        return role, years, skills[:SKILLS_MAX]
    return "", None, []


def _stages(cur, ids: list[int], pod_name: dict) -> dict[int, list[dict]]:
    """{candidate_id: [{job_id, job_title, pod, status, steps: [{status, at}]}]}: the submittals the caller may see (RLS: a pod lead
    sees its own pod's only), each with the steps it reached and when. Another pod's hold is not here; it shows as the lock."""
    if not ids:
        return {}
    cur.execute("SELECT s.id, s.candidate_id, s.job_id, s.status, s.created_at, j.title, j.pod_id FROM submittals s JOIN jobs j ON j.id=s.job_id"
                " WHERE s.candidate_id = ANY(%s) ORDER BY s.id", (ids,))
    subs = cur.fetchall()
    moves: dict[str, list] = {}
    if subs:
        cur.execute("SELECT props->>'submittal_id' AS sid, props->>'to' AS st, min(ts) AS at FROM events WHERE name='submittal.moved'"
                    " AND props->>'submittal_id' = ANY(%s) GROUP BY 1, 2 ORDER BY 3", ([str(s["id"]) for s in subs],))
        for m in cur.fetchall():
            moves.setdefault(m["sid"], []).append(m)
    out: dict[int, list[dict]] = {}
    for s in subs:
        steps = [{"status": "SUBMITTED", "at": s["created_at"].isoformat()}]
        steps += [{"status": m["st"], "at": m["at"].isoformat()} for m in moves.get(str(s["id"]), []) if m["st"] != "SUBMITTED"]
        if steps[-1]["status"] != s["status"]:  # seeded or moved before events were kept: the stage without a time
            steps.append({"status": s["status"], "at": None})
        out.setdefault(s["candidate_id"], []).append({"job_id": s["job_id"], "job_title": s["title"], "pod": pod_name.get(s["pod_id"]),
                                                      "status": s["status"], "steps": steps})
    return out


def _holds(cur, ids: list[int], pod_name: dict) -> dict[int, tuple[str | None, str | None]]:
    """{candidate_id: (pod id, since)} of the strongest hold on each locked person: two queries for everyone, not two per person.
    The pod is None when the caller may not see it; `since` then stays hidden too (RLS hides that submittal's row)."""
    if not ids:
        return {}
    cur.execute("SELECT c.cid, s.id, s.status, s.pod_id FROM unnest(%s::bigint[]) AS c(cid) CROSS JOIN LATERAL candidate_submittals(c.cid) s",
                (ids,))  # past pod RLS: status and pod id only
    best: dict[int, dict] = {}
    for s in cur.fetchall():
        st, b = LOCKERS.get(s["status"]), best.get(s["cid"])
        if st and (b is None or RANK[st] > RANK[LOCKERS[b["status"]]]):
            best[s["cid"]] = s
    cur.execute("SELECT id, created_at FROM submittals WHERE id = ANY(%s)", ([b["id"] for b in best.values()],))  # RLS: hidden for another pod
    since = {r["id"]: r["created_at"] for r in cur.fetchall()}
    out = {}
    for cid, b in best.items():
        pod = b["pod_id"] if b["pod_id"] in pod_name else None  # None when the caller may not see that pod
        at = since.get(b["id"])
        out[cid] = (pod, at.isoformat() if at and pod else None)
    return out


def _status_of(item: dict, s: str) -> bool:
    return bool(item["bench_rolloff_date"]) if s == "bench" else item["lock"]["status"] == s.upper()


def build(cur, tenant, q: str = "", pod: str = "", status: str = "", limit: int = 200, offset: int = 0) -> dict:
    cur.execute("SELECT coalesce(current_setting('app.pod', true), '') AS p")
    own_pod = cur.fetchone()["p"] or None
    cur.execute("SELECT id, name FROM pods ORDER BY id")
    pod_rows = [p for p in cur.fetchall() if own_pod is None or p["id"] == own_pod]
    pod_name = {p["id"]: p["name"] for p in pod_rows}
    cur.execute("SELECT * FROM jobs ORDER BY id")  # RLS: tier and pod
    jobs = cur.fetchall()
    cur.execute("SELECT d.id, d.job_id, d.candidate_id, d.source_type, d.agency, d.extraction FROM cv_documents d"
                " WHERE d.candidate_id IS NOT NULL ORDER BY d.id")
    docs = cur.fetchall()
    by_cand: dict[int, list[dict]] = {}
    for d in docs:
        by_cand.setdefault(d["candidate_id"], []).append(d)
    seen: dict[int, list[dict]] = {}
    lists = views.ranked_many(cur, tenant, jobs, emit_event=False, include_bench=True)  # one query per kind of fact, not per job
    for job in jobs:
        for r in lists[job["id"]]["rows"]:
            if r.get("candidate_id") is None or "erased" in (r.get("flags") or []):
                continue
            seen.setdefault(r["candidate_id"], []).append({"job_id": job["id"], "job_title": job["title"], "pod": pod_name.get(job.get("pod_id")) if job.get("pod_id") else None,
                                                           "pod_id": job.get("pod_id"), "score": r["score"], "band": r["band"]})
    ids = sorted(by_cand)
    cands = {}
    if ids:
        cur.execute("SELECT id, display_name, source_type, agency, agency_ownership_expires_at, bench_rolloff_date, global_lock_status"
                    " FROM candidates WHERE id = ANY(%s)", (ids,))
        cands = {c["id"]: c for c in cur.fetchall()}
    stages = _stages(cur, ids, pod_name)
    held = _holds(cur, [cid for cid in ids if cid in cands and (cands[cid]["global_lock_status"] or "AVAILABLE") != "AVAILABLE"], pod_name)
    items = []
    for cid in ids:
        c = cands.get(cid)
        if c is None:
            continue
        lk_status, lk_pod_id, lk_since = c["global_lock_status"] or "AVAILABLE", None, None
        if lk_status != "AVAILABLE" and cid in held:
            lk_pod_id, lk_since = held[cid]
        role, years, skills = _profile(by_cand[cid])
        hold = views.blocking(tenant)
        rows = sorted(seen.get(cid, []), key=lambda s: -float(s["score"] or 0))
        agency_until = c["agency_ownership_expires_at"].date().isoformat() if c["agency_ownership_expires_at"] else None
        items.append({
            "candidate_id": str(cid), "cv_id": str(by_cand[cid][-1]["id"]), "ref": _ref(tenant, c), "role": role, "years": years, "skills": skills,
            "source": (c["agency"] or "Agency") if c["source_type"] == "external_agency" else SOURCE_LABEL.get(c["source_type"], "Direct"),
            "agency_owned_until": agency_until,
            "bench_rolloff_date": c["bench_rolloff_date"].isoformat() if c["bench_rolloff_date"] else None,
            "lock": {"status": lk_status, "pod": pod_name.get(lk_pod_id), "since": lk_since, "blocks": lk_status in hold},
            "stages": stages.get(cid, []),
            "seen_in": rows[:SEEN_MAX], "_pods": {s["pod_id"] for s in rows if s["pod_id"]} | ({lk_pod_id} if lk_pod_id else set()),
        })
    pods = [{"id": p["id"], "name": p["name"], "demands": sum(1 for j in jobs if j.get("pod_id") == p["id"]),
             "engineers": sum(1 for i in items if p["id"] in i["_pods"])} for p in pod_rows if any(j.get("pod_id") == p["id"] for j in jobs) or own_pod]
    text = (q or "").strip().lower()
    want_pod = next((p["id"] for p in pod_rows if pod in (p["id"], p["name"])), pod or None) if pod else None
    scoped = [i for i in items
              if (not text or any(text in s.lower() for s in [i["ref"], i["role"], *i["skills"]]))
              and (not want_pod or want_pod in i["_pods"])]
    counts = {s: sum(1 for i in scoped if _status_of(i, s)) for s in STATUSES}
    hits = [i for i in scoped if _status_of(i, status)] if status in STATUSES else scoped
    for i in items:
        i.pop("_pods", None)
        for s in i["seen_in"]:
            s.pop("pod_id", None)
    return {"total": len(hits), "counts": counts, "pods": pods, "items": hits[offset: offset + limit]}


def _int(v, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def register(app: FastAPI, tenant, *, st, need, limited, rate) -> None:
    """Any internal role (every tenant role; a cookie-less viewer is refused). Rate-limited per caller like other read routes."""
    @app.get("/api/pool")
    def pool(request: Request, role: str = Depends(need(*tenant.roles))):
        limited(rate, request)
        p = request.query_params
        with st(request).db.tx(role) as cur:
            return build(cur, tenant, q=(p.get("q") or "")[:100], pod=(p.get("pod") or "")[:64], status=p.get("status") or "",
                         limit=_int(p.get("limit"), 200, 1, LIMIT_MAX), offset=_int(p.get("offset"), 0, 0, 10**6))
