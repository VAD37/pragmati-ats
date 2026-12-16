"""emit(): one event = one DB row + one stdout JSON line. describe() writes the sentence (docs/ux/logs.md).

PII rule: no candidate name, filename, email or phone ever enters props, summary or stdout. CVs are `cv-{id}`.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import timedelta, timezone

from ats_core import identity, readcache
from ats_core.db import J
from ats_core.telemetry.registry import REGISTRY, UnknownEvent

ICT = timezone(timedelta(hours=7))
TENANT = {"name": "unknown", "hcm": True, "hiring_manager": "Hiring manager", "support_name": "Support"}
MAX_LEN = 90
GUARD = {"pii.masked", "cv.instruction_flagged", "cv.integrity_flagged", "shortlist.check_failed", "guardrail.shown", "budget.held", "budget.warned", "identity.hidden", "allowance.requested", "shortlist.keyword_confirm"}
WARN = {"ai.fallback", "ai.quota", "ai.off", "outbox.retry", "pod.lock_warned", "error.shown", "incident.opened", "run.degraded", "fixture.cache_stale", "shortlist.sent_unchecked"}
COST = {"ai.call", "extraction.cached", "list.filtered", "run.finished", "ai.rescored", "second_pass.finished"}
COST_COLUMN = COST | {"ai.fallback"}

ACTORS = {"fde": "FDE", "recruiter": "Recruiter", "admin": "Admin", "guest": "Guest"}
INGEST = {"complete": "text complete", "partial": "partial text", "failed": "could not be read", "needs_ocr": "no readable text, needs a person"}
REASON = {"ai_off": "AI is paused", "budget": "AI allowance used", "ai_timeout": "AI took too long", "ai_error": "AI returned an error",
          "ai_quota": "AI provider limit reached — scored by keyword rules",
          "low_confidence": "AI was unsure", "refusal": "AI declined to assess this CV", "no_text": "no readable text"}
FAULT = {"ai_timeout": "AI timeout", "low_confidence": "low confidence", "provider_limit": "provider limit"}
CAUSE = {"ai_off": "AI paused", "ai_quota": "AI provider limit", "budget": "AI allowance used", "ai_timeout": "AI timeout", "ai_error": "AI error",
         "low_confidence": "AI unsure", "refusal": "AI declined", "mixed": "AI unavailable"}
KIND = {"pii": "Privacy", "injection": "Hidden-instruction", "budget": "Budget", "cost_modal": "Cold-batch cost", "ai_off": "AI-paused"}
SUBMITTAL = {"SUBMITTED": "Submitted", "INTERVIEW_FINAL": "Interview", "OFFER_ACCEPTED": "Offer accepted", "PLACED": "Placed",
             "WITHDRAWN": "Withdrawn", "REJECTED": "Rejected", "CANCELLED": "Cancelled"}
WHERE = {"ingest": "Reading", "parse": "Reading", "score": "Scoring", "export": "Export", "save": "Saving"}
# M1: words a visitor typed. They stay in the event's props (the Inspector for ops roles; dropped from the public export) and
# in their own tables (overrides, allowance_requests, support), never in the one-line summary that the export, Grafana, the
# viewer Inspector and container stdout carry. A reviewer audience is shown only when it is one of the tenant's own labels.
FREE_TEXT = {"band.overridden": ("reason",), "ai.off": ("reason",), "allowance.requested": ("reason",), "allowance.declined": ("note",),
             "support.ticket_updated": ("note",)}
AUDIENCE_KEYS = ("audience", "audiences")
_CTRL = dict.fromkeys(c for c in range(32) if c not in (9,)) | {127: None}


def known_audience(v) -> str | None:
    """The audience when it is a reviewer label from the tenant config, else None (free text never reaches a summary)."""
    return v if isinstance(v, str) and v in (TENANT.get("audiences") or ()) else None


def public_props(name: str, p: dict) -> dict:
    """Props without the free text of FREE_TEXT and without typed audiences: what a viewer may read. `has_<key>` marks text that was there."""
    out = dict(p or {})
    for k in FREE_TEXT.get(name, ()):
        if out.pop(k, None):
            out[f"has_{k}"] = True
    if "audience" in out:
        out["audience"] = known_audience(out["audience"])
    if isinstance(out.get("audiences"), list):
        out["audiences"] = [known_audience(a) for a in out["audiences"]]
    return out


def _usd(v) -> str:
    return f"${float(v or 0):.4f}"


def _usd2(v) -> str:
    return f"${float(v or 0):.2f}"


def _cv(p) -> str:
    return f"cv-{p['cv_id']}" if p.get("cv_id") is not None else "a CV"


def _dur(s) -> str:
    s = round(float(s or 0))
    return f"{s} s" if s < 60 else f"{s // 60} min {s % 60} s"


def actor_label(role: str | None) -> str:
    if role in (None, "", "system"):
        return "System"
    if role == "hiring_manager":
        return TENANT.get("hiring_manager") or "Hiring manager"
    return ACTORS.get(role) or (TENANT.get("role_labels") or {}).get(role) or role.replace("_", " ").capitalize()


def plain_cause(err) -> str:
    e = str(err or "").lower()
    if not e:
        return "unknown cause"
    if "password" in e or "encrypt" in e:
        return "the PDF is password-locked"
    if "duplicate" in e or "unique" in e:
        return "already uploaded"
    if "timeout" in e or "timed out" in e or "connect" in e or "refused" in e or "no reply" in e:
        return "no reply"
    if e.startswith("http "):
        return "the other system returned an error"
    if "no hireeventport" in e:
        return "no connection set up"
    if "pdf" in e or "parse" in e or "decode" in e or "unicode" in e:
        return "the file could not be read"
    return "unexpected error"


def port_label(p) -> str:
    if p.get("kind") == "review_link":
        return "Mail"
    return "HCM hire sync" if TENANT.get("hcm", True) else "ERP sync"


def _model(m) -> str:
    """'claude-sonnet-5-5' -> 'Sonnet'."""
    m = str(m or "")
    return next((f.capitalize() for f in ("fable", "opus", "sonnet", "haiku") if f in m), m or "AI")


def _span(line_id) -> str:
    # line ids look like p1.L14
    s = str(line_id or "")
    if s.startswith("p") and ".L" in s:
        pg, ln = s[1:].split(".L", 1)
        return f"p.{pg} · L{ln}"
    return s or "a line"


def _short(title, n=24) -> str:
    t = str(title or "").translate(_CTRL).strip()  # a job title is typed by a visitor: no control characters in a log line
    return t if len(t) <= n else t[: max(1, n - 1)].rstrip() + "…"


def describe(name: str, p: dict, actor: str | None = None, job_title: str | None = None, extra: dict | None = None) -> str:
    """Sentence for one event. `extra` holds looked-up facts (score, band, pages…) that are not stored in props."""
    x = {**p, **(extra or {})}
    a = actor_label(actor)
    ctx = {"title": 24}

    def job():
        return _short(job_title, ctx["title"]) if job_title else "this job"

    def build() -> str:
        cv = _cv(x)
        if name == "cvs.uploaded":
            return f"{a} dropped {x.get('n', 0)} CVs on {job()}"
        if name == "file.triaged":
            return f"{cv} read: {x.get('pages', 1)} pages, {INGEST.get(x.get('ingest'), 'text complete')}"
        if name == "run.started":
            return f"Run {x.get('run_id')} started: {x.get('n', 0)} CVs for {job()}"
        if name == "run.finished":
            failed, n = int(x.get("failed") or 0), int(x.get("n") or 0)
            k = int(x.get("flagged") or 0)
            tail = f", {k} flagged for review" if k else ""
            if failed:
                return f"Run {x.get('run_id')} done, {failed} failed: {n - failed} of {n} CVs scored, {_usd(x.get('cost_usd'))}{tail}"
            if k:
                return f"Run {x.get('run_id')} done: {n} CVs, {x.get('ai_calls', 0)} AI calls, {_usd(x.get('cost_usd'))}{tail}"
            return (f"Run {x.get('run_id')} done: {n} CVs, {x.get('cache_hits', 0)} cached, {x.get('ai_calls', 0)} AI calls, "
                    f"{_usd(x.get('cost_usd'))}, {_dur(x.get('duration_s'))}")
        if name == "ai.call":
            mock = "Mock " if str(x.get("model") or "").startswith("mock") or os.environ.get("ATS_AI", "mock") == "mock" else ""
            return f"{mock}AI read {cv}: {int(x.get('tokens_in') or 0):,} tokens in, {int(x.get('tokens_out') or 0):,} out, {int(x.get('latency_ms') or 0) / 1000:.1f} s"
        if name == "extraction.cached":
            return f"{cv} scored from cache: no AI call"
        if name == "list.filtered":
            return f"{a} re-sorted {x.get('n', 0)} CVs from stored facts: no AI call"
        if name == "pii.masked":
            counts = {k: v for k, v in (x.get("counts") or {}).items() if v}
            kinds = ", ".join(k.lower() for k, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:3])
            return f"{cv}: hid {sum(counts.values())} personal details before the AI call ({kinds})"
        if name == "cv.instruction_flagged":
            return f"{cv}: hidden instruction at {_span(x.get('line_id'))} ignored; scored normally"
        if name == "guardrail.shown":
            return f"{KIND.get(x.get('kind'), 'Safety')} guard shown to {a}"
        if name == "ai.fallback":
            return f"{cv} scored by keyword rules: {REASON.get(x.get('reason'), 'AI was not used')}"
        if name == "ai.quota":
            return "AI provider limit reached — keyword rules active"
        if name == "ai.off":
            return f"{a} paused AI on this site" + (", with a reason" if x.get("reason") or x.get("has_reason") else "")
        if name == "ai.on":
            return f"{a} turned AI back on"
        if name == "fault.set":
            if not x.get("fault"):
                return f"{a} cleared the injected fault"
            if x.get("system"):  # a downstream lock (handoff.py): the hire receiver holds events, AI is untouched
                return f"{a} locked {x['system']}: hire events are held until it reopens"
            return f"{a} injected a fault: {FAULT.get(x['fault'], 'a fault')}. New CVs use keyword rules"
        if name == "budget.held":
            return f"AI budget used: {_usd2(x.get('spent_usd'))} of {_usd2(x.get('cap_usd'))}. New CVs use keyword rules"
        if name == "budget.warned":
            return f"AI allowance warning: {_usd2(x.get('spent_usd'))} of {_usd2(x.get('cap_usd'))} used this month"
        if name == "candidate.erased":
            return f"{a} erased {x.get('ref') or 'a candidate'} at the candidate's request. Receipt {x.get('receipt') or ''}".strip()
        if name == "identity.hidden":
            return f"Identity hidden on the {job()} shortlist: {x.get('removed', 0)} details removed"
        if name == "band.viewed":
            b = x.get("band")
            return f"{a} filtered to {'Band ' + str(b) if b else 'all bands'}: {x.get('n', 0)} CVs"
        if name == "cv.opened":
            return f"{a} opened {cv} ({x.get('score')} · {x.get('band')})"
        if name == "cv.file_opened":
            return f"{a} opened the original file of {cv}"
        if name == "reason.opened":
            return f"{a} read why {cv} scored {x.get('score')} · {x.get('band')}"
        if name == "span.opened":
            return f"{a} checked the quote at {_span(x.get('line_id'))} in {cv}"
        if name == "ai_input.opened":
            return f"{a} viewed the masked text the AI saw for {cv}"
        if name == "band.overridden":
            r = str(x.get("reason") or "").strip() or x.get("has_reason")  # the words stay in `overrides`, never in the sentence
            return f"{a} moved {cv} from Band {x.get('from')} to {x.get('to')}" + (", with a reason" if r else "")
        if name == "shortlist.added":
            return f"{a} shortlisted {x.get('n', 0)} CVs for {job()}"
        if name == "guest.link_sent":
            t = x.get("after_s")
            return (f"{a} sent a {'blind' if x.get('blind') else 'named'} guest link for {job()} ({x.get('expiry_hours')} h)"
                    + (f", {_dur(t)} after upload" if t is not None else ""))
        if name == "guest.opened":
            return f"Guest opened the {job()} shortlist ({'blind' if x.get('blind') else 'named'})"
        if name == "guest.answered":
            return f"Guest {'revised the answer to' if x.get('revised') else 'chose'} {x.get('action')} for profile {x.get('ref')}"
        if name == "link.revoked":
            return f"{a} revoked the guest link for {job()}"
        if name == "link.reissued":
            return f"{a} reissued the review link for {known_audience(x.get('audience')) or 'the reviewer'} on {job()}"
        if name == "link.audit_exported":
            return f"{a} exported the link audit for {job()}: {x.get('n', 0)} rows"
        if name == "link.reminded":
            return f"{a} reminded {known_audience(x.get('audience')) or 'the reviewer'} about the {job()} shortlist"
        if name == "candidate.withdrawn":
            return f"Profile {x.get('ref')} withdrawn from the {job()} guest link: no longer available"
        if name == "shortlist.exported":
            return f"{a} exported the decision trail for {job()}"
        if name == "link.delivered":
            return f"Review link for {job()} delivered to {known_audience(x.get('audience')) or 'the reviewer'}"
        if name == "decision.logged":
            k = int(x.get("reviewers") or 1)
            return f"{x.get('ref') or 'A profile'} decided for {job()}: {k} of {k} reviewer{'s' if k != 1 else ''} answered"
        if name == "submittal.moved":
            to = SUBMITTAL.get(x.get("to"), str(x.get("to") or "").replace("_", " ").capitalize())
            if not x.get("from") or x.get("from") not in SUBMITTAL:
                return f"cand-{x.get('candidate_id')} {to.lower()} for {job()}" if x.get("to") == "SUBMITTED" else f"{a} moved cand-{x.get('candidate_id')} to {to} for {job()}"
            return f"{a} moved cand-{x.get('candidate_id')} from {SUBMITTAL[x['from']]} to {to} for {job()}"
        if name == "offer.changed":
            again = f"; {str(x['relocked'])[:30]} must approve again" if x.get("relocked") else ""
            return f"{a} changed the offer for cand-{x.get('candidate_id')} on {job()}{again}"
        if name == "answer.reopened":
            why = "the offer changed" if x.get("kind") == "offer_changed" else "asked again"
            return f"{str(x.get('audience') or 'Reviewer')[:30]} reopened for {x.get('ref')} on {job()}: {why}"
        if name == "outbox.sent":
            what = f"cand-{x['candidate_id']} placed" if x.get("candidate_id") is not None else "message sent"
            if x.get("kind") == "review_link":
                what = "review link sent"
            return f"{port_label(x)} delivered: {what}" + (" (already had it, ignored)" if x.get("duplicate") else "")
        if name == "outbox.retry":
            cause = x.get("cause") or x.get("error") or "unknown cause"
            if x.get("dead"):
                return f"{port_label(x)} gave up after {x.get('attempts')} tries: {cause}"
            return f"{port_label(x)} failed: {cause}. Try {x.get('attempts')} of {x.get('max', 6)}, next in {int(x.get('next_s') or 0)} s"
        if name == "pod.lock_warned":
            return f"cand-{x.get('candidate_id')} is interviewing in another pod: {x.get('lock_status')} lock, check before booking"
        if name == "lock.released":
            held = {"SOFT_LOCKED": "Finalist", "HARD_LOCKED": "Offer", "PLACED": "Placed"}.get(x.get("lock_status"), "Lock")
            return f"cand-{x.get('candidate_id')} is free again for every pod: {held} hold released"
        if name == "inspector.toggled":
            return f"{a} {'closed' if x.get('open') is False else 'opened'} the Inspector"
        if name == "core.viewed":
            return f"{a} opened the shared-core panel: {x.get('pct', 0)}% core"
        if name == "demo.reset":
            return f"{a} reset the demo data: {x.get('jobs', 0)} jobs reseeded"
        if name == "error.shown":
            return f"{WHERE.get(x.get('where'), 'A step')} failed for {cv}: {x.get('cause') or x.get('error') or 'unknown cause'}. Nothing else was lost"
        if name == "incident.opened":
            return "AI provider limit reached: new CVs use keyword rules" + (f". Ticket {x['ticket_id']} opened" if x.get("ticket_id") else "")
        if name == "incident.resolved":
            return f"AI is back after {_dur(x.get('duration_s'))}: {x.get('n', 0)} CVs were scored by keyword rules"
        if name == "support.ticket_opened":
            return f"Support ticket {x.get('ticket_id')} opened: first reply within {x.get('target_min')} min"
        if name == "support.ticket_updated":
            return f"Support update on {x.get('ticket_id') or 'ticket'}"
        if name == "allowance.requested":
            return f"{a} asked for {_usd2(x.get('amount_usd'))} more AI allowance, with a reason"
        if name == "allowance.approved":
            return f"{TENANT.get('support_name')} approved {_usd2(x.get('amount_usd'))} more AI allowance; cap now {_usd2(x.get('new_cap'))}"
        if name == "allowance.declined":
            return (f"{TENANT.get('support_name')} declined {_usd2(x.get('amount_usd'))} more AI allowance"
                    + (", with a note" if x.get("note") or x.get("has_note") else ""))
        if name == "ai.rescored":
            return f"Re-score done: {x.get('n', 0)} CVs, {x.get('changed', 0)} bands changed, {_usd(x.get('cost_usd'))}"
        if name == "link.rescored_note":
            return f"{x.get('k', 0)} people on link {x.get('link_id')} were keyword-scored; {x.get('changed', 0)} bands changed after re-score"
        if name == "shortlist.keyword_confirm":
            return f"{a} chose {'Send anyway' if x.get('choice') != 'wait' else 'Wait for AI'} with {x.get('k', 0)} keyword-only of {x.get('n', 0)}"
        if name == "run.degraded":
            return f"Run {x.get('run_id')}: {x.get('n', 0)} CVs keyword-screened: {CAUSE.get(x.get('cause'), CAUSE['mixed'])}"
        if name == "fixture.cache_stale":
            return f"Fixture AI cache is stale for cv-{x.get('cv_id')}: rebuild it locally with scripts/build_fixture_cache.py"
        if name == "intake.pulled":
            return f"{a} pulled {x.get('received', 0)} new applications from {str(x.get('source_label') or 'the job board')[:34]} for {job()}"
        if name == "intake.reset":
            return f"{a} reset the job-board feed for {job()}: {x.get('n', 0)} applications removed"
        if name == "cv.integrity_flagged":
            return f"{cv}: possible manipulation ({x.get('what') or 'flagged for review'})"
        if name == "cv.integrity_reviewed":
            if x.get("decision") == "cleared":
                return f"{a} cleared {cv}: no manipulation after review"
            return f"{a} confirmed the possible manipulation on {cv}"
        if name == "second_pass.started":
            return (f"{a} started the second check on {x.get('n', 0)} CVs ({_model(x.get('model'))}), about {_usd2(x.get('estimate_usd'))}"
                    + (f", {x['cached']} from cache" if x.get("cached") else ""))
        if name == "second_pass.finished":
            bits = [f"{x.get('disagreements', 0)} disagree{'s' if x.get('disagreements') == 1 else ''} with the first pass",
                    f"{x.get('flagged', 0)} possible manipulation"]
            if x.get("unavailable"):
                bits.append(f"{x['unavailable']} not checked")
            out = f"Second check on {x.get('n', 0)} CVs ({_model(x.get('model'))}): {', '.join(bits)}, {_usd2(x.get('cost_usd'))}"
            if len(out) > MAX_LEN:  # keep the cost visible: drop words, never the dollar figure
                bits[0] = f"{x.get('disagreements', 0)} disagree{'s' if x.get('disagreements') == 1 else ''}"
                out = f"Second check on {x.get('n', 0)} CVs ({_model(x.get('model'))}): {', '.join(bits)}, {_usd2(x.get('cost_usd'))}"
            if len(out) > MAX_LEN:
                bits = [b.replace(" not checked", " unchecked") for b in bits]
                out = f"Second check, {x.get('n', 0)} CVs: {', '.join(bits)}, {_usd2(x.get('cost_usd'))}"
            return out
        if name == "shortlist.check_failed":
            more = int(x.get("n") or 1) - 1
            who = f"cv-{x.get('cv_id')}" + (f" and {more} more" if more > 0 else "")
            verb = "show" if more > 0 else "shows"
            return f"Shortlist {x.get('shortlist_id')} check failed: {who} {verb} possible manipulation ({x.get('what') or 'flagged for review'})"
        if name == "shortlist.check_passed":
            return f"Shortlist {x.get('shortlist_id')} check passed: {x.get('n', 0)} CVs, no possible manipulation open"
        if name == "shortlist.sent_unchecked":
            return f"{a} sent shortlist {x.get('shortlist_id')} with {x.get('n', 0)} CVs the second check could not read"
        if name == "rating.given":
            return f"{a} rated {x.get('score')}/5 on {x.get('screen')}"
        if name == "job.drafted":
            how = {"ai": "AI", "keywords": "keyword rules", "similar": "a similar job"}.get(x.get("source"), "keyword rules")
            return f"{a} drafted job criteria from pasted text ({how}{', cached' if x.get('cached') else ''}), {_usd(x.get('cost_usd'))}"
        if name == "job.created":
            return f"{a} created {job()} with {x.get('n_must', 0)} must-haves"
        if name == "job.imported":
            return f"{a} imported {job()} from {x.get('source') or 'the job source'} {x.get('ref') or ''}".rstrip()
        if name == "cvs.imported":
            return f"{a} imported {x.get('n', 0)} CVs from {x.get('source') or 'a source'} for {job()}"
        if name == "job.pool_scored":
            return f"{a} ranked the existing pool for {job()}: {x.get('n', 0)} CVs, about {_usd2(x.get('estimate_usd'))}"
        return name

    try:
        s = build()
        for ttl in (24, 14, 8):  # shrink the job title before cutting the sentence
            if len(s) <= MAX_LEN:
                break
            ctx["title"] = ttl
            s = build()
        return s if len(s) <= MAX_LEN else s[: MAX_LEN - 1].rstrip() + "…"
    except Exception:  # noqa: BLE001
        return name


def _level(name: str, p: dict) -> str:
    if name == "file.triaged":
        return "info" if p.get("ingest") in (None, "complete") else "warn"
    if name == "run.finished":
        return "warn" if p.get("failed") else "cost"
    if name == "fault.set":
        return "warn" if p.get("fault") else "info"
    if name == "outbox.retry":
        return "warn"
    if name in GUARD:
        return "guard"
    if name in WARN:
        return "warn"
    if name in COST:
        return "cost"
    return "info"


def _lookup(cur, name: str, p: dict) -> tuple[str | None, dict]:
    """Job title and facts the sentence needs but props do not carry. Missing rows (RLS, deleted) just give blanks."""
    extra: dict = {}
    jid = p.get("job_id")
    if jid is None and p.get("shortlist_id") is not None:
        cur.execute("SELECT job_id FROM shortlists WHERE id=%s", (p["shortlist_id"],))
        r = cur.fetchone()
        jid = r["job_id"] if r else None
    title = None
    if jid:
        cur.execute("SELECT title FROM jobs WHERE id=%s", (jid,))
        r = cur.fetchone()
        title = r["title"] if r else None
    if name in ("cv.opened", "reason.opened") and p.get("cv_id") is not None and (p.get("score") is None or p.get("band") is None):
        cur.execute("SELECT score, band FROM scores WHERE cv_id=%s AND job_id=%s", (p["cv_id"], jid))
        r = cur.fetchone()
        if r:
            extra.update(score=round(float(r["score"])), band=r["band"])
    if name in ("run.started", "run.finished") and p.get("run_id") is not None:
        cur.execute("SELECT total FROM runs WHERE id=%s", (p["run_id"],))
        r = cur.fetchone()
        extra["n"] = r["total"] if r else 0
        if name == "run.started":
            extra["cached"] = 0
    if name == "guest.link_sent" and jid:
        cur.execute("SELECT extract(epoch FROM (now() - min(ts))) AS s FROM events WHERE name IN ('job.created', 'cvs.uploaded', 'intake.pulled') AND props->>'job_id'=%s", (jid,))
        r = cur.fetchone()
        if r and r["s"] is not None:
            extra["after_s"] = float(r["s"])
    return title, extra


def emit(cur, name: str, props: dict | None = None, actor: str | None = None) -> int:
    if name not in REGISTRY:
        raise UnknownEvent(name)
    readcache.bump()  # an event means state changed (also from background runs, which no request wraps)
    p = {"tenant": TENANT["name"] or os.environ.get("ATS_TENANT", "unknown"), **(props or {})}
    for k in ("file", "filename", "display_name", "name_guess"):
        p.pop(k, None)  # candidate names live in filenames; they never reach an event
    cur.execute("SELECT COALESCE(%s, current_setting('app.role', true), 'system') AS a", (actor,))
    who = cur.fetchone()["a"] or "system"
    title, extra = _lookup(cur, name, p)
    if "error" in p:  # raw exception text can hold names or paths: keep only the plain cause
        extra["cause"] = p["error"] = plain_cause(p["error"])
    cached = bool(p.get("cached") or p.get("cache_hit")) if name in COST_COLUMN else False
    if name == "extraction.cached":
        cached = True
    summary = describe(name, p, who, title, extra)
    level = _level(name, p)
    cost = None
    if name in COST_COLUMN:
        cost = float(p.get("cost_usd") or 0)
    run_id = p.get("run_id") if isinstance(p.get("run_id"), int) else None
    cv_id = p.get("cv_id") if isinstance(p.get("cv_id"), int) else None
    cur.execute(
        "INSERT INTO events(name, props, metric, summary, cost_usd, cached, level, actor, run_id, cv_id, actor_subject)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, ts",
        (name, J(p), REGISTRY[name], summary, cost, cached, level, who, run_id, cv_id, identity.SUBJECT.get()))
    r = cur.fetchone()
    line = {"ts": r["ts"].astimezone(ICT).isoformat(timespec="seconds"), "level": level, "summary": summary, "cost_usd": cost, "cached": cached,
            "name": name, "metric": REGISTRY[name], "tenant": p["tenant"], "actor": who, "run_id": run_id, "job_id": p.get("job_id"), "cv_id": cv_id}
    if os.environ.get("ATS_LOG_PROPS") == "1":
        line["props"] = p
    sys.stdout.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")  # one write: threads must not interleave lines
    sys.stdout.flush()
    return r["id"]

