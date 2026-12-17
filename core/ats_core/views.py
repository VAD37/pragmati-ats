"""Read side: ranked rows (live re-score from cached extractions, $0), evidence, locks, metrics inputs."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from functools import partial

from ats_core import integrity, memo, ranking
from ats_core import second_pass as secondpass
from ats_core.engine import criteria_of, load_extraction
from ats_core.pipeline import Line, rules, score
from ats_core.pipeline.parse import UNREADABLE_REASONS
from ats_core.serial import to_dict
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
        out[r["cv_id"]].append(Line(id=r["line_id"], page=r["page"], n=r["n"], text=r["masked_text"], zone=r["zone"]))
    return out


STEP_OF_LOCK = {v: k for k, v in LOCKERS.items()}  # SOFT_LOCKED -> INTERVIEW_FINAL, ...


def blocking(tenant) -> frozenset[str]:
    """Lock statuses that hold a person for one pod alone: HARD_LOCKED and PLACED always, SOFT_LOCKED too when the tenant
    sets `submittal_locks.exclusive_from: INTERVIEW_FINAL` (a finalist). Other pods cannot send them or move them that far."""
    start = getattr(tenant, "lock_exclusive_from", None) or "OFFER_ACCEPTED"
    return frozenset({"HARD_LOCKED", "PLACED"} | ({"SOFT_LOCKED"} if start == "INTERVIEW_FINAL" else set()))


def _lock_rows(cur, candidate_ids) -> list[dict]:
    """[{cid, status, pod_id}]: every submittal of these people, past pod RLS (only status and pod id). One query."""
    ids = sorted({c for c in candidate_ids if c is not None})
    if not ids:
        return []
    cur.execute("SELECT c.cid, s.status, s.pod_id FROM unnest(%s::bigint[]) AS c(cid) CROSS JOIN LATERAL candidate_submittals(c.cid) s",
                (ids,))
    return cur.fetchall()


def _locks_from(rows: list[dict], tenant, candidate_ids, own_pod: str | None) -> dict[int, dict]:
    want = {c for c in candidate_ids if c is not None}
    best: dict[int, str] = {}
    for r in rows:
        st = LOCKERS.get(r["status"])
        if r["cid"] in want and st and r["pod_id"] != own_pod and RANK_STATUS[st] > RANK_STATUS.get(best.get(r["cid"]), 0):
            best[r["cid"]] = st
    hold = blocking(tenant)
    return {c: {"status": st, "message": tenant.lock_message, "blocks": st in hold} for c, st in best.items()}


def locks_for(cur, tenant, candidate_ids, own_pod: str | None) -> dict[int, dict]:
    """{candidate_id: {status, message, blocks}} as a viewer in `own_pod` sees them: only submittals held by OTHER pods count.
    One query for the whole list. Never names a pod, job or client. `blocks`: the person cannot be sent or moved on here."""
    return _locks_from(_lock_rows(cur, candidate_ids), tenant, candidate_ids, own_pod)


def lock_for(cur, tenant, candidate_id: int, own_pod: str | None) -> dict | None:
    return locks_for(cur, tenant, [candidate_id], own_pod).get(candidate_id)


def weights_from(q: dict) -> dict | None:
    m = {"w_must": "must_haves", "w_years": "years", "w_skills": "skills", "w_nice": "nice"}
    w = {v: float(q[k]) for k, v in m.items() if q.get(k) not in (None, "")}
    return {**DEFAULT_W, **w} if w else None


def aliases(cur, tenant, job_id: str) -> dict:
    """{cv_id: "<ref_prefix> #NN"} for a tenant whose guests are always blind: one stable number per CV of the job (upload order).
    Empty for other tenants, whose rows keep the name. The name itself stays in the payload for the evidence pane header."""
    return _aliases_many(cur, tenant, [job_id]).get(job_id, {})


def _aliases_many(cur, tenant, job_ids: list[str]) -> dict[str, dict]:
    if not tenant.guest.get("always_blind"):
        return {}
    from ats_core.guest import job_refs_many  # one numbering for the list, Shortlists and the guest page

    return job_refs_many(cur, tenant, job_ids)


SCORED = memo.Memo(4096)  # (sc, fallback_reason, facts, integrity report JSON) per row inputs: see _scored


def _line_digest(lns: list[Line]) -> str:
    # Match _line_digests. Lengths in UTF-8 bytes make the field boundaries unambiguous.
    digest = hashlib.sha256()
    for ln in lns:
        digest.update(f"{ln.page}:{ln.n}:".encode())
        for value in (ln.id, ln.zone, ln.text):
            data = value.encode()
            digest.update(f"{len(data)}:".encode())
            digest.update(data)
    return digest.hexdigest()


def _line_digests(cur, cv_ids: list[int]) -> dict[int, str]:
    if not cv_ids:
        return {}
    cur.execute("""
        SELECT cv_id, encode(sha256(convert_to(string_agg(
                   page::text || ':' || n || ':' || octet_length(line_id) || ':' || line_id ||
                   octet_length(zone) || ':' || zone || octet_length(masked_text) || ':' || masked_text,
                   '' ORDER BY page, n), 'UTF8')), 'hex') AS digest
          FROM cv_lines WHERE cv_id = ANY(%s) GROUP BY cv_id
    """, (cv_ids,))
    return {r["cv_id"]: r["digest"] for r in cur.fetchall()}


def _score_key(d, criteria, line_digest, weights, sort_by, dflags):
    return memo.digest(d["extraction"], criteria, line_digest, weights, sort_by, dflags, d["flags"],
                       (d["parsed_meta"] or {}).get("integrity_scan"), rules.today().isoformat())


def _ranked_score_hits(cur, docs, jobs, weights, sort_by):
    # Fetch the full line text only when the score inputs have changed.
    digests = _line_digests(cur, [d["id"] for d in docs])
    criteria = {j["id"]: j["criteria"] for j in jobs}
    empty = _line_digest([])
    hits = {}
    for d in docs:
        flags = [*d["flags"], *(["hidden_text"] if (d["parsed_meta"] or {}).get("hidden_spans") else [])]
        key = _score_key(d, criteria[d["job_id"]], digests.get(d["id"], empty), weights, sort_by, flags)
        result = SCORED.lookup(key)
        if result is not None:
            sc, fallback, facts, rep = result
            hits[d["id"]] = sc, fallback, facts, json.loads(rep)
    return hits


def _scored(d: dict, job_criteria: dict, crit, lns: list[Line], weights: dict | None, sort_by: str, dflags: list[str]):
    """Score and integrity report per distinct extraction, criteria, lines, flags, options and date."""
    pm = d["parsed_meta"] or {}
    key = _score_key(d, job_criteria, _line_digest(lns), weights, sort_by, dflags)

    def make():
        ex = load_extraction(d["extraction"])
        sc = score(ex, crit, lns, weights, sort_by=sort_by, doc_flags=dflags)
        rep = integrity.report(pm.get("integrity_scan"), sc, lns, crit, d["flags"])
        return sc, ex.fallback_reason, [to_dict(f) for f in ex.facts], json.dumps(rep)

    sc, fallback, facts, rep = SCORED.get(key, make)
    return sc, fallback, facts, json.loads(rep)  # the report goes into the row: a fresh copy per read


def document_integrity(cur, tenant, job: dict, document: dict) -> dict:
    """The canonical first-pass report used by review and the shortlist gate."""
    if not document["extraction"] or "erased" in document["flags"]:
        return {"status": "clear", "findings": []}
    criteria = job["criteria"]
    lines = lines_for(cur, [document["id"]])[document["id"]]
    flags = [*document["flags"], *(["hidden_text"] if (document["parsed_meta"] or {}).get("hidden_spans") else [])]
    return _scored(document, criteria, criteria_of(criteria), lines, None, tenant.sort_by, flags)[3]


def ranked(cur, tenant, job: dict, weights: dict | None = None, band: str | None = None, min_score: float | None = None,
           q: str | None = None, include_bench: bool = False, emit_event: bool = True, cv_ids: list[int] | None = None) -> dict:
    """The ranked list of one job. `cv_ids`: only these CVs of the job (a shortlist, a guest page). Each row is the same as in the
    whole list: no row depends on another row except for the order."""
    return ranked_many(cur, tenant, [job], weights, band, min_score, q, include_bench, emit_event, cv_ids)[job["id"]]


def _job_keyed(cur, sql: str, ids: list[str] | list[int]) -> dict[tuple[str, int], dict]:
    cur.execute(sql, (ids,))
    return {(r["job_id"], r["cv_id"]): r for r in cur.fetchall()}


def ranked_many(cur, tenant, jobs: list[dict], weights: dict | None = None, band: str | None = None, min_score: float | None = None,
                q: str | None = None, include_bench: bool = False, emit_event: bool = True, cv_ids: list[int] | None = None) -> dict[str, dict]:
    """{job_id: ranked(job)} for several jobs with one query per kind of fact, not one per job (the jobs list, the pool)."""
    job_ids = [j["id"] for j in jobs]
    only = " AND d.id = ANY(%s)" if cv_ids is not None else ""
    cur.execute(
        "SELECT d.id, d.job_id, d.candidate_id, d.display_name, d.filename, d.source_type, d.ingest, d.flags, d.extraction, d.parsed_meta"
        " FROM cv_documents d WHERE d.job_id = ANY(%s)" + only + " ORDER BY d.id",
        (job_ids, *([list(cv_ids)] if cv_ids is not None else [])),
    )
    all_docs = cur.fetchall()
    # the slider re-sort is the optional "Checklist view": weights in the query mean the checklist arithmetic, at $0
    sort_by = "checklist" if weights else tenant.sort_by
    live = [d for d in all_docs if d["extraction"] is not None]
    hits = _ranked_score_hits(cur, live, jobs, weights, sort_by)
    missing = [d["id"] for d in live if d["id"] not in hits]
    lines = lines_for(cur, missing) if missing else {}
    ovr = _job_keyed(cur, "SELECT DISTINCT ON (job_id, cv_id) job_id, cv_id, band, reason, role FROM overrides WHERE job_id = ANY(%s)"
                          " ORDER BY job_id, cv_id, id DESC", job_ids)
    cands = sorted({d["candidate_id"] for d in all_docs if d["candidate_id"] is not None})
    reviews = reviews_many(cur, job_ids)
    cur.execute("SELECT candidate_id, count(DISTINCT (source_type, COALESCE(agency,''))) AS n FROM cv_documents WHERE candidate_id = ANY(%s)"
                " GROUP BY candidate_id", (cands,))  # only these people: the same answer for them as the whole table
    dups = {r["candidate_id"] for r in cur.fetchall() if r["n"] > 1}
    ing = ingest_facts(cur, all_docs)
    people = people_facts(cur, cands)
    al = _aliases_many(cur, tenant, job_ids)
    lock_rows = _lock_rows(cur, cands)  # one query; each job reads it from its own pod
    erased = {}
    if any("erased" in d["flags"] for d in all_docs):  # an erased person keeps the stored score; the text it was computed from is gone
        erased = _job_keyed(cur, "SELECT job_id, cv_id, score, band, bucket, reason FROM scores WHERE job_id = ANY(%s)", job_ids)
    second = secondpass.latest_many(cur, job_ids)
    by_job: dict[str, list[dict]] = {j: [] for j in job_ids}
    for d in all_docs:
        by_job[d["job_id"]].append(d)
    out, shown = {}, {}
    for job in jobs:
        jid = job["id"]
        docs = by_job[jid]
        held = _locks_from(lock_rows, tenant, [d["candidate_id"] for d in docs], job.get("pod_id"))
        crit = criteria_of(job["criteria"])
        rows, facts, last_rule = [], {}, "v1"
        for d in docs:
            if d["extraction"] is None:
                continue
            if "erased" in d["flags"] and (jid, d["id"]) in erased:
                s = erased[(jid, d["id"])]
                rows.append({"cv_id": d["id"], "candidate_id": d["candidate_id"], "display_name": d["display_name"], "score": s["score"], "band": s["band"],
                             "bucket": s["bucket"], "reason": s["reason"], "must_haves": [], "screened_by": "erased", "keyword_only": False,
                             "fallback_reason": None, "flags": ["erased"], "source_type": d["source_type"], "ingest": d["ingest"], "filename": "erased",
                             "integrity": {"status": "clear", "findings": [], "reviewed": reviews.get((jid, d["id"]))}})
                facts[d["id"]] = []
                continue
            pm = d["parsed_meta"] or {}
            dflags = [*d["flags"], *(["hidden_text"] if pm.get("hidden_spans") else [])]
            sc, fallback_reason, cv_facts, integ = hits.get(d["id"]) or _scored(
                d, job["criteria"], crit, lines[d["id"]], weights, sort_by, dflags)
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
            reason = UNREADABLE_REASONS.get(fallback_reason or "") if sc.screened_by == "needs_person" else None
            row = {"cv_id": d["id"], "candidate_id": d["candidate_id"], "display_name": d["display_name"], "score": sc.score,
                   "band": sc.band, "bucket": sc.bucket, "reason": reason or sc.reason,
                   "must_haves": [m["verdict"] if isinstance(m, dict) else m for m in sc.must_haves],
                   "screened_by": sc.screened_by, "keyword_only": sc.screened_by == "rules_only", "fallback_reason": fallback_reason, "flags": flags, "source_type": d["source_type"], "ingest": d["ingest"],
                   "filename": d["filename"], "_tie": round(sum(p["points"] for p in sc.parts), 2)}  # tie-break only: rows at the 30 floor
            if sc.fit is not None:
                row.update({"fit": sc.fit, "fit_reason": sc.fit_reason, "checklist_score": sc.checklist_score})
                if sc.fit_capped:
                    row["fit_capped"] = sc.fit_capped
            if "hidden_text" in dflags and sc.fit_capped == "gaming_flag" and "hidden_text" not in flags:
                flags.append("hidden_text")
            row["integrity"] = {**integ, "reviewed": reviews.get((jid, d["id"]))}
            if lock:
                row["lock"] = lock
            row["ingest_facts"] = ing.get(d["id"])
            row.update(people.get(d["candidate_id"], {}))  # bench_rolloff_date, agency + owned_until, when true
            if sc.years_check:
                row["years_check"] = sc.years_check
            note = pm.get("duplicate_note")
            if note:
                row["duplicate_note"] = note
            rows.append(row)
            facts[d["id"]] = cv_facts
        ranking.apply_rules(rows, facts, tenant.rules)
        for r in rows:  # a person's override is the effective band: it drives sort, band filter, counts and the guest page
            o = ovr.get((jid, r["cv_id"]))
            r["original_band"] = r["band"]
            if o:
                r["overridden_band"] = r["band"] = o["band"]
                r["bucket"] = BUCKET_OF_BAND[o["band"]]
                r["override"] = {"band": o["band"], "reason": o["reason"], "by_role": o["role"],
                                 "note": f"Band changed by {o['role']}: {o['reason']}"}
        for r in rows:  # blind tenant: the row shows the alias, not the name
            r["alias"] = al.get(jid, {}).get(r["cv_id"])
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
        secondpass.attach(cur, tenant, jid, rows, second.get(jid, {}))  # after the order is final: the second check never moves a row or its score
        for r in rows:
            r.pop("_never_first", None)
            r.pop("_tie", None)
            r.pop("filename", None)
        shown[jid] = [r for r in rows if "pod_lock" in r["flags"]]
        out[jid] = {"rows": rows, "weights": weights or DEFAULT_W, "sort_by": sort_by, "cost_usd": 0, "cached": True, "rule_version": last_rule,
                    "bench_count": bench_count}
    _warn_locks(cur, shown)
    if emit_event:
        for jid in job_ids:
            emit(cur, "list.filtered", {"job_id": jid, "cost_usd": 0, "n": len(out[jid]["rows"]), "cached": True,
                                       "weights": weights or DEFAULT_W})
    return out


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
    return {cv: r for (_j, cv), r in reviews_many(cur, [job_id]).items()}


def reviews_many(cur, job_ids: list[str]) -> dict[tuple[str, int], dict]:
    """{(job_id, cv_id): latest integrity review} for several jobs, one query."""
    cur.execute("SELECT DISTINCT ON (job_id, cv_id) job_id, cv_id, decision, note, role, created_at, finding_scope FROM integrity_reviews WHERE job_id = ANY(%s)"
                " ORDER BY job_id, cv_id, id DESC", (job_ids,))
    return {(r["job_id"], r["cv_id"]): {"decision": r["decision"], "by": r["role"], "at": r["created_at"].isoformat(),
                                      "note": r["note"], "finding_scope": r["finding_scope"]}
            for r in cur.fetchall()}


def integrity_view(cur, tenant, job: dict) -> dict:
    """GET /api/jobs/{id}/integrity: flagged rows (with their review), CVs with nothing found, flagged CVs a person decided."""
    rows = ranked(cur, tenant, job, include_bench=True, emit_event=False)["rows"]
    flagged = []
    for r in rows:
        report = r["integrity"]
        findings = secondpass.findings(report, r["second_pass"]["integrity"])
        if not findings:
            continue
        flagged.append({"cv_id": r["cv_id"], "display_name": r["display_name"], "score": r["score"], "band": r["band"], "status": "flagged",
                        "findings": [f for f, _ in findings], "reviewed": report["reviewed"], "review_scope": report["review_scope"]})
    return {"flagged": flagged, "cleared": len(rows) - len(flagged), "reviewed": sum(1 for f in flagged if f["reviewed"])}


def _warn_locks(cur, shown: dict[str, list[dict]]):
    """One pod.lock_warned per (person, job), the first time a list shows them locked. One read for every list."""
    shown = {j: rows for j, rows in shown.items() if rows}
    if not shown:
        return
    cur.execute("SELECT DISTINCT props->>'job_id' AS j, props->>'candidate_id' AS c FROM events WHERE name='pod.lock_warned'"
                " AND props->>'job_id' = ANY(%s)", (list(shown),))
    done = {(r["j"], r["c"]) for r in cur.fetchall()}
    for jid, rows in shown.items():
        for row in rows:
            if (jid, str(row["candidate_id"])) not in done:
                done.add((jid, str(row["candidate_id"])))
                emit(cur, "pod.lock_warned", {"candidate_id": row["candidate_id"], "job_id": jid, "lock_status": row["lock"]["status"]})


def get_job(cur, job_id: str) -> dict | None:
    cur.execute("SELECT * FROM jobs WHERE id=%s", (job_id,))
    return cur.fetchone()


def band_counts(cur, tenant, job: dict) -> dict:
    """Counts from the same ranked rows the list shows (tenant rules, overrides), bench excluded."""
    bc = {"A": 0, "B": 0, "C": 0, "D": 0}
    for r in ranked(cur, tenant, job, emit_event=False)["rows"]:
        bc[r["band"]] += 1
    return bc


# A Jobs read needs a base band and the first pass's finding keys. Cache these by content, and
# combine them with current overrides, reviews, second checks and locks on every read.
JOB_BANDS = memo.Memo(4096)
_DOCUMENT_DIGEST = """
    encode(sha256(convert_to(jsonb_build_array(
        d.extraction, d.flags, d.parsed_meta->'integrity_scan', d.parsed_meta->'hidden_spans'
    )::text, 'UTF8')), 'hex') AS document_digest
"""


def _job_band(document, job, tenant, lines):
    pm = document["parsed_meta"] or {}
    flags = [*document["flags"], *(["hidden_text"] if pm.get("hidden_spans") else [])]
    sc, _, facts, report = _scored(
        document, job["criteria"], criteria_of(job["criteria"]), lines, None, tenant.sort_by, flags,
    )
    row = {"cv_id": document["id"], "band": sc.band, "bucket": sc.bucket, "reason": sc.reason, "flags": flags}
    ranking.apply_rules([row], {document["id"]: facts}, tenant.rules)
    return row["band"], secondpass.finding_keys(report)


def _job_rank_counts(cur, tenant, jobs: list[dict]) -> dict:
    """Read compact score inputs for visible CVs. Only new or edited inputs need their JSON and lines."""
    if not jobs:
        return {}
    by_id = {j["id"]: j for j in jobs}
    keys = {j["id"]: memo.digest(j["criteria"], tenant.sort_by, tenant.rules, rules.today().isoformat()) for j in jobs}
    job_ids = list(by_id)
    cur.execute(f"""
        SELECT d.id, d.job_id, d.candidate_id, d.flags ? 'erased' AS erased, {_DOCUMENT_DIGEST}
          FROM cv_documents d
         WHERE d.job_id = ANY(%s) AND d.extraction IS NOT NULL AND d.source_type <> 'internal_bench'
         ORDER BY d.id
    """, (job_ids,))
    docs = cur.fetchall()
    erased_ids = [d["id"] for d in docs if d["erased"]]
    erased = _job_keyed(cur, "SELECT job_id, cv_id, band FROM scores WHERE cv_id = ANY(%s)", erased_ids) if erased_ids else {}
    live = [d for d in docs if (d["job_id"], d["id"]) not in erased]
    digests = _line_digests(cur, [d["id"] for d in live])
    bands = {cv_id: (r["band"], frozenset()) for (_, cv_id), r in erased.items()}
    empty = _line_digest([])
    missing = []
    for d in live:
        key = keys[d["job_id"]] + d["document_digest"] + digests.get(d["id"], empty)
        cached = JOB_BANDS.lookup(key)
        if cached is None:
            missing.append(d["id"])
        else:
            bands[d["id"]] = cached
    if missing:
        cur.execute(f"""
            SELECT d.id, d.job_id, d.extraction, d.flags, d.parsed_meta, {_DOCUMENT_DIGEST}
              FROM cv_documents d
             WHERE d.id = ANY(%s) AND d.job_id = ANY(%s) AND d.extraction IS NOT NULL
               AND d.source_type <> 'internal_bench'
        """, (missing, job_ids))
        fresh = cur.fetchall()
        lines = lines_for(cur, [d["id"] for d in fresh])
        for d in fresh:
            cv_id, jid = d["id"], d["job_id"]
            # Use the inputs we actually loaded. An edit between statements must never poison the old key.
            key = keys[jid] + d["document_digest"] + _line_digest(lines[cv_id])
            bands[cv_id] = JOB_BANDS.get(key, partial(_job_band, d, by_id[jid], tenant, lines[cv_id]))

    overrides = _job_keyed(cur, "SELECT DISTINCT ON (job_id, cv_id) job_id, cv_id, band FROM overrides WHERE job_id = ANY(%s)"
                          " ORDER BY job_id, cv_id, id DESC", job_ids)
    reviews = reviews_many(cur, job_ids)
    second = secondpass.latest_many(cur, job_ids)
    lock_rows = _lock_rows(cur, [d["candidate_id"] for d in live])
    held = {j["id"]: _locks_from(lock_rows, tenant, [r["cid"] for r in lock_rows], j.get("pod_id")) for j in jobs}
    shown = defaultdict(list)
    counts = {jid: (dict.fromkeys(BUCKET_OF_BAND, 0), 0) for jid in job_ids}
    for d in docs:
        jid, cv_id = d["job_id"], d["id"]
        if cv_id not in bands:  # a CV can be removed while its cache miss is being loaded
            continue
        band, first = bands[cv_id]
        band_counts, flagged = counts[jid]
        band_counts[(overrides.get((jid, cv_id)) or {}).get("band", band)] += 1
        check = second.get(jid, {}).get(cv_id)
        combined = first | secondpass.finding_keys(check) if check and check["status"] == "done" else first
        if combined:
            review = reviews.get((jid, cv_id))
            if not review or (review["decision"] != "confirmed" and review.get("finding_scope") != secondpass.review_scope(combined)):
                counts[jid] = (band_counts, flagged + 1)
        lock = held[jid].get(d["candidate_id"])
        if lock and (jid, cv_id) not in erased:
            shown[jid].append({"candidate_id": d["candidate_id"], "lock": lock})
    _warn_locks(cur, shown)
    return counts


def jobs_list(cur, tenant=None) -> list[dict]:
    """Seeded jobs by id, then jobs made in the demo, newest first. Per job: counts the list screen needs, from cheap queries."""
    # Read each aggregate independently to avoid multiplying rows when a shortlist has several links.
    cur.execute("""
        SELECT j.id, j.title, j.unit, j.pod_id, j.confidentiality, jsonb_array_length(j.demo_batch) AS demo_batch_size,
               j.created_at, j.created_by, j.source_ref, j.criteria,
               coalesce(cv.n, 0) AS cv_count, coalesce(sent.n, 0) AS sent, coalesce(ans.n, 0) AS answered,
               sent.job_id IS NOT NULL AS has_sent, coalesce(p.n, 0) AS placed,
               EXISTS (SELECT 1 FROM scores WHERE job_id=j.id) AS pool_ranked
          FROM jobs j
          LEFT JOIN (SELECT job_id, count(*) AS n FROM cv_documents
                      WHERE source_type <> 'internal_bench' GROUP BY job_id) cv ON cv.job_id=j.id
          LEFT JOIN (SELECT s.job_id, count(DISTINCT si.cv_id) FILTER (WHERE NOT l.revoked AND l.expires_at > now()) AS n
                       FROM shortlists s JOIN guest_links l ON l.shortlist_id=s.id
                       LEFT JOIN shortlist_items si ON si.shortlist_id=s.id GROUP BY s.job_id) sent ON sent.job_id=j.id
          LEFT JOIN (SELECT s.job_id, count(DISTINCT (a.link_id, a.ref)) AS n FROM guest_answers a
                       JOIN guest_links l ON l.id=a.link_id JOIN shortlists s ON s.id=l.shortlist_id
                      GROUP BY s.job_id) ans ON ans.job_id=j.id
          LEFT JOIN (SELECT job_id, pod_id, count(*) AS n FROM submittals WHERE status='PLACED'
                      GROUP BY job_id, pod_id) p ON p.job_id=j.id AND p.pod_id IS NOT DISTINCT FROM j.pod_id
         ORDER BY (j.created_by IS NOT NULL), CASE WHEN j.created_by IS NULL THEN j.id END, j.created_at DESC
    """)
    jobs = cur.fetchall()
    counts = _job_rank_counts(cur, tenant, jobs) if tenant else {}
    out = []
    for j in jobs:
        bc, flagged_open = counts[j["id"]] if tenant else (_stored_counts(cur, j["id"]), 0)
        j.pop("criteria")
        sent = j.pop("has_sent")
        j["created_at"] = j["created_at"].isoformat() if j["created_at"] else None
        out.append({**j, "band_counts": bc, "flagged_open": int(flagged_open),
                    **_job_counts(cur, tenant, j["id"], sent, j["placed"])})
    return out


def _job_counts(cur, tenant, job_id: str, has_sent: bool, placed: int) -> dict:
    """flow.job_counts (decided: next step due; placed), read only for a job that sent a shortlist: with none, nobody is decided
    or awaited and `placed` is the job's placements in its pod, already counted for every job in one query."""
    from ats_core import flow

    if not tenant:
        return {"decided": 0, "placed": 0, "awaiting": 0, "waiting_shortlists": 0}
    if has_sent:
        return flow.job_counts(cur, tenant, job_id)
    return {"decided": 0, "placed": placed, "awaiting": 0, "waiting_shortlists": 0}


def _stored_counts(cur, job_id: str) -> dict:
    cur.execute("SELECT s.band, count(*) AS n FROM scores s JOIN cv_documents d ON d.id=s.cv_id WHERE s.job_id=%s AND d.source_type<>'internal_bench' GROUP BY s.band", (job_id,))
    bc = {"A": 0, "B": 0, "C": 0, "D": 0}
    bc.update({r["band"]: r["n"] for r in cur.fetchall()})
    return bc
