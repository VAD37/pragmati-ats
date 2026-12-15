"""Guest links: random token (hash stored), expiry, revoke, blind profiles built server-side."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from datetime import UTC, datetime, timedelta

from ats_core import memo
from ats_core.db import J
from ats_core.engine import load_extraction
from ats_core.pipeline import Line, ParsedDoc, Score, blind_profile, residual_pii_scan
from ats_core.pipeline.mask import KINDS, _name_patterns, mask_text
from ats_core.pipeline.redact import looks_like_dates
from ats_core.pipeline.redact import (
    residual_pii_scan as _scan_extra,  # the reviewer-view extras get their own check (below)
)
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


TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_-]{16,128}")  # secrets.token_urlsafe(24) gives 32 of these


def find(cur, token: str) -> dict | None:
    """The link for a token, or None. A token of the wrong shape is unknown without a read. The lookup is by SHA-256 of the token
    (the caller cannot steer the hash, so index timing says nothing about the token); the stored hash is then compared in constant time."""
    if not isinstance(token, str) or not TOKEN_SHAPE.fullmatch(token):
        return None
    h = thash(token)
    cur.execute("SELECT * FROM guest_links WHERE token_hash=%s", (h,))
    row = cur.fetchone()
    return row if row is not None and hmac.compare_digest(str(row["token_hash"]), h) else None


HELD_TEXT = "Held back for a privacy check — the sender has been notified"
ERASED_TEXT = "Removed at the candidate's request"
HELD_REASON = "Privacy check failed: the blind profile still showed personal details, so it was not sent."


def _held(ref: str) -> dict:
    return {"ref": ref, "held": True, "keyword_only": False, "held_text": HELD_TEXT, "held_reason": HELD_REASON, "score": None, "band": None, "reason": "",
            "flags": [], "evidence": {"parts": []}, "removed": {}, "residual_pii_scan": "FAIL"}


def _lines_of(cur, cv_ids: list[int], col: str) -> dict[int, list[dict]]:
    """{cv_id: [{line_id, page, n, zone, text}]} in page order: one read for every CV on the shortlist. `col`: raw_text or masked_text."""
    out: dict[int, list[dict]] = {i: [] for i in cv_ids}
    if cv_ids:
        cur.execute(f"SELECT cv_id, line_id, page, n, zone, {col} AS text FROM cv_lines WHERE cv_id = ANY(%s) ORDER BY cv_id, page, n",
                    (cv_ids,))
        for r in cur.fetchall():
            out[r["cv_id"]].append(r)
    return out


BLIND = memo.Memo(2048)  # one blind profile per distinct input (see _blind_one)


def _blind_one(r: dict, lns: list[dict], sc: Score, p: dict, aliases: dict) -> tuple[dict, dict, int] | None:
    """(payload, removed, masked count) for one person on a blind link, or None when the profile must be held back (it failed the
    residual-PII scan or could not be checked). Computed once per distinct input: the stored CV lines, extraction and score detail,
    the names, the employer aliases and the row fields `p` the payload is built on."""
    pm = r["parsed_meta"] or {}
    names = pm.get("names", [])
    key = memo.digest([(x["line_id"], x["page"], x["n"], x["zone"], x["text"]) for x in lns], pm.get("pages", 1), pm.get("needs_ocr", False),
                      pm.get("hidden_spans", []), pm.get("meta", {}), r["extraction"], r["detail"], names, r["display_name"], aliases, p)

    def make():
        doc = ParsedDoc(lines=[build(Line, {"id": x["line_id"], "page": x["page"], "n": x["n"], "text": x["text"], "zone": x["zone"]}) for x in lns],
                        pages=pm.get("pages", 1), needs_ocr=pm.get("needs_ocr", False), hidden_spans=pm.get("hidden_spans", []), meta=pm.get("meta", {}))
        try:
            bp = blind_profile(doc, load_extraction(r["extraction"]), sc, aliases, names)
            out = _blind_payload(p, bp, sc, doc, [r["display_name"], *names])
        except Exception:  # noqa: BLE001  never serve what could not be checked
            return None
        if out["residual_pii_scan"] != "PASS":
            return None
        return json.dumps(out), dict(bp.removed), bp.pii_tokens_masked_count

    got = BLIND.get(key, make)
    return None if got is None else (json.loads(got[0]), dict(got[1]), got[2])  # a fresh payload per read: callers add keys


def names_shown(tenant) -> bool:
    """`guest.show_names`: a named (not blind) link may carry the person's legal name. Default false: no reviewer link, page or
    email ever carries it; the reviewer reads the alias (`Candidate #01`), as the guest strip and the send dialog promise."""
    return bool(tenant.guest.get("show_names", False)) and not tenant.guest.get("always_blind")


def person_names(r: dict) -> list[str]:
    """Every name a CV row is known by (display name, names the parser found)."""
    return [n for n in [r.get("display_name"), *((r.get("parsed_meta") or {}).get("names") or [])] if isinstance(n, str) and n.strip()]


def scrub_names(payload, names: list[str]):
    """`payload` (any JSON value) with every name and name token in `names` replaced by [NAME]: free text a person or the AI wrote
    (a band note, a reason, a quote, a CV line the masker missed) never carries the legal name to a reviewer."""
    pats = _name_patterns(names)
    if not pats:
        return payload
    s = json.dumps(payload, ensure_ascii=False)
    for p_ in pats:
        s = p_.sub("[NAME]", s)
    return json.loads(s)


def reviewer_text(text: str | None, names: list[str]) -> str | None:
    """A recruiter's note as a reviewer may read it: names, contacts, ids and amounts masked (pipeline.mask)."""
    if not text:
        return text
    return mask_text(text, {k: 0 for k in KINDS}, _name_patterns(names))


def resets_for(cur, link: dict) -> dict[str, dict]:
    """{ref: newest answer_resets row} for this link's reviewer (its audience on its shortlist). A link with no audience: none."""
    if not link.get("audience"):
        return {}
    cur.execute("SELECT DISTINCT ON (ref) ref, kind, note, created_at FROM answer_resets WHERE shortlist_id=%s AND lower(audience)=lower(%s)"
                " ORDER BY ref, id DESC", (link["shortlist_id"], link["audience"]))
    return {r["ref"]: r for r in cur.fetchall()}


def live_answers(cur, link: dict) -> tuple[dict[str, dict], dict[str, dict]]:
    """({ref: the link's newest answer still in force}, {ref: reset}) with flow.decisions' rule: an answer no newer than the newest
    reset of this reviewer for that person (asked again after a hold, or the offer changed after approval) is pending again."""
    cur.execute("SELECT DISTINCT ON (ref) ref, action, reason, created_at FROM guest_answers WHERE link_id=%s ORDER BY ref, id DESC", (link["id"],))
    ans = {a["ref"]: a for a in cur.fetchall()}
    resets = resets_for(cur, link)
    reopened = {ref: rs for ref, rs in resets.items() if ref in ans and ans[ref]["created_at"] <= rs["created_at"]}
    return {ref: a for ref, a in ans.items() if ref not in reopened}, reopened


def profiles(cur, tenant, shortlist_id: int, blind: bool, notify: bool = True, keyword_ids: list[int] | None = None,
             link_id: int | None = None, live: dict[int, dict] | None = None) -> tuple[list[dict], dict]:
    """`link_id`: the reviewer's own link; each profile then carries the answer that link still holds (`answer`), or, when that
    answer was reopened, `answer` None and `reopened` {kind, note?} (the note masked; never an amount).
    `live`: {cv_id: ranked row} the caller already has for these CVs (views.ranked with include_bench); read here when absent."""
    cur.execute(
        "SELECT i.position, d.id AS cv_id, d.display_name, d.parsed_meta, d.extraction, s.detail, d.candidate_id, d.flags,"
        " d.ingest, d.pii_counts, d.source_type, c.global_lock_status"
        " FROM shortlist_items i JOIN cv_documents d ON d.id=i.cv_id JOIN scores s ON s.cv_id=d.id AND s.job_id=d.job_id"
        " LEFT JOIN candidates c ON c.id=d.candidate_id WHERE i.shortlist_id=%s ORDER BY i.position", (shortlist_id,))
    rows = cur.fetchall()
    own, reopened = {}, {}
    if link_id is not None:
        cur.execute("SELECT id, shortlist_id, audience FROM guest_links WHERE id=%s", (link_id,))
        got, reopened = live_answers(cur, cur.fetchone())
        own = {ref: {"action": a["action"], "reason": a["reason"], "at": a["created_at"].isoformat()} for ref, a in got.items()}
    named = not blind and names_shown(tenant)
    cur.execute("SELECT job_id FROM shortlists WHERE id=%s", (shortlist_id,))
    job_id = (cur.fetchone() or {}).get("job_id")
    refs = job_refs(cur, tenant, job_id) if job_id else {}
    from ats_core import views  # local: views imports the pipeline, guest stays importable on its own

    if live is None:
        job = views.get_job(cur, job_id) if job_id else None
        live = {x["cv_id"]: x for x in views.ranked(cur, tenant, job, emit_event=False, include_bench=True,
                                                     cv_ids=[r["cv_id"] for r in rows])["rows"]} if job else {}
    ing = views.ingest_facts(cur, [{"id": r["cv_id"], "parsed_meta": r["parsed_meta"], "ingest": r["ingest"]} for r in rows])
    todo = [r["cv_id"] for r in rows if "erased" not in (r["flags"] or [])]
    text = _lines_of(cur, todo, "raw_text" if blind else "masked_text")  # one read for everyone, not one per person
    has_locks = bool(tenant.get("submittal_locks"))  # availability is a fact only where people are shared between units
    out, masked_fields, pii_total = [], set(), 0
    for r in rows:
        ref = refs[r["cv_id"]]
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
            got = _blind_one(r, text[r["cv_id"]], sc, p, tenant.employer_aliases)
            if got is None:
                out.append(_held(ref))
                if notify:
                    emit(cur, "guardrail.shown", {"kind": "pii", "job_id": job_id, "cv_id": r["cv_id"], "held": True, "guest": True})
                continue
            p, removed, n_masked = got
            masked_fields.update(k for k, v in removed.items() if v)
            pii_total += n_masked
            p["masked_count"] = n_masked
        else:  # a named link: the lines the AI saw (PII placeholders), never the raw text
            p.update(evidence=[x for x in r["detail"].get("parts", [])], removed={}, residual_pii_scan="PASS",
                     masked_count=sum(v for v in (r["pii_counts"] or {}).values() if isinstance(v, int)),
                     **reviewer_extras(sc, [{"id": x["line_id"], "text": x["text"]} for x in text[r["cv_id"]]], []))
            if named:
                p["display_name"] = r["display_name"]
            else:  # names withheld (guest.show_names): the free text too, not only the name field
                p = scrub_names(p, person_names(r))
        f = ing.get(r["cv_id"]) or {}
        p.update(ingest=r["ingest"], ingest_pages=f.get("pages_parsed"), ingest_pages_total=f.get("pages_total"), ingest_chars=f.get("chars"),
                 answer=own.get(ref))
        if ref in reopened:
            rs = reopened[ref]
            p["reopened"] = {"kind": rs["kind"], **({"note": reviewer_text(rs["note"], person_names(r))} if rs["kind"] == "ask_again" and rs["note"] else {})}
        if has_locks and r["source_type"] == "internal_bench":
            p["availability"] = "bench"
        elif has_locks and r["global_lock_status"] == "AVAILABLE":
            p["availability"] = "available"
        out.append(p)
    return out, {"masked_fields": sorted(masked_fields), "pii_tokens_masked_count": pii_total}


def _blind_payload(p: dict, bp, sc: Score, doc: ParsedDoc, name_sources: list[str]) -> dict:
    """Guest payload from structured fields only: no raw lines, file names or internal ids; scrubbed, then scanned again."""
    pl = bp.payload
    parts = _blind_parts(sc, pl.get("lines", []))
    evidence = {k: pl[k] for k in ("role_family", "total_years", "roles", "skills", "certs", "languages") if k in pl}
    evidence["parts"] = parts
    p = {**p, "reason": pl.get("reason", ""), "evidence": evidence, "removed": bp.removed, **reviewer_extras(sc, pl.get("lines", []), pl.get("roles", []))}
    p = _scrub(p, doc, " ".join(name_sources))
    names = [*bp.names, *name_sources]
    p["residual_pii_scan"] = residual_pii_scan({"e": p["evidence"], "r": p["reason"]}, names, bp.employers)
    _keep_safe(p, names, bp.employers)
    return p


VERDICT = {"met": "met", "partial": "partial"}
_YEARS = re.compile(r"([\d.]+) years \(([\d.]+) asked\)")
_OF = re.compile(r"(\d+)/(\d+)")


def reviewer_extras(sc: Score, lines: list[dict], roles: list[dict]) -> dict:
    """What the reviewer page reads beside the score parts: role line, must-haves with their CV line, counts, and the redacted CV lines.
    Built only from the redacted lines handed in (blind-profile lines on a blind link) and from the job's own criteria text."""
    by_id = {ln["id"]: ln["text"] for ln in lines}
    must = []
    for m in sc.must_haves:
        if not isinstance(m, dict):
            continue
        lid = next((i for i in m.get("line_ids") or [] if i in by_id), None)
        must.append({"id": m.get("id"), "text": m.get("text", ""), "verdict": VERDICT.get(m.get("verdict"), "missing"),
                     "quote": by_id[lid][:300] if lid else None, "line_id": lid})
    facts = {}
    for part in sc.parts:
        d = str(part.get("detail") or "")
        if part.get("part") == "years" and (y := _YEARS.search(d)):
            facts["years"] = {"have": float(y.group(1)), "asked": float(y.group(2))}
        elif part.get("part") in ("skills", "nice") and (k := _OF.search(d)):
            facts[part["part"]] = {"met": int(k.group(1)), "total": int(k.group(2))}
    title = next((str(r.get("title") or "").strip() for r in roles if str(r.get("title") or "").strip()), None)
    return {"role": title[:80] if title else None, "must_haves": must, "facts": facts, "cv_lines": [{"id": ln["id"], "text": ln["text"]} for ln in lines]}


def _keep_safe(p: dict, names: list[str], employers: list[str]) -> None:
    """The extras never hold a profile back; what does not pass the residual scan is dropped, line by line."""
    quotes = [m["quote"] for m in p["must_haves"] if m.get("quote")]
    if _scan_extra({"role": p.get("role"), "q": quotes, "l": [ln["text"] for ln in p["cv_lines"]]}, names, employers) == "PASS":
        return
    ok = lambda t: not t or _scan_extra({"t": t}, names, employers) == "PASS"
    if not ok(p.get("role")):
        p["role"] = None
    p["cv_lines"] = [ln for ln in p["cv_lines"] if ok(ln["text"])]
    safe = {ln["id"] for ln in p["cv_lines"]}
    for m in p["must_haves"]:
        if m.get("line_id") not in safe:
            m["quote"] = m["line_id"] = None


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


def job_refs(cur, tenant, job_id: str) -> dict[int, str]:
    """{cv_id: "<ref_prefix> #NN"}: one number per CV of the job, in upload order. The same number on the ranked list (blind tenant),
    the send modal, Shortlists, the decision log and the guest page, whichever shortlist the person is on."""
    return job_refs_many(cur, tenant, [job_id]).get(job_id, {})


def job_refs_many(cur, tenant, job_ids: list[str]) -> dict[str, dict[int, str]]:
    """{job_id: job_refs(job_id)} in one query."""
    prefix = tenant.guest.get("ref_prefix", "Candidate")
    cur.execute("SELECT id, job_id FROM cv_documents WHERE job_id = ANY(%s) ORDER BY id", (job_ids,))
    out: dict[str, dict[int, str]] = {}
    for r in cur.fetchall():
        refs = out.setdefault(r["job_id"], {})
        refs[r["id"]] = f"{prefix} #{len(refs) + 1:02d}"
    return out


def cv_refs(cur, tenant, shortlist_id: int) -> dict[int, str]:
    """{cv_id: ref} for the people on a shortlist, in shortlist order."""
    cur.execute("SELECT i.cv_id, s.job_id FROM shortlist_items i JOIN shortlists s ON s.id=i.shortlist_id WHERE i.shortlist_id=%s ORDER BY i.position",
                (shortlist_id,))
    rows = cur.fetchall()
    refs = job_refs(cur, tenant, rows[0]["job_id"]) if rows else {}
    return {r["cv_id"]: refs[r["cv_id"]] for r in rows if r["cv_id"] in refs}


def shortlist_refs(cur, tenant, shortlist_id: int) -> set[str]:
    return set(cv_refs(cur, tenant, shortlist_id).values())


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
    exists = ref in live_answers(cur, link)[0]  # an answer reopened since (asked again, offer changed) is owed again: no revise needed
    if exists and body.get("revise") is not True:
        raise AnswerError(409, "already answered; send revise=true to change it")
    cur.execute("INSERT INTO guest_answers(link_id, ref, action, reason) VALUES (%s,%s,%s,%s)", (link["id"], ref, action, reason))
    emit(cur, "guest.answered", {"link_id": link["id"], "ref": ref, "action": action, "revised": exists}, actor="guest")
    return {"ok": True, "revised": exists}
