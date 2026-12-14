"""Guest links: random token (hash stored), expiry, revoke, blind profiles built server-side."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from datetime import UTC, datetime, timedelta

from ats_core.engine import load_extraction
from ats_core.pipeline import Line, ParsedDoc, Score, blind_profile
from ats_core.serial import build

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")


def thash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_link(cur, shortlist_id: int, hours: int, blind: bool) -> dict:
    token = secrets.token_urlsafe(24)
    exp = datetime.now(UTC) + timedelta(hours=hours)
    cur.execute("INSERT INTO guest_links(shortlist_id, token_hash, expires_at, blind) VALUES (%s,%s,%s,%s) RETURNING id",
                (shortlist_id, thash(token), exp, blind))
    lid = cur.fetchone()["id"]
    return {"id": lid, "url": f"/g/{token}", "token": token, "expires_at": exp.isoformat(), "blind": blind, "status": "active"}


def link_status(row: dict) -> str:
    if row["revoked"]:
        return "revoked"
    if row["expires_at"] <= datetime.now(UTC):
        return "expired"
    return "active"


def public_link(row: dict) -> dict:
    return {"id": row["id"], "url": None, "token": None, "expires_at": row["expires_at"].isoformat(), "blind": row["blind"], "status": link_status(row)}


def gone_info(cur, row: dict) -> dict:
    """Why a dead link is dead, and who to ask for a new one. No candidate data."""
    status = link_status(row)
    at = row["expires_at"]
    if status == "revoked":
        cur.execute("SELECT ts FROM events WHERE name='link.revoked' AND props->>'link_id'=%s ORDER BY id DESC LIMIT 1", (str(row["id"]),))
        ev = cur.fetchone()
        at = ev["ts"] if ev else at
    cur.execute("SELECT actor FROM events WHERE name='guest.link_sent' AND props->>'link_id'=%s ORDER BY id LIMIT 1", (str(row["id"]),))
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


def profiles(cur, tenant, shortlist_id: int, blind: bool) -> tuple[list[dict], dict]:
    cur.execute(
        "SELECT i.position, d.id AS cv_id, d.display_name, d.parsed_meta, d.extraction, s.score, s.band, s.bucket, s.reason, s.detail, d.candidate_id, d.flags"
        " FROM shortlist_items i JOIN cv_documents d ON d.id=i.cv_id JOIN scores s ON s.cv_id=d.id AND s.job_id=d.job_id"
        " WHERE i.shortlist_id=%s ORDER BY i.position", (shortlist_id,))
    prefix = tenant.guest.get("ref_prefix", "Candidate")
    out, masked_fields, pii_total = [], set(), 0
    for r in cur.fetchall():
        ref = f"{prefix} #{r['position']:02d}"
        sc = build(Score, r["detail"])
        p = {"ref": ref, "score": r["score"], "band": r["band"], "reason": r["reason"],
             "flags": [f for f in r["flags"] if f in ("prompt_injection", "assessment_failed", "needs_ocr")]}
        if blind:
            doc = _doc(cur, r["cv_id"], r)
            names = (r["parsed_meta"] or {}).get("names", [])
            bp = blind_profile(doc, load_extraction(r["extraction"]), sc, tenant.employer_aliases, names)
            payload = _scrub(bp.payload, doc, " ".join([r["display_name"], *names]))
            payload["parts"] = _blind_parts(sc, payload.get("lines", []), bp.payload)
            p.update(evidence=payload, removed=bp.removed, residual_pii_scan=bp.residual_pii_scan)
            masked_fields.update(k for k, v in bp.removed.items() if v)
            pii_total += bp.pii_tokens_masked_count
        else:
            p.update(display_name=r["display_name"], evidence=[x for x in r["detail"].get("parts", [])], removed={}, residual_pii_scan="PASS")
        out.append(p)
    return out, {"masked_fields": sorted(masked_fields), "pii_tokens_masked_count": pii_total}


def _blind_parts(sc: Score, blind_lines: list[dict], payload: dict) -> list[dict]:
    """Score parts for the guest view: quotes only from lines that survived blind redaction (never the raw masked line)."""
    by_id = {ln["id"]: ln["text"] for ln in blind_lines}
    parts = []
    for part in sc.parts:
        ev = []
        for e in part.get("evidence", []):
            text = by_id.get(e.get("line_id"))
            if text is None:
                continue
            q = e.get("quote", "")
            ev.append({"line_id": e["line_id"], "quote": q if q and q in text else text})
        parts.append({"part": part["part"], "points": part["points"], "max": part["max"], "detail": part.get("detail", ""), "evidence": ev})
    return parts


def _scrub(payload, doc: ParsedDoc, name: str):
    """Last server-side guard: contact tokens and the candidate name must never reach a blind payload."""
    text = "\n".join(l.text for l in doc.lines)
    needles = set(EMAIL.findall(text)) | {m.group(0) for m in PHONE.finditer(text)}
    toks = {t for t in re.split(r"\s+", name) if len(t) >= 3}
    s = json.dumps(payload, ensure_ascii=False)
    for n in sorted(needles, key=len, reverse=True):
        s = re.sub(re.escape(n), "[REDACTED]", s, flags=re.IGNORECASE)
    for t in toks:
        s = re.sub(rf"\b{re.escape(t)}\b", "[REDACTED]", s, flags=re.IGNORECASE)
    return json.loads(s)
