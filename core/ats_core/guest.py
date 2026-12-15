"""Guest links: random token (hash stored), expiry, revoke, blind profiles built server-side."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from datetime import UTC, datetime, timedelta

from ats_core.db import J
from ats_core.engine import load_extraction
from ats_core.pipeline import Line, ParsedDoc, Score, blind_profile, residual_pii_scan
from ats_core.pipeline.redact import looks_like_dates
from ats_core.serial import build
from ats_core.telemetry.events import emit

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")


def thash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_link(cur, shortlist_id: int, hours: int, blind: bool, keyword_cv_ids: list[int] | None = None,
             audience: str | None = None, email: str | None = None) -> dict:
    """`audience` and `email` name the one reviewer this link is for (None: the old link anybody may be handed)."""
    token = secrets.token_urlsafe(24)
    exp = datetime.now(UTC) + timedelta(hours=hours)
    kw = list(keyword_cv_ids or [])
    cur.execute("INSERT INTO guest_links(shortlist_id, token_hash, expires_at, blind, keyword_only_count, keyword_cv_ids, audience, email)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id", (shortlist_id, thash(token), exp, blind, len(kw), J(kw), audience, email))
    lid = cur.fetchone()["id"]
    return {"id": lid, "shortlist_id": shortlist_id, "url": f"/g/{token}", "token": token, "expires_at": exp.isoformat(), "blind": blind,
            "status": "active", "audience": audience, "email": email}


def link_status(row: dict) -> str:
    if row["revoked"]:
        return "revoked"
    if row["expires_at"] <= datetime.now(UTC):
        return "expired"
    return "active"


def public_link(row: dict) -> dict:
    return {"id": row["id"], "url": None, "token": None, "expires_at": row["expires_at"].isoformat(), "blind": row["blind"], "status": link_status(row),
            "audience": row.get("audience"), "email": row.get("email"), "keyword_only_count": row.get("keyword_only_count", 0), "rescored_note": row.get("rescored_note")}


def gone_info(cur, row: dict) -> dict:
    """Why a dead link is dead, and who to ask for a new one. No candidate data."""
    status = link_status(row)
    at = row["expires_at"]
    if status == "revoked":
        cur.execute("SELECT ts FROM events WHERE name='link.revoked' AND props->>'link_id'=%s ORDER BY id DESC LIMIT 1", (str(row["id"]),))
        ev = cur.fetchone()
        at = ev["ts"] if ev else at
    cur.execute("SELECT actor FROM events WHERE name='guest.link_sent' AND (props->>'link_id'=%s OR props->'link_ids' @> %s::jsonb) ORDER BY id LIMIT 1",
                (str(row["id"]), json.dumps([row["id"]])))
    who = cur.fetchone()
    cur.execute("SELECT j.unit, j.title FROM shortlists s JOIN jobs j ON j.id=s.job_id WHERE s.id=%s", (row["shortlist_id"],))
    j = cur.fetchone() or {}
    return {"message": "link expired or revoked", "status": status, "at": at.isoformat(), "sender_unit": j.get("unit"),
            "sender_role": who["actor"] if who else None, "job_title": j.get("title")}


def find(cur, token: str) -> dict | None:
    cur.execute("SELECT * FROM guest_links WHERE token_hash=%s", (thash(token),))
    return cur.fetchone()


def _doc(cur, cv_id: int, d: dict) -> ParsedDoc:
    cur.execute("SELECT line_id, page, n, zone, raw_text FROM cv_lines WHERE cv_id=%s ORDER BY page, n", (cv_id,))
    ls = [build(Line, {"id": r["line_id"], "page": r["page"], "n": r["n"], "text": r["raw_text"], "zone": r["zone"]}) for r in cur.fetchall()]
    pm = d["parsed_meta"] or {}
    return ParsedDoc(lines=ls, pages=pm.get("pages", 1), needs_ocr=pm.get("needs_ocr", False),
                     hidden_spans=pm.get("hidden_spans", []), meta=pm.get("meta", {}))


HELD_TEXT = "Held back for a privacy check — the sender has been notified"
ERASED_TEXT = "Removed at the candidate's request"
HELD_REASON = "Privacy check failed: the blind profile still showed personal details, so it was not sent."


def _held(ref: str) -> dict:
    return {"ref": ref, "held": True, "keyword_only": False, "held_text": HELD_TEXT, "held_reason": HELD_REASON, "score": None, "band": None, "reason": "",
            "flags": [], "evidence": {"parts": []}, "removed": {}, "residual_pii_scan": "FAIL"}


def profiles(cur, tenant, shortlist_id: int, blind: bool, notify: bool = True, keyword_ids: list[int] | None = None) -> tuple[list[dict], dict]:
    cur.execute(
        "SELECT i.position, d.id AS cv_id, d.display_name, d.parsed_meta, d.extraction, s.detail, d.candidate_id, d.flags"
        " FROM shortlist_items i JOIN cv_documents d ON d.id=i.cv_id JOIN scores s ON s.cv_id=d.id AND s.job_id=d.job_id"
        " WHERE i.shortlist_id=%s ORDER BY i.position", (shortlist_id,))
    rows = cur.fetchall()
    prefix = tenant.guest.get("ref_prefix", "Candidate")
    cur.execute("SELECT job_id FROM shortlists WHERE id=%s", (shortlist_id,))
    job_id = (cur.fetchone() or {}).get("job_id")
    from ats_core import views  # local: views imports the pipeline, guest stays importable on its own

    job = views.get_job(cur, job_id) if job_id else None
    live = {x["cv_id"]: x for x in views.ranked(cur, tenant, job, emit_event=False, include_bench=True)["rows"]} if job else {}
    out, masked_fields, pii_total = [], set(), 0
    for r in rows:
        ref = f"{prefix} #{r['position']:02d}"
        if "erased" in (r["flags"] or []):  # the candidate asked to be removed: the link stays valid, the person is gone
            out.append({**_held(ref), "erased": True, "held_text": ERASED_TEXT, "held_reason": ERASED_TEXT, "residual_pii_scan": "PASS"})
            continue
        sc = build(Score, r["detail"])
        kw = (r["cv_id"] in keyword_ids) if keyword_ids is not None else (r["detail"].get("screened_by") == "rules_only")
        lv = live.get(r["cv_id"])  # the live row the recruiter list shows: tenant rules, FAILED-assessment cap, overrides
        sc_live = lv or {"score": sc.score, "band": sc.band, "reason": sc.reason, "flags": list(r["flags"])}
        p = {"ref": ref, "score": None if kw else sc_live["score"], "band": sc_live["band"], "reason": sc_live["reason"], "keyword_only": kw,
             "flags": [f for f in sc_live["flags"] if f in ("assessment_failed", "needs_ocr")]}
        if lv and lv.get("override"):
            p["band_note"] = lv["override"]["note"]
        if blind:
            doc = _doc(cur, r["cv_id"], r)
            names = (r["parsed_meta"] or {}).get("names", [])
            try:
                bp = blind_profile(doc, load_extraction(r["extraction"]), sc, tenant.employer_aliases, names)
                p = _blind_payload(p, bp, sc, doc, [r["display_name"], *names])
                ok = p["residual_pii_scan"] == "PASS"
            except Exception:  # noqa: BLE001  never serve what could not be checked
                ok = False
            if not ok:
                out.append(_held(ref))
                if notify:
                    emit(cur, "guardrail.shown", {"kind": "pii", "job_id": job_id, "cv_id": r["cv_id"], "held": True, "guest": True})
                continue
            masked_fields.update(k for k, v in bp.removed.items() if v)
            pii_total += bp.pii_tokens_masked_count
        else:
            p.update(display_name=r["display_name"], evidence=[x for x in r["detail"].get("parts", [])], removed={}, residual_pii_scan="PASS")
        out.append(p)
    return out, {"masked_fields": sorted(masked_fields), "pii_tokens_masked_count": pii_total}


def _blind_payload(p: dict, bp, sc: Score, doc: ParsedDoc, name_sources: list[str]) -> dict:
    """Guest payload from structured fields only: no raw lines, file names or internal ids; scrubbed, then scanned again."""
    pl = bp.payload
    parts = _blind_parts(sc, pl.get("lines", []))
    evidence = {k: pl[k] for k in ("role_family", "total_years", "roles", "skills", "certs", "languages") if k in pl}
    evidence["parts"] = parts
    p = {**p, "reason": pl.get("reason", ""), "evidence": evidence, "removed": bp.removed}
    p = _scrub(p, doc, " ".join(name_sources))
    names = [*bp.names, *name_sources]
    p["residual_pii_scan"] = residual_pii_scan({"e": p["evidence"], "r": p["reason"]}, names, bp.employers)
    return p


def _blind_parts(sc: Score, blind_lines: list[dict]) -> list[dict]:
    """Score parts for the guest view: quotes only from lines that survived blind redaction (injection lines are already gone)."""
    by_id = {ln["id"]: ln["text"] for ln in blind_lines}
    parts = []
    for part in sc.parts:
        ev, seen = [], set()
        for e in part.get("evidence", []):
            text = by_id.get(e.get("line_id"))
            if text is None or e["line_id"] in seen:
                continue
            seen.add(e["line_id"])
            q = e.get("quote", "")
            ev.append({"line_id": e["line_id"], "quote": (q if q and q in text else text)[:300]})
        parts.append({"part": part["part"], "points": part["points"], "max": part["max"], "detail": _detail(part.get("detail", ""), by_id), "evidence": ev})
    return parts


def _detail(d: str, by_id: dict) -> str:
    from ats_core.pipeline.guard import scan_lines

    return "" if scan_lines([Line(id="x", page=0, n=0, text=str(d))]) else str(d)


def _scrub(payload, doc: ParsedDoc, name: str):
    """Last server-side guard: contact tokens and the candidate name never reach a blind payload. Date ranges survive."""
    text = "\n".join(l.text for l in doc.lines)
    needles = set(EMAIL.findall(text)) | {m.group(0) for m in PHONE.finditer(text) if not looks_like_dates(m.group(0))}
    toks = {t for t in re.split(r"\s+", name) if len(t) >= 3}
    s = json.dumps(payload, ensure_ascii=False)
    for n in sorted(needles, key=len, reverse=True):
        s = re.sub(re.escape(n), "[REDACTED]", s, flags=re.IGNORECASE)
    for t in toks:
        s = re.sub(rf"(?<![\w]){re.escape(t)}(?![\w])", "[REDACTED]", s, flags=re.IGNORECASE)
    return json.loads(s)


REASON_MAX = 500


class AnswerError(ValueError):
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status, self.msg = status, msg


def shortlist_refs(cur, tenant, shortlist_id: int) -> set[str]:
    cur.execute("SELECT count(*) AS n FROM shortlist_items WHERE shortlist_id=%s", (shortlist_id,))
    prefix = tenant.guest.get("ref_prefix", "Candidate")
    return {f"{prefix} #{i:02d}" for i in range(1, int(cur.fetchone()["n"]) + 1)}


def record_answer(cur, tenant, link: dict, body: dict) -> dict:
    """One answer per profile per link. The ref must be on the link's shortlist, the action in the tenant enum.
    The reason is stored for staff only: it never goes into an event summary or telemetry. A second answer needs revise=true; history stays."""
    ref, action = body.get("ref"), body.get("action")
    reason = str(body.get("reason") or "").strip()[:REASON_MAX]
    if not isinstance(ref, str) or ref not in shortlist_refs(cur, tenant, link["shortlist_id"]):
        raise AnswerError(400, "unknown profile")
    if not isinstance(action, str) or action not in tenant["ui"]["guestActions"]:
        raise AnswerError(400, "unknown action")
    if len(reason) < int(tenant.guest.get("reason_min", {}).get(action, 0)):
        raise AnswerError(422, "reason too short")
    cur.execute("SELECT 1 FROM guest_answers WHERE link_id=%s AND ref=%s LIMIT 1", (link["id"], ref))
    exists = cur.fetchone() is not None
    if exists and body.get("revise") is not True:
        raise AnswerError(409, "already answered; send revise=true to change it")
    cur.execute("INSERT INTO guest_answers(link_id, ref, action, reason) VALUES (%s,%s,%s,%s)", (link["id"], ref, action, reason))
    emit(cur, "guest.answered", {"link_id": link["id"], "ref": ref, "action": action, "revised": exists}, actor="guest")
    return {"ok": True, "revised": exists}
