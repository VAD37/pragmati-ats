"""Review email: the subject, plain text and HTML one reviewer receives, from the tenant's template for that audience.

One code path for every deployment. The words live in tenant config under `review_mail` (brand, sender, labels, the job block,
one template per audience, one reminder template); this module only fills them and lays them out.

- Context: job title, unit, the job's source ref, a short job block (role, years asked, must-haves), one line per person, what the
  audience is asked to decide, answer-by (the reviewer SLA chase.py escalates on), link expiry, the sender.
- One line per person: the alias on a blind link, the name on a named link; score; must-haves met k of n; one flag at most.
  The person data comes from the guest payload (guest.profiles), so a blind email holds no more than the blind guest page,
  and the person lines go through the residual PII scan again before they are used.
- Smart links: one `Open shortlist` button (the reviewer's own link) and one deep link per person (`/g/<token>?c=<ref>`).
  A link only opens the page; an answer is recorded only by a click on the page (mail scanners prefetch links).
- Masked copies: `mask()` replaces the token with its first 3 characters and `…`, for every place a person reads a sent email later.
- A line in a template shows only when every value it names is known (`{headcount}` on a job with no headcount: no line).
"""
from __future__ import annotations

import re
import string
from datetime import UTC, datetime, timedelta
from html import escape
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Request, Response

from ats_core import flow, views
from ats_core import guest as guestmod
from ats_core import locks as locksmod
from ats_core.pipeline import residual_pii_scan

PREVIEW_TOKEN = "preview"  # the placeholder key in a preview: no link exists yet
ELLIPSIS = "…"
DEFAULT_ESCALATE_H = 48  # chase.DEFAULT_ESCALATE_H; chase imports this module, so the number is repeated, not imported
FLAG_ORDER = ("held", "erased", "withdrawn", "assessment_failed", "needs_ocr", "keyword_only")
_FMT = string.Formatter()
_TOKEN_IN_URL = re.compile(r"/g/([A-Za-z0-9_-]{8,})")


# ---- config ------------------------------------------------------------------------------------------
def conf(tenant) -> dict:
    return tenant.get("review_mail") or {}


def template_for(tenant, audience: str | None) -> dict:
    """The audience's template over the `default` one (names compared case-blind)."""
    t = {str(k).lower(): v or {} for k, v in (conf(tenant).get("templates") or {}).items()}
    return {**t.get("default", {}), **t.get(str(audience or "").lower(), {})}


def label(tenant, key: str, fallback: str) -> str:
    return str((conf(tenant).get("labels") or {}).get(key) or fallback)


def fill(text: str | None, ctx: dict) -> str | None:
    """`text` with its `{fields}` filled from ctx; None when a field it names is missing or empty (the line is left out)."""
    if not text:
        return None
    try:
        names = [f for _, f, _, _ in _FMT.parse(str(text)) if f]
    except ValueError:
        return None
    if any(ctx.get(n) in (None, "", []) for n in names):
        return None
    return str(text).format_map({n: ctx[n] for n in names})


def fill_all(lines, ctx: dict) -> list[str]:
    return [s for s in (fill(x, ctx) for x in (lines or [])) if s]


def mask(token: str | None) -> str:
    """The token as a person may see it in a sent email: first 3 characters and an ellipsis."""
    return (token or "")[:3] + ELLIPSIS


def mask_text(s: str, token: str | None) -> str:
    return s.replace(token, mask(token)) if token and s else s


def token_of(url: str | None) -> str | None:
    m = _TOKEN_IN_URL.search(url or "")
    return m.group(1) if m else None


# ---- time ----------------------------------------------------------------------------------------------
def when(dt: datetime | str | None, tenant) -> str | None:
    """`Thu 17 Dec, 14:00 ICT` in the tenant's mail time zone (`review_mail.tz`: offset_hours, label)."""
    if dt is None:
        return None
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    tz = conf(tenant).get("tz") or {}
    local = dt.astimezone(UTC) + timedelta(hours=float(tz.get("offset_hours") or 0))
    return f"{local:%a} {local.day} {local:%b}, {local:%H:%M} {tz.get('label') or 'UTC'}"


def answer_by(tenant, created_at: datetime, expires_at: datetime) -> datetime:
    """The reviewer SLA: chase.py escalates a reviewer who still owes an answer this long after the send. Never after expiry."""
    h = float(tenant.guest.get("escalate_after_hours", DEFAULT_ESCALATE_H))
    return min(created_at + timedelta(hours=h), expires_at)


# ---- context -------------------------------------------------------------------------------------------
def _num(x) -> str:
    f = float(x)
    return str(int(f)) if f.is_integer() else f"{f:g}"


def job_context(cur, tenant, ports, job: dict) -> dict:
    """Job title, unit, source ref, the short job block, and the position facts where a source or budget adapter knows them."""
    crit = job.get("criteria") or {}
    musts = [str(m.get("text") or "").strip() for m in crit.get("must_haves") or [] if isinstance(m, dict)]
    ctx = {"job_title": job.get("title"), "unit": job.get("unit"), "source_ref": job.get("source_ref"),
           "role_title": crit.get("title") or job.get("title"), "role_family": crit.get("role_family"),
           "years": _num(crit["required_years"]) if crit.get("required_years") not in (None, "", 0) else None,
           "must_list": "; ".join(m for m in musts if m) or None, "must_total": len(musts) or None}
    src = getattr(ports, "job_source", None) if ports is not None else None
    if src is not None and job.get("source_ref"):
        item = src.get(job["source_ref"]) or {}
        ctx["headcount"] = item.get("headcount")
        ctx["start_date"] = item.get("start_date")
    pos = flow.position(ports, job["id"]) if ports is not None else None
    if pos:
        ctx["slots"], ctx["slots_free"] = pos.get("slots"), pos.get("free")
    return ctx


def _flag(tenant, p: dict, withdrawn: bool) -> str | None:
    have = {"held": p.get("held") and not p.get("erased"), "erased": p.get("erased"), "withdrawn": withdrawn,
            "assessment_failed": "assessment_failed" in (p.get("flags") or []), "needs_ocr": "needs_ocr" in (p.get("flags") or []),
            "keyword_only": p.get("keyword_only")}
    flags = conf(tenant).get("flags") or {}
    return next((str(flags.get(k) or k.replace("_", " ")) for k in FLAG_ORDER if have[k]), None)


def people(cur, tenant, shortlist_id: int, blind: bool, keyword_ids: list[int] | None = None) -> list[dict]:
    """One entry per person, from the guest payload: {ref, label, score, met, total, flag, open}. `open`: the person can be opened."""
    profs, _ = guestmod.profiles(cur, tenant, shortlist_id, blind, notify=False, keyword_ids=keyword_ids)
    refs = guestmod.cv_refs(cur, tenant, shortlist_id)
    gone = {refs[c] for c in locksmod.withdrawn_on(cur, shortlist_id, tenant) if c in refs}
    names: list[str] = []
    if blind:  # every name the person data could carry, for the scan below
        cur.execute("SELECT d.display_name, d.parsed_meta FROM shortlist_items i JOIN cv_documents d ON d.id=i.cv_id WHERE i.shortlist_id=%s",
                    (shortlist_id,))
        for r in cur.fetchall():
            names += [r["display_name"], *((r["parsed_meta"] or {}).get("names") or [])]
    out = []
    for p in profs:
        w = p["ref"] in gone
        dead = bool(p.get("held") or p.get("erased") or w)
        musts = [m for m in p.get("must_haves") or [] if isinstance(m, dict)]
        e = {"ref": p["ref"], "label": p["ref"] if blind or dead else (p.get("display_name") or p["ref"]),
             "score": None if dead else p.get("score"), "met": None if dead else sum(1 for m in musts if m.get("verdict") == "met"),
             "total": None if dead else len(musts), "flag": _flag(tenant, p, w), "open": not dead}
        if blind and (residual_pii_scan({"l": e["label"], "f": e["flag"] or ""}, names) != "PASS"
                      or guestmod.EMAIL.search(e["label"]) or guestmod.PHONE.search(e["label"])):
            e = {"ref": p["ref"], "label": p["ref"], "score": None, "met": None, "total": None, "flag": _flag(tenant, {"held": True}, False), "open": False}
        out.append(e)
    return out


def count_of(tenant, n: int) -> str:
    """`1 candidate`, `3 candidates`: the tenant's person word, singular or plural."""
    return f"{n} {label(tenant, 'person', 'Candidate').lower() if n == 1 else label(tenant, 'people', 'candidates')}"


def context(cur, tenant, ports, shortlist_id: int, *, audience: str | None, blind: bool, created_at: datetime, expires_at: datetime,
            base_url: str, token: str, keyword_ids: list[int] | None = None) -> dict:
    cur.execute("SELECT job_id FROM shortlists WHERE id=%s", (shortlist_id,))
    sl = cur.fetchone()
    job = views.get_job(cur, sl["job_id"])
    ctx = job_context(cur, tenant, ports, job)
    ppl = people(cur, tenant, shortlist_id, blind, keyword_ids)
    url = f"{base_url.rstrip('/')}/g/{token}"
    for e in ppl:
        e["url"] = f"{url}?c={quote(e['ref'], safe='')}" if e["open"] else None
    ctx.update(audience=audience, n=len(ppl), people=ppl, url=url, audit_ref=f"SL-{shortlist_id:04d}", blind=blind,
               answer_by=when(answer_by(tenant, created_at, expires_at), tenant), expires=when(expires_at, tenant),
               person=label(tenant, "person", "Candidate"), people_word=label(tenant, "people", "candidates"),
               count=count_of(tenant, len(ppl)))
    ctx["sender"] = fill(conf(tenant).get("sender"), ctx) or conf(tenant).get("brand") or ""
    return ctx


# ---- layout --------------------------------------------------------------------------------------------
def _person_text(tenant, e: dict) -> str:
    bits = [e["label"]]
    if e["score"] is not None:
        bits.append(f"{e['score']}%")
    if e["total"]:
        bits.append(f"{label(tenant, 'must', 'must-haves')} {e['met']} of {e['total']}")
    if e["flag"]:
        bits.append(e["flag"])
    return " · ".join(str(b) for b in bits)


def sections(tenant, tpl: dict, ctx: dict) -> dict:
    """The filled parts of one review email, shared by the text and the HTML layout."""
    return {"subject": (fill(tpl.get("subject"), ctx) or ctx.get("job_title") or "")[:120],
            "greeting": fill(tpl.get("greeting", "{audience},"), ctx),
            "lead": fill_all(tpl.get("lead"), ctx), "ask": fill(tpl.get("ask"), ctx),
            "dates": fill_all([f"{label(tenant, 'answer_by', 'Answer by')} {{answer_by}}", f"{label(tenant, 'expires', 'Link expires')} {{expires}}"], ctx),
            "job_title": label(tenant, "job", "Role"), "job": fill_all(conf(tenant).get("job_facts"), ctx) + fill_all(tpl.get("facts"), ctx),
            "checks_title": fill(tpl.get("checks_title"), ctx), "checks": fill_all(tpl.get("checks"), ctx),
            "people_title": label(tenant, "people_title", "Candidates"), "note": fill(conf(tenant).get("note"), ctx),
            "footer": fill_all(conf(tenant).get("footer"), ctx)}


def text_of(tenant, s: dict, ctx: dict, with_links: bool = True) -> str:
    out = [s["greeting"] or "", "", *s["lead"]]
    if s["ask"]:
        out.append(s["ask"])
    out += [" · ".join(s["dates"])] if s["dates"] else []
    if with_links:
        out += ["", f"{label(tenant, 'open', 'Open shortlist')}: {ctx['url']}"]
    if s["job"]:
        out += ["", s["job_title"], *[f"- {x}" for x in s["job"]]]
    if ctx["people"] is not None:
        out += ["", f"{s['people_title']} ({ctx['n']})"]
    for i, e in enumerate(ctx["people"] or [], 1):
        out.append(f"{i}. {_person_text(tenant, e)}")
        if with_links and e["url"]:
            out.append(f"   {e['url']}")
    if s["checks"]:
        out += ["", s["checks_title"] or "", *[f"- {x}" for x in s["checks"]]]
    if s["note"]:
        out += ["", s["note"]]
    out += ["", ctx["sender"], *s["footer"]]
    return "\n".join(out).strip() + "\n"


def html_of(tenant, s: dict, ctx: dict, with_links: bool = True) -> str:
    c = conf(tenant)
    accent = escape(str(c.get("accent") or "#1F4E79"))
    h = lambda v: escape(str(v))
    td = 'style="padding:0 24px"'
    rows = []
    for i, e in enumerate(ctx["people"] or [], 1):
        facts = " · ".join(x for x in (f"{e['score']}%" if e["score"] is not None else "",
                                       f"{label(tenant, 'must', 'must-haves')} {e['met']} of {e['total']}" if e["total"] else "") if x)
        flag = f'<div style="color:#9A3412;font-size:13px">{h(e["flag"])}</div>' if e["flag"] else ""
        go = (f'<a href="{h(e["url"])}" style="color:{accent};font-weight:600;text-decoration:none">{h(label(tenant, "open_one", "Open"))}</a>'
              if with_links and e["url"] else "")
        rows.append(f'<tr><td style="padding:8px 0;border-top:1px solid #E5E7EB;font-size:14px">{i}. <strong>{h(e["label"])}</strong>'
                    f'<div style="color:#4B5563;font-size:13px">{h(facts)}</div>{flag}</td>'
                    f'<td style="padding:8px 0;border-top:1px solid #E5E7EB;text-align:right;white-space:nowrap">{go}</td></tr>')
    ul = lambda xs: "".join(f'<li style="margin:2px 0">{h(x)}</li>' for x in xs)
    parts = ['<div style="font-family:Arial,Helvetica,sans-serif;color:#111827;background:#F3F4F6;padding:16px">',
             '<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;margin:0 auto;background:#FFFFFF;border-radius:6px">',
             f'<tr><td style="padding:14px 24px;border-bottom:3px solid {accent};font-weight:700;letter-spacing:.04em;color:{accent}">{h(c.get("brand") or "")}</td></tr>',
             f'<tr><td {td}><p style="margin:16px 0 8px">{h(s["greeting"] or "")}</p>',
             *[f'<p style="margin:0 0 8px">{h(x)}</p>' for x in s["lead"]],
             f'<p style="margin:0 0 8px;font-weight:600">{h(s["ask"])}</p>' if s["ask"] else "",
             f'<p style="margin:0 0 16px;color:#4B5563;font-size:13px">{h(" · ".join(s["dates"]))}</p>' if s["dates"] else ""]
    if with_links:
        parts.append(f'<p style="margin:0 0 16px"><a href="{h(ctx["url"])}" style="display:inline-block;background:{accent};color:#FFFFFF;'
                     f'padding:10px 18px;border-radius:4px;font-weight:700;text-decoration:none">{h(label(tenant, "open", "Open shortlist"))}</a></p>')
    if s["job"]:
        parts.append(f'<p style="margin:8px 0 4px;font-weight:700">{h(s["job_title"])}</p><ul style="margin:0 0 12px;padding-left:18px;font-size:14px">{ul(s["job"])}</ul>')
    if ctx["people"] is not None:
        parts.append(f'<p style="margin:8px 0 4px;font-weight:700">{h(s["people_title"])} ({ctx["n"]})</p>'
                     f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{"".join(rows)}</table>')
    if s["checks"]:
        parts.append(f'<p style="margin:16px 0 4px;font-weight:700">{h(s["checks_title"] or "")}</p><ul style="margin:0 0 12px;padding-left:18px;font-size:14px">{ul(s["checks"])}</ul>')
    if s["note"]:
        parts.append(f'<p style="margin:16px 0 0;color:#4B5563;font-size:13px">{h(s["note"])}</p>')
    parts.append(f'<p style="margin:16px 0;font-size:14px">{h(ctx["sender"])}</p></td></tr>')
    if s["footer"]:
        parts.append(f'<tr><td style="padding:10px 24px;border-top:1px solid #E5E7EB;color:#6B7280;font-size:12px">{"<br>".join(h(x) for x in s["footer"])}</td></tr>')
    parts.append("</table></div>")
    return "".join(p for p in parts if p)


def render(cur, tenant, ports, shortlist_id: int, *, audience: str | None, blind: bool, created_at: datetime, expires_at: datetime,
           base_url: str, token: str, keyword_ids: list[int] | None = None) -> dict:
    """{subject, text, html, people} for one reviewer. `people`: [{ref, label, url}] for the deep links."""
    ctx = context(cur, tenant, ports, shortlist_id, audience=audience, blind=blind, created_at=created_at, expires_at=expires_at,
                  base_url=base_url, token=token, keyword_ids=keyword_ids)
    s = sections(tenant, template_for(tenant, audience), ctx)
    return {"subject": s["subject"], "text": text_of(tenant, s, ctx), "html": html_of(tenant, s, ctx), "url": ctx["url"],
            "people": [{"ref": e["ref"], "url": e["url"]} for e in ctx["people"]]}


def masked(m: dict, token: str | None) -> dict:
    """The same email with the reviewer's key cut down to `abc…` everywhere it appears."""
    return {"subject": m["subject"], "text": mask_text(m["text"], token), "html": mask_text(m["html"], token), "mask": mask(token) if token else None}


def render_reminder(tenant, *, audience: str | None, job: dict, waiting: int, n: int, created_at: datetime, expires_at: datetime) -> dict:
    """The reminder (chase.py). The key is stored as a hash only, so a reminder carries no link: it points at the first email."""
    tpl = conf(tenant).get("reminder") or {}
    ctx = {"job_title": job.get("title"), "unit": job.get("unit"), "audience": audience, "waiting": waiting, "n": n,
           "people_word": label(tenant, "people", "candidates"), "count": count_of(tenant, n),
           "waiting_count": count_of(tenant, waiting), "answer_by": when(answer_by(tenant, created_at, expires_at), tenant),
           "expires": when(expires_at, tenant), "people": None, "url": ""}
    ctx["sender"] = fill(conf(tenant).get("sender"), ctx) or conf(tenant).get("brand") or ""
    s = {**sections(tenant, tpl, ctx), "job": [], "checks": [], "note": fill(tpl.get("note"), ctx)}
    s["subject"] = (fill(tpl.get("subject"), ctx) or f"Reminder: {job.get('title')}")[:120]
    return {"subject": s["subject"], "text": text_of(tenant, s, ctx, with_links=False), "html": html_of(tenant, s, ctx, with_links=False)}


# ---- routes --------------------------------------------------------------------------------------------
def _base(request) -> str:
    """The host a preview shows is the host the mail will carry (linksec.public_base): never one the client picked."""
    from ats_core import linksec

    return linksec.public_base(request)


def sent_view(cur, tenant, ports, link: dict, base_url: str) -> dict:
    """Render an active link's shareable draft from the current shortlist. Keep the archived draft for a dead link."""
    cur.execute("SELECT payload FROM outbox WHERE idempotency_key=%s", (flow.mail_key(link["id"]),))
    ob = cur.fetchone()
    v = (ob or {}).get("payload", {}).get("view") if ob else None
    if v and guestmod.link_status(link) != "active":
        return {**v, "stored": True}
    masked_key = (v or {}).get("mask") or ELLIPSIS
    m = render(cur, tenant, ports, link["shortlist_id"], audience=link.get("audience"), blind=link["blind"], created_at=link["created_at"],
               expires_at=link["expires_at"], base_url=base_url, token=masked_key, keyword_ids=list(link.get("keyword_cv_ids") or []))
    return {"subject": m["subject"], "text": m["text"], "html": m["html"], "mask": masked_key, "stored": bool(v)}


def register(app: FastAPI, tenant, *, st, reader, writer) -> None:
    @app.post("/api/shortlists/{sid}/mail-preview")
    async def mail_preview(sid: int, request: Request, role: str = Depends(writer)):
        """The email one reviewer would get, before any link exists: a placeholder key, no link made, no AI call."""
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            body = {}
        body = body if isinstance(body, dict) else {}
        hours = int(body.get("expiry_hours") or tenant.guest.get("default_hours", 72))
        if hours not in (24, 48, 72):
            raise HTTPException(400, "expiry_hours must be 24, 48 or 72")
        aud = str(body.get("audience") or "").strip()[: flow.AUDIENCE_MAX] or None
        blind = bool(body.get("blind")) or bool(tenant.guest.get("always_blind"))
        s = st(request)
        with s.db.tx(role) as cur:
            cur.execute("SELECT 1 FROM shortlists WHERE id=%s", (sid,))
            if not cur.fetchone():
                raise HTTPException(404, "shortlist not found")
            now = datetime.now(UTC)
            m = render(cur, tenant, s.ports, sid, audience=aud, blind=blind, created_at=now, expires_at=now + timedelta(hours=hours),
                       base_url=_base(request), token=PREVIEW_TOKEN)
        return {"subject": m["subject"], "text": m["text"], "html": m["html"], "audience": aud, "blind": blind}

    @app.get("/api/shortlists/{sid}/links/{link_id}/mail")
    def link_mail(sid: int, link_id: int, request: Request, response: Response, role: str = Depends(reader)):
        """A reviewer's current draft or archived email, with its key masked."""
        s = st(request)
        with s.db.tx(role) as cur:
            cur.execute("SELECT * FROM guest_links WHERE id=%s AND shortlist_id=%s", (link_id, sid))
            link = cur.fetchone()
            if not link or not link.get("audience"):
                raise HTTPException(404, "no review email for this link")
            v = sent_view(cur, tenant, s.ports, link, _base(request))
            dv = flow.delivery(cur, [link])[link["id"]]
        response.headers["Cache-Control"] = "no-store"
        return {"link_id": link_id, "audience": link["audience"], "subject": v["subject"], "text": v["text"], "html": v["html"],
                "mask": v.get("mask"), "stored": v["stored"], "delivery": dv, "status": guestmod.link_status(link)}
