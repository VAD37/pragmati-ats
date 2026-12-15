"""Public, read-only, PII-free telemetry export for judges. Mounted by app.py; no role needed."""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response

from ats_core import metrics, security
from ats_core.db import setting
from ats_core.telemetry import REGISTRY
from ats_core.telemetry.events import GUARD, WARN, describe
from ats_core.telemetry.registry import TEMPLATES

# Props that can hold a person's name, a file name, free text or a guest ref. Never exported.
DROP_PROPS = {"file", "filename", "names", "name", "ref", "error", "text", "email", "phone", "raw", "line", "display_name", "name_guess", "path", "reason", "title"}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d ().-]{7,}\d)(?!\d)")
WHATS = ("events", "runs", "ai_calls", "metrics", "all")
LIMIT = 5000


def scrub(v):
    if isinstance(v, str):
        return PHONE.sub("[phone]", EMAIL.sub("[email]", v))
    if isinstance(v, dict):
        return {k: scrub(x) for k, x in v.items() if k not in DROP_PROPS}
    if isinstance(v, list):
        return [scrub(x) for x in v]
    return v


def _ids(rows, get, cast=int):
    out = set()
    for r in rows:
        v = get(r)
        if v is None:
            continue
        try:
            out.add(cast(v))
        except (TypeError, ValueError):
            out.add(None)  # unparseable reference: never visible
    return out


def visible(cur, rows: list[dict]) -> list[dict]:
    """Drop events that point at a job, run, CV or shortlist this transaction's role cannot see (RLS decides).
    Events have no RLS of their own, and their summaries carry job titles."""
    def seen(table, ids, col="id"):
        ids = [i for i in ids if i is not None]
        if not ids:
            return set()
        cur.execute(f"SELECT {col} AS i FROM {table} WHERE {col} = ANY(%s)", (ids,))
        return {r["i"] for r in cur.fetchall()}

    p = lambda r: r.get("props") or {}
    jobs = _ids(rows, lambda r: p(r).get("job_id"), str)
    sls = _ids(rows, lambda r: p(r).get("shortlist_id"))
    runs = _ids(rows, lambda r: r.get("run_id"))
    cvs = _ids(rows, lambda r: r.get("cv_id"))
    ok = {"j": seen("jobs", jobs), "s": seen("shortlists", sls), "r": seen("runs", runs), "c": seen("cv_documents", cvs)}

    def keep(r):
        for key, ids, get, cast in (("j", jobs, lambda: p(r).get("job_id"), str), ("s", sls, lambda: p(r).get("shortlist_id"), int),
                                    ("r", runs, lambda: r.get("run_id"), int), ("c", cvs, lambda: r.get("cv_id"), int)):
            v = get()
            if v is None:
                continue
            try:
                if cast(v) not in ok[key]:
                    return False
            except (TypeError, ValueError):
                return False
        return True

    return [r for r in rows if keep(r)]


def _since(since: str | None):
    if not since:
        return None
    try:
        return datetime.fromisoformat(since)
    except ValueError:
        raise HTTPException(400, "since must be an ISO date or time, e.g. 2026-12-14T09:00:00Z")


def _iso(r: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, datetime) else float(v) if hasattr(v, "as_tuple") else v) for k, v in r.items()}


def get_events(cur, since=None) -> list[dict]:
    cur.execute("SELECT id, ts, name, props, metric, summary, cost_usd, level, run_id, cv_id FROM events"
                " WHERE (%s::timestamptz IS NULL OR ts >= %s) ORDER BY id DESC LIMIT %s", (since, since, LIMIT))
    out = []
    for r in reversed(visible(cur, cur.fetchall())):
        raw = r["props"] or {}
        props = scrub(raw)
        r["props"] = props
        # The stored sentence is best. If the event still carried a file name (candidate name), rebuild
        # the sentence from cleaned props so it says cv-12 instead.
        leaked = any(k in raw for k in ("file", "filename", "names"))
        r["summary"] = scrub(describe(r["name"], props) if leaked or not r["summary"] else r["summary"])
        out.append(_iso(r))
    return out


def get_runs(cur, since=None) -> list[dict]:
    cur.execute("""SELECT r.id, r.job_id, r.created_at AS started, r.finished_at AS finished, r.status, r.total AS cvs, r.cost_usd,
         (SELECT count(*) FROM ai_calls a WHERE a.run_id=r.id AND a.cache_hit) AS cache_hits,
         (SELECT count(*) FROM ai_calls a WHERE a.run_id=r.id AND NOT a.cache_hit AND a.screened_by='ai') AS ai_calls
         FROM runs r WHERE (%s::timestamptz IS NULL OR r.created_at >= %s) ORDER BY r.id DESC LIMIT %s""", (since, since, LIMIT))
    return [_iso(r) for r in cur.fetchall()]


def get_ai_calls(cur, since=None) -> list[dict]:
    cur.execute("""SELECT id, ts, run_id, cv_id, job_id, model, tokens_in, tokens_out, cost_usd, cache_hit, latency_ms, screened_by, fallback_reason,
         provider, billed, purpose FROM ai_calls WHERE (job_id IS NULL OR job_id IN (SELECT id FROM jobs)) AND (%s::timestamptz IS NULL OR ts >= %s) ORDER BY id DESC LIMIT %s""", (since, since, LIMIT))
    return [_iso(r) for r in cur.fetchall()]


def _flat(v):
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v


def render(rows: list[dict], fmt: str) -> tuple[str, str]:
    if fmt == "jsonl":
        return "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + ("\n" if rows else ""), "application/x-ndjson"
    if fmt == "csv":
        buf = io.StringIO()
        cols = list(rows[0].keys()) if rows else []
        w = csv.DictWriter(buf, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: _flat(v) for k, v in r.items()})
        return buf.getvalue(), "text/csv"
    return json.dumps(rows, ensure_ascii=False, indent=1), "application/json"


def registry_rows() -> list[dict]:
    out = []
    for name, metric in REGISTRY.items():
        level = "guard" if name in GUARD else "warn" if name in WARN else "info"
        out.append({"event": name, "metric": metric, "level": level, "summary_template": _template(name), "description": DESCRIPTIONS.get(name, "")})
    return out


SAMPLE_KEYS = ("n", "job_id", "run_id", "cv_id", "cvs", "cache_hits", "duration_s", "model", "tokens_in", "tokens_out", "latency_ms",
               "cost_usd", "kind", "reason", "fault", "spent_usd", "cap_usd", "score", "screen", "from", "to", "shortlist_id", "expiry_hours",
               "action", "link_id", "outbox_id", "attempts", "candidate_id", "lock_status", "ingest", "pages", "failed", "calls",
               "received", "already_ingested", "flagged", "kinds", "decision", "estimate_usd", "trigger", "disagreements", "unavailable")


def _template(name: str) -> str:
    """Summary sentence pattern with {placeholders} (telemetry.registry.TEMPLATES)."""
    return TEMPLATES.get(name, name)


DESCRIPTIONS = {
    "cvs.uploaded": "CVs dropped on a job; starts the time-to-shortlist clock.",
    "file.triaged": "A file was read and classified (text, needs OCR, unreadable).",
    "run.started": "A scoring run began.",
    "run.finished": "A scoring run ended, with cost, cache hits and duration.",
    "ai.call": "One AI extraction (or cache hit) with tokens, cost and latency.",
    "extraction.cached": "Stored facts reused, no AI cost.",
    "pii.masked": "Personal details masked before any AI call.",
    "cv.instruction_flagged": "Hidden instruction in a CV detected and ignored.",
    "intake.pulled": "New applications pulled from the job-board feed into one scoring run (a person pressed the button).",
    "job.drafted": "A person pasted a job text: its criteria were drafted (AI on the masked text, a recorded reply, or keyword rules).",
    "job.created": "A person confirmed criteria and created a job (removed at the next demo reset); starts the time-to-shortlist clock for it.",
    "job.pool_scored": "A person asked to rank the existing candidate pool for a job: one scoring run over copies of their latest CVs.",
    "intake.reset": "The job-board feed was made fresh again for a demo: its applications were removed from the job.",
    "cv.integrity_flagged": "Possible manipulation found in a CV (hidden or visible instruction, forged answer, keyword block, inflated years).",
    "cv.integrity_reviewed": "A person confirmed or cleared a possible-manipulation flag.",
    "second_pass.started": "A person (or a new shortlist) started the second check: a stronger model re-reads the chosen CVs. Carries the estimate.",
    "second_pass.finished": "The second check ended: how many CVs, how many disagree with the first pass, possible manipulation found, its own cost.",
    "shortlist.check_failed": "A shortlist holds a CV with possible manipulation no person has cleared: it cannot be sent until reviewed.",
    "shortlist.check_passed": "A shortlist's check passed: every CV had its second check and no possible manipulation is open.",
    "shortlist.sent_unchecked": "A person sent a shortlist although some CVs could not get a second check (they confirmed it).",
    "guardrail.shown": "A guardrail message was shown to the user.",
    "ai.fallback": "AI not used for a CV; keyword rules scored it.",
    "ai.off": "AI switched off for the deployment.",
    "ai.on": "AI switched back on.",
    "fault.set": "Fault injection changed (demo only).",
    "budget.held": "AI budget cap reached; new CVs use rules.",
    "list.filtered": "Candidate list re-sorted from stored facts at zero cost.",
    "cv.opened": "A recruiter opened a CV (denominator of override rate).",
    "band.overridden": "A recruiter changed the band (numerator of override rate).",
    "shortlist.added": "CVs added to a shortlist.",
    "guest.link_sent": "Guest link created; stops the time-to-shortlist clock.",
    "guest.opened": "Guest opened the shortlist.",
    "guest.answered": "Guest answered.",
    "link.revoked": "Guest link revoked.",
    "link.delivered": "The outbox handed a review link to the mail port for one named reviewer; the shortlist is now in the reviewer's hands.",
    "decision.logged": "Every live reviewer has answered for one person on a shortlist; stops the time-to-decision clock (emitted once per person).",
    "submittal.moved": "A submittal was created at send (Submitted) or a person moved it to the next step (Interview, Offer accepted, Placed).",
    "outbox.sent": "Outbound message delivered.",
    "outbox.retry": "Outbound message failed and will retry.",
    "pod.lock_warned": "Candidate locked by another pod.",
    "demo.reset": "Demo data reset.",
    "rating.given": "User rated a screen 1-5 (satisfaction).",
    "error.shown": "An error was shown to the user.",
}


def register(app: FastAPI) -> None:
    def fetch(request: Request, what: str, since):
        s = request.app.state
        with s.db.tx(security.PUBLIC) as cur:  # a role outside restricted_readers: RLS hides restricted-tier jobs, runs and CVs
            if what == "events":
                return get_events(cur, since)
            if what == "runs":
                return get_runs(cur, since)
            if what == "ai_calls":
                return get_ai_calls(cur, since)
            m = metrics.compute(cur, s.tenant)
            m["ai_on"] = bool(setting(cur, "ai_on", True))
            m["tenant"] = s.tenant.name
            return m

    @app.get("/api/telemetry/export")
    def export(request: Request, what: str = Query("events"), format: str = Query("jsonl"), since: str | None = None):
        if what not in WHATS:
            raise HTTPException(400, f"what must be one of {', '.join(WHATS)}")
        if format not in ("jsonl", "csv", "json"):
            raise HTTPException(400, "format must be jsonl, csv or json")
        ts = _since(since)
        theme = request.app.state.tenant.name
        day = date.today().isoformat()
        if what == "all":
            if format == "csv":
                raise HTTPException(400, "what=all supports jsonl or json only")
            bundle = {k: fetch(request, k, ts) for k in ("events", "runs", "ai_calls", "metrics")}
            if format == "json":
                body, mime = json.dumps(bundle, ensure_ascii=False, indent=1), "application/json"
            else:
                body = "\n".join(json.dumps({"kind": k, "data": row}, ensure_ascii=False)
                                 for k, v in bundle.items() for row in (v if isinstance(v, list) else [v])) + "\n"
                mime = "application/x-ndjson"
        else:
            data = fetch(request, what, ts)
            rows = data if isinstance(data, list) else [data]
            body, mime = render(rows, format)
        return Response(body, media_type=mime, headers={
            "Content-Disposition": f'attachment; filename="ats-{theme}-{what}-{day}.{format}"', "Cache-Control": "no-store"})

    @app.get("/api/telemetry/registry")
    def registry():
        return JSONResponse(registry_rows())
