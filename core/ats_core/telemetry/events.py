from __future__ import annotations

import json
import os
import sys
import time

from ats_core.db import J
from ats_core.telemetry.registry import REGISTRY, UnknownEvent

TENANT = {"name": "unknown"}
GUARD = {"guardrail.shown", "pii.masked", "cv.instruction_flagged", "budget.held"}
WARN = {"ai.fallback", "ai.off", "fault.set", "outbox.retry", "error.shown"}


def _usd(v) -> str:
    return f"${float(v or 0):.4f}".rstrip("0").rstrip(".") if float(v or 0) else "$0.00"


def _cv(p) -> str:
    return p.get("file") or (f"cv-{p['cv_id']}" if p.get("cv_id") else "a CV")


def describe(name: str, p: dict) -> str:
    c = _usd(p.get("cost_usd"))
    t = {
        "cvs.uploaded": lambda: f"{p.get('n', 0)} CVs dropped on job {p.get('job_id')}",
        "file.triaged": lambda: f"Read {_cv(p)}: {p.get('ingest', 'ok')}",
        "run.started": lambda: f"Run {p.get('run_id')} started on job {p.get('job_id')}",
        "run.finished": lambda: (f"Run {p.get('run_id')} finished: {p.get('cvs', 0)} CVs scored, {p.get('cache_hits', 0)} from cache, "
                                 f"cost {c}, {p.get('duration_s', 0)} s"),
        "ai.call": lambda: (f"Cache hit for {_cv(p)}: re-scored at $0.00" if p.get("cache_hit") else
                            f"AI read {_cv(p)} with {p.get('model') or 'rules'}: {p.get('tokens_in', 0):,} in / {p.get('tokens_out', 0):,} out tokens, "
                            f"{c}, {p.get('latency_ms', 0) / 1000:.1f} s"),
        "extraction.cached": lambda: f"Reused stored facts for {_cv(p)}",
        "pii.masked": lambda: f"Masked {sum((p.get('counts') or {}).values())} personal details in {_cv(p)} before the AI call",
        "cv.instruction_flagged": lambda: f"Flagged hidden instruction in {_cv(p)}{(' (line ' + p['line_id'] + ')') if p.get('line_id') else ''}; scored normally",
        "guardrail.shown": lambda: f"Guardrail shown: {p.get('kind')}",
        "ai.fallback": lambda: f"AI not used for {_cv(p)} ({p.get('reason')}); scored by keyword rules",
        "ai.off": lambda: f"AI switched off for this deployment{(': ' + p['reason']) if p.get('reason') else ''}",
        "ai.on": lambda: "AI switched back on for this deployment",
        "fault.set": lambda: f"Fault injection set to {p.get('fault') or 'none'}",
        "budget.held": lambda: f"AI budget reached (${float(p.get('spent_usd', 0)):.2f} of ${float(p.get('cap_usd', 0)):.2f}); new CVs use keyword rules",
        "list.filtered": lambda: f"List re-sorted for {p.get('n', 0)} CVs from stored facts, cost $0.00",
        "cv.opened": lambda: f"CV {p.get('cv_id')} opened",
        "band.overridden": lambda: f"Band changed {p.get('from')} to {p.get('to')} for CV {p.get('cv_id')}",
        "shortlist.added": lambda: f"{p.get('n', 0)} CVs added to shortlist {p.get('shortlist_id')}",
        "identity.hidden": lambda: "Identity hidden for the guest link",
        "guest.link_sent": lambda: f"Guest link created ({'blind, ' if p.get('blind') else ''}{p.get('expiry_hours')} h)",
        "guest.opened": lambda: "Guest opened the shortlist",
        "guest.answered": lambda: f"Guest answered: {p.get('action')}",
        "link.revoked": lambda: f"Guest link {p.get('link_id')} revoked",
        "outbox.sent": lambda: f"Message {p.get('outbox_id')} delivered{' (already had it)' if p.get('duplicate') else ''}",
        "outbox.retry": lambda: f"Message {p.get('outbox_id')} not delivered ({p.get('error')}); attempt {p.get('attempts')}",
        "pod.lock_warned": lambda: f"Candidate {p.get('candidate_id')} is locked by another pod ({p.get('lock_status')})",
        "demo.reset": lambda: "Demo data reset",
        "rating.given": lambda: f"Rated {p.get('score')}/5 on {p.get('screen')}",
        "error.shown": lambda: f"Error: {p.get('error') or p.get('where')}",
    }.get(name)
    try:
        return t() if t else f"{name}"
    except Exception:  # noqa: BLE001
        return name


def emit(cur, name: str, props: dict | None = None) -> int:
    if name not in REGISTRY:
        raise UnknownEvent(name)
    p = {"tenant": TENANT["name"] or os.environ.get("ATS_TENANT", "unknown"), **(props or {})}
    summary = describe(name, p)
    level = "guard" if name in GUARD else "warn" if name in WARN else "info"
    cost = float(p.get("cost_usd") or 0)
    run_id = p.get("run_id") if isinstance(p.get("run_id"), int) else None
    cv_id = p.get("cv_id") if isinstance(p.get("cv_id"), int) else None
    cur.execute(
        "INSERT INTO events(name, props, metric, summary, cost_usd, level, actor, run_id, cv_id)"
        " VALUES (%s,%s,%s,%s,%s,%s,COALESCE(current_setting('app.role', true),'system'),%s,%s) RETURNING id, actor",
        (name, J(p), REGISTRY[name], summary, cost, level, run_id, cv_id))
    r = cur.fetchone()
    print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tenant": p["tenant"], "name": name, "summary": summary,
                      "cost_usd": cost, "level": level, "actor": r["actor"], "run_id": run_id, "cv_id": cv_id,
                      "job_id": p.get("job_id")}, ensure_ascii=False), file=sys.stdout, flush=True)
    return r["id"]
