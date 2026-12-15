"""Read side: ranked rows (live re-score from cached extractions, $0), evidence, locks, metrics inputs."""
from __future__ import annotations

from collections import defaultdict

from ats_core import integrity, ranking
from ats_core import second_pass as secondpass
from ats_core.engine import criteria_of, load_extraction
from ats_core.pipeline import Line, score
from ats_core.pipeline.parse import UNREADABLE_REASONS
from ats_core.serial import build, to_dict
from ats_core.telemetry import emit

DEFAULT_W = {"must_haves": 50, "years": 20, "skills": 20, "nice": 10}
LOCKERS = {"INTERVIEW_FINAL": "SOFT_LOCKED", "OFFER_ACCEPTED": "HARD_LOCKED", "PLACED": "PLACED"}
BUCKET_OF_BAND = {"A": "best_fit", "B": "good", "C": "bad_fit", "D": "bad_fit"}
RANK_STATUS = {"SOFT_LOCKED": 1, "HARD_LOCKED": 2, "PLACED": 3}


def lines_for(cur, cv_ids: list[int]) -> dict[int, list[Line]]:
    out: dict[int, list[Line]] = defaultdict(list)
    if not cv_ids:
        return out
    cur.execute("SELECT cv_id, line_id, page, n, zone, masked_text FROM cv_lines WHERE cv_id = ANY(%s) ORDER BY cv_id, page, n", (cv_ids,))
    for r in cur.fetchall():
        out[r["cv_id"]].append(build(Line, {"id": r["line_id"], "page": r["page"], "n": r["n"], "text": r["masked_text"], "zone": r["zone"]}))
    return out


STEP_OF_LOCK = {v: k for k, v in LOCKERS.items()}  # SOFT_LOCKED -> INTERVIEW_FINAL, ...


def blocking(tenant) -> frozenset[str]:
    """Lock statuses that hold a person for one pod alone: HARD_LOCKED and PLACED always, SOFT_LOCKED too when the tenant
    sets `submittal_locks.exclusive_from: INTERVIEW_FINAL` (a finalist). Other pods cannot send them or move them that far."""
    start = getattr(tenant, "lock_exclusive_from", None) or "OFFER_ACCEPTED"
    return frozenset({"HARD_LOCKED", "PLACED"} | ({"SOFT_LOCKED"} if start == "INTERVIEW_FINAL" else set()))


def locks_for(cur, tenant, candidate_ids, own_pod: str | None) -> dict[int, dict]:
    """{candidate_id: {status, message, blocks}} as a viewer in `own_pod` sees them: only submittals held by OTHER pods count.
    One query for the whole list. Never names a pod, job or client. `blocks`: the person cannot be sent or moved on here."""
    ids = sorted({c for c in candidate_ids if c is not None})
    if not ids:
        return {}
    cur.execute("SELECT c.cid, s.status, s.pod_id FROM unnest(%s::bigint[]) AS c(cid) CROSS JOIN LATERAL candidate_submittals(c.cid) s",
                (ids,))  # past pod RLS: only status and pod id
    best: dict[int, str] = {}
    for r in cur.fetchall():
        st = LOCKERS.get(r["status"])
        if st and r["pod_id"] != own_pod and RANK_STATUS[st] > RANK_STATUS.get(best.get(r["cid"]), 0):
            best[r["cid"]] = st
    hold = blocking(tenant)
    return {c: {"status": st, "message": tenant.lock_message, "blocks": st in hold} for c, st in best.items()}


def lock_for(cur, tenant, candidate_id: int, own_pod: str | None) -> dict | None:
    return locks_for(cur, tenant, [candidate_id], own_pod).get(candidate_id)


def weights_from(q: dict) -> dict | None:
    m = {"w_must": "must_haves", "w_years": "years", "w_skills": "skills", "w_nice": "nice"}
    w = {v: float(q[k]) for k, v in m.items() if q.get(k) not in (None, "")}
    return {**DEFAULT_W, **w} if w else None


def aliases(cur, tenant, job_id: str) -> dict:
    """{cv_id: "<ref_prefix> #NN"} for a tenant whose guests are always blind: one stable number per CV of the job (upload order).
    Empty for other tenants, whose rows keep the name. The name itself stays in the payload for the evidence pane header."""
    if not tenant.guest.get("always_blind"):
        return {}
    from ats_core.guest import job_refs  # one numbering for the list, Shortlists and the guest page

    return job_refs(cur, tenant, job_id)


def ranked(cur, tenant, job: dict, weights: dict | None = None, band: str | None = None, min_score: float | None = None,
           q: str | None = None, include_bench: bool = False, emit_event: bool = True) -> dict:
    cur.execute(
        "SELECT d.id, d.candidate_id, d.display_name, d.filename, d.source_type, d.agency, d.ingest, d.flags, d.extraction, d.parsed_meta,"
        " c.source_type AS c_source FROM cv_documents d LEFT JOIN candidates c ON c.id=d.candidate_id WHERE d.job_id=%s ORDER BY d.id",
        (job["id"],),
    )
    docs = cur.fetchall()
    ids = [d["id"] for d in docs]
    lines = lines_for(cur, ids)
    cur.execute("SELECT DISTINCT ON (cv_id) cv_id, band, reason, role FROM overrides WHERE job_id=%s ORDER BY cv_id, id DESC", (job["id"],))
    ovr = {r["cv_id"]: r for r in cur.fetchall()}
    cur.execute("SELECT candidate_id, count(DISTINCT (source_type, COALESCE(agency,''))) AS n FROM cv_documents GROUP BY candidate_id")
    dups = {r["candidate_id"] for r in cur.fetchall() if r["n"] > 1}
    crit = criteria_of(job["criteria"])
    reviews = reviews_for(cur, job["id"])
    ing = ingest_facts(cur, docs)
    people = people_facts(cur, [d["candidate_id"] for d in docs])
    held = locks_for(cur, tenant, [d["candidate_id"] for d in docs], job.get("pod_id"))  # one query, not one per row
    # the slider re-sort is the optional "Checklist view": weights in the query mean the checklist arithmetic, at $0
    sort_by = "checklist" if weights else tenant.sort_by
    rows, facts, last_rule = [], {}, "v1"
    erased = {}
    if any("erased" in d["flags"] for d in docs):  # an erased person keeps the stored score; the text it was computed from is gone
        cur.execute("SELECT cv_id, score, band, bucket, reason FROM scores WHERE job_id=%s", (job["id"],))
        erased = {r["cv_id"]: r for r in cur.fetchall()}
    for d in docs:
        if d["extraction"] is None:
            continue
        if "erased" in d["flags"] and d["id"] in erased:
            s = erased[d["id"]]
            rows.append({"cv_id": d["id"], "candidate_id": d["candidate_id"], "display_name": d["display_name"], "score": s["score"], "band": s["band"],
                         "bucket": s["bucket"], "reason": s["reason"], "must_haves": [], "screened_by": "erased", "keyword_only": False,
                         "fallback_reason": None, "flags": ["erased"], "source_type": d["source_type"], "ingest": d["ingest"], "filename": "erased",
                         "integrity": {"status": "clear", "findings": [], "reviewed": reviews.get(d["id"])}})
            facts[d["id"]] = []
            continue
        ex = load_extraction(d["extraction"])
        pm = d["parsed_meta"] or {}
        dflags = [*d["flags"], *(["hidden_text"] if pm.get("hidden_spans") else [])]
        sc = score(ex, crit, lines[d["id"]], weights, sort_by=sort_by, doc_flags=dflags)
        last_rule = sc.rule_version
        flags = list(d["flags"])
        if d["source_type"] == "internal_bench" and "bench" not in flags:
            flags.append("bench")
        if d["candidate_id"] in dups and "duplicate" not in flags:
            flags.append("duplicate")
        flags += [f for f in getattr(sc, "flags", []) if f not in flags]
        if sc.years_check and "years_inconsistent" not in flags:
            flags.append("years_inconsistent")
        lock = held.get(d["candidate_id"])
        if lock:
            flags.append("pod_lock")
        reason = UNREADABLE_REASONS.get(ex.fallback_reason or "") if sc.screened_by == "needs_person" else None
        row = {"cv_id": d["id"], "candidate_id": d["candidate_id"], "display_name": d["display_name"], "score": sc.score,
               "band": sc.band, "bucket": sc.bucket, "reason": reason or sc.reason,
               "must_haves": [m["verdict"] if isinstance(m, dict) else m for m in sc.must_haves],
               "screened_by": sc.screened_by, "keyword_only": sc.screened_by == "rules_only", "fallback_reason": ex.fallback_reason, "flags": flags, "source_type": d["source_type"], "ingest": d["ingest"],
               "filename": d["filename"], "_tie": round(sum(p["points"] for p in sc.parts), 2)}  # tie-break only: rows at the 30 floor
        if sc.fit is not None:
            row.update({"fit": sc.fit, "fit_reason": sc.fit_reason, "checklist_score": sc.checklist_score})
            if sc.fit_capped:
                row["fit_capped"] = sc.fit_capped
        if "hidden_text" in dflags and sc.fit_capped == "gaming_flag" and "hidden_text" not in flags:
            flags.append("hidden_text")
        row["integrity"] = {**integrity.report(pm.get("integrity_scan"), sc, lines[d["id"]], crit, d["flags"]), "reviewed": reviews.get(d["id"])}
        if lock:
            row["lock"] = lock
        row["ingest_facts"] = ing.get(d["id"])
        row.update(people.get(d["candidate_id"], {}))  # bench_rolloff_date, agency + owned_until, when true
        if sc.years_check:
            row["years_check"] = sc.years_check
        note = (d["parsed_meta"] or {}).get("duplicate_note")
        if note:
            row["duplicate_note"] = note
        rows.append(row)
        facts[d["id"]] = [to_dict(f) for f in ex.facts]
    ranking.apply_rules(rows, facts, tenant.rules)
    for r in rows:  # a person's override is the effective band: it drives sort, band filter, counts and the guest page
        o = ovr.get(r["cv_id"])
        r["original_band"] = r["band"]
        if o:
            r["overridden_band"] = r["band"] = o["band"]
            r["bucket"] = BUCKET_OF_BAND[o["band"]]
            r["override"] = {"band": o["band"], "reason": o["reason"], "by_role": o["role"],
                             "note": f"Band changed by {o['role']}: {o['reason']}"}
    al = aliases(cur, tenant, job["id"])
    for r in rows:  # blind tenant: the row shows the alias, not the name
        r["alias"] = al.get(r["cv_id"])
    bench_count = sum(1 for r in rows if r["source_type"] == "internal_bench")
    if not include_bench:
        rows = [r for r in rows if r["source_type"] != "internal_bench"]
    if band:
        bands = {b.strip().upper() for b in band.split(",") if b.strip()}
        rows = [r for r in rows if r["band"] in bands]
    if min_score is not None:
        rows = [r for r in rows if r["score"] >= min_score]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r["display_name"].lower() or ql in r["filename"].lower() or ql in r["reason"].lower()]
    rows = ranking.order(rows)
    secondpass.attach(cur, tenant, job["id"], rows)  # after the order is final: the second check never moves a row or its score
    for r in rows:
        r.pop("_never_first", None)
        r.pop("_tie", None)
        r.pop("filename", None)
        if "pod_lock" in r["flags"]:
            _warn_lock(cur, r, job)
    if emit_event:
        emit(cur, "list.filtered", {"job_id": job["id"], "cost_usd": 0, "n": len(rows), "cached": True,
                                   "weights": weights or DEFAULT_W})
    return {"rows": rows, "weights": weights or DEFAULT_W, "sort_by": sort_by, "cost_usd": 0, "cached": True, "rule_version": last_rule, "bench_count": bench_count}


def ingest_facts(cur, docs: list[dict]) -> dict[int, dict]:
    """{cv_id: {pages_parsed, pages_total, chars, status}} from the stored lines: pages that gave text, pages in the file, characters read."""
    ids = [d["id"] for d in docs]
    got = {}
    if ids:
        cur.execute("SELECT cv_id, count(DISTINCT page) AS pages, COALESCE(sum(length(raw_text)), 0) AS chars FROM cv_lines"
                    " WHERE cv_id = ANY(%s) GROUP BY cv_id", (ids,))
        got = {r["cv_id"]: r for r in cur.fetchall()}
    out = {}
    for d in docs:
        g = got.get(d["id"]) or {"pages": 0, "chars": 0}
        total = int((d.get("parsed_meta") or {}).get("pages") or 0)
        out[d["id"]] = {"pages_parsed": min(int(g["pages"]), total) if total else int(g["pages"]), "pages_total": max(total, int(g["pages"])),
                        "chars": int(g["chars"]), "status": d["ingest"]}
    return out


def people_facts(cur, candidate_ids: list) -> dict[int, dict]:
    """{candidate_id: {bench_rolloff_date?, agency?, owned_until?}}: supply facts the list shows as tags. Only keys that are true."""
    ids = sorted({c for c in candidate_ids if c is not None})
    if not ids:
        return {}
    cur.execute("SELECT id, source_type, agency, agency_ownership_expires_at, bench_rolloff_date FROM candidates WHERE id = ANY(%s)", (ids,))
    out = {}
    for c in cur.fetchall():
        f = {}
        if c["bench_rolloff_date"]:
            f["bench_rolloff_date"] = c["bench_rolloff_date"].isoformat()
        if c["agency_ownership_expires_at"]:
            f.update(agency=c["agency"], owned_until=c["agency_ownership_expires_at"].date().isoformat())
        out[c["id"]] = f
    return out


def reviews_for(cur, job_id: str) -> dict[int, dict]:
    """The latest integrity review per CV of the job: {cv_id: {decision, by, at, note}}."""
    cur.execute("SELECT DISTINCT ON (cv_id) cv_id, decision, note, role, created_at FROM integrity_reviews WHERE job_id=%s ORDER BY cv_id, id DESC",
                (job_id,))
    return {r["cv_id"]: {"decision": r["decision"], "by": r["role"], "at": r["created_at"].isoformat(), "note": r["note"]} for r in cur.fetchall()}


def integrity_view(cur, tenant, job: dict) -> dict:
    """GET /api/jobs/{id}/integrity: flagged rows (with their review), CVs with nothing found, flagged CVs a person decided."""
    rows = ranked(cur, tenant, job, include_bench=True, emit_event=False)["rows"]
    flagged = [{"cv_id": r["cv_id"], "display_name": r["display_name"], "score": r["score"], "band": r["band"], "status": "flagged",
                "findings": r["integrity"]["findings"], "reviewed": r["integrity"]["reviewed"]}
               for r in rows if r["integrity"]["status"] == "flagged"]
    return {"flagged": flagged, "cleared": sum(1 for r in rows if r["integrity"]["status"] == "clear"),
            "reviewed": sum(1 for f in flagged if f["reviewed"])}


def _warn_lock(cur, row, job):
    cur.execute("SELECT 1 FROM events WHERE name='pod.lock_warned' AND props->>'candidate_id'=%s AND props->>'job_id'=%s LIMIT 1",
                (str(row["candidate_id"]), job["id"]))
    if not cur.fetchone():
        emit(cur, "pod.lock_warned", {"candidate_id": row["candidate_id"], "job_id": job["id"], "lock_status": row["lock"]["status"]})


def get_job(cur, job_id: str) -> dict | None:
    cur.execute("SELECT * FROM jobs WHERE id=%s", (job_id,))
    return cur.fetchone()


def band_counts(cur, tenant, job: dict) -> dict:
    """Counts from the same ranked rows the list shows (tenant rules, overrides), bench excluded."""
    bc = {"A": 0, "B": 0, "C": 0, "D": 0}
    for r in ranked(cur, tenant, job, emit_event=False)["rows"]:
        bc[r["band"]] += 1
    return bc


def jobs_list(cur, tenant=None) -> list[dict]:
    """Seeded jobs by id, then jobs made in the demo, newest first. Per job: counts the list screen needs, from cheap queries."""
    cur.execute("SELECT id, title, unit, pod_id, confidentiality, jsonb_array_length(demo_batch) AS demo_batch_size, created_at, created_by, source_ref FROM jobs"
                " ORDER BY (created_by IS NOT NULL), CASE WHEN created_by IS NULL THEN id END, created_at DESC")
    from ats_core import flow  # local: flow reads guest links, which read these views

    out = []
    for j in cur.fetchall():
        cur.execute("SELECT count(*) AS n FROM cv_documents WHERE job_id=%s AND source_type<>'internal_bench'", (j["id"],))
        n = cur.fetchone()["n"]
        flagged_open = 0
        if tenant:
            bc = {"A": 0, "B": 0, "C": 0, "D": 0}
            for r in ranked(cur, tenant, get_job(cur, j["id"]), emit_event=False)["rows"]:
                bc[r["band"]] += 1
                flagged_open += r["integrity"]["status"] == "flagged" and not r["integrity"].get("reviewed")
        else:
            bc = _stored_counts(cur, j["id"])
        cur.execute("SELECT count(DISTINCT si.cv_id) AS n FROM shortlist_items si JOIN shortlists s ON s.id=si.shortlist_id"
                    " JOIN guest_links l ON l.shortlist_id=s.id WHERE s.job_id=%s AND NOT l.revoked AND l.expires_at > now()", (j["id"],))
        sent = cur.fetchone()["n"]
        cur.execute("SELECT count(DISTINCT (a.link_id, a.ref)) AS n FROM guest_answers a JOIN guest_links l ON l.id=a.link_id"
                    " JOIN shortlists s ON s.id=l.shortlist_id WHERE s.job_id=%s", (j["id"],))
        answered = cur.fetchone()["n"]
        cur.execute("SELECT EXISTS (SELECT 1 FROM scores WHERE job_id=%s) AS x", (j["id"],))
        out.append({**j, "created_at": j["created_at"].isoformat() if j["created_at"] else None, "cv_count": n, "band_counts": bc,
                    "flagged_open": int(flagged_open), "sent": sent, "answered": answered, "pool_ranked": cur.fetchone()["x"],
                    **(flow.job_counts(cur, tenant, j["id"]) if tenant else {"decided": 0, "placed": 0, "awaiting": 0, "waiting_shortlists": 0})})  # decided: next step due; placed
    return out


def _stored_counts(cur, job_id: str) -> dict:
    cur.execute("SELECT s.band, count(*) AS n FROM scores s JOIN cv_documents d ON d.id=s.cv_id WHERE s.job_id=%s AND d.source_type<>'internal_bench' GROUP BY s.band", (job_id,))
    bc = {"A": 0, "B": 0, "C": 0, "D": 0}
    bc.update({r["band"]: r["n"] for r in cur.fetchall()})
    return bc
