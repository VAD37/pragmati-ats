"""Candidate erasure (Decree 13 request). Deletes the person; keeps what the business needs to stay auditable.

Deleted: raw and masked CV lines, display name, file name, file hash, contact hash (dedupe), cached AI facts, quotes in score detail.
Kept: scores (number, band), events, guest answers and shortlist rows, now pointing at a tombstone (`cand-<id>`, "Erased (ER-0001)").
Typed words about the person (band-change reasons, integrity notes, reviewers' reasons, the reason props of their events) are removed.
The receipt stores a SHA-256 of the erased record (text + name + file hash), so we can prove what was erased without keeping it.
"""
from __future__ import annotations

import hashlib
import json

from psycopg.errors import LockNotAvailable

from ats_core import files
from ats_core.db import J
from ats_core.telemetry import emit

REMOVED_TEXT = "Removed at the candidate's request"


class ErasureError(Exception):
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status, self.msg = status, msg


def record_hash(cand: dict, docs: list[dict], lines: dict[int, list[dict]]) -> str:
    rec = {"candidate": {"id": cand["id"], "display_name": cand["display_name"], "dedupe_hash": cand["dedupe_hash"]},
           "documents": [{"id": d["id"], "job_id": d["job_id"], "filename": d["filename"], "raw_sha256": d["raw_sha256"], "display_name": d["display_name"],
                          "lines": lines.get(d["id"], [])} for d in docs]}
    return hashlib.sha256(json.dumps(rec, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def erase(cur, tenant, engine, cid: int, role: str, confirm_name: str | None = None) -> dict:
    try:
        cur.execute("SELECT * FROM candidates WHERE id=%s FOR UPDATE NOWAIT", (cid,))
    except LockNotAvailable:
        raise ErasureError(409, "Candidate is being processed. Retry erasure after the run finishes.") from None
    cand = cur.fetchone()
    if not cand:
        raise ErasureError(404, "candidate not found")
    if cand["erased_at"]:
        raise ErasureError(409, "candidate already erased")
    if confirm_name is not None and confirm_name.strip().lower() != cand["display_name"].strip().lower():
        raise ErasureError(400, "typed name does not match")
    cur.execute("SELECT * FROM cv_documents WHERE candidate_id=%s ORDER BY id", (cid,))
    docs = cur.fetchall()
    ids = [d["id"] for d in docs]
    cur.execute("SELECT cv_id, line_id, raw_text, masked_text FROM cv_lines WHERE cv_id = ANY(%s) ORDER BY cv_id, page, n", (ids,))
    lines: dict[int, list[dict]] = {}
    for r in cur.fetchall():
        lines.setdefault(r["cv_id"], []).append({"id": r["line_id"], "raw": r["raw_text"], "masked": r["masked_text"]})
    digest = record_hash(cand, docs, lines)
    cur.execute("SELECT nextval('erasure_receipt_seq') AS n")
    receipt = f"ER-{cur.fetchone()['n']:04d}"
    ref = f"cand-{cid}"
    tomb = f"Erased ({receipt})"
    _drop_cache(cur, tenant, engine, docs, lines)
    files.erase(cur, [d["raw_sha256"] for d in docs])  # the original PDF goes too: erasure that leaves the file behind is not erasure
    _drop_typed_text(cur, tenant, docs)
    cur.execute("DELETE FROM cv_lines WHERE cv_id = ANY(%s)", (ids,))
    for d in docs:
        ex = d["extraction"] or {}
        flags = list(d["flags"])
        if "erased" not in flags:
            flags.append("erased")
        pm = d["parsed_meta"] or {}
        cur.execute(
            "UPDATE cv_documents SET display_name=%s, filename='erased', raw_sha256='erased', flags=%s, extraction=%s, parsed_meta=%s WHERE id=%s",
            (tomb, J(flags), J({"screened_by": ex.get("screened_by"), "erased": True}), J({"erased": True, "pages": pm.get("pages", 1)}), d["id"]))
    cur.execute("SELECT cv_id, job_id, detail FROM scores WHERE cv_id = ANY(%s)", (ids,))
    for s in cur.fetchall():
        det = s["detail"] or {}
        for part in det.get("parts", []):
            for e in part.get("evidence", []) or []:
                if isinstance(e, dict):
                    e["quote"] = "[erased]"
        cur.execute("UPDATE scores SET detail=%s, reason=%s WHERE cv_id=%s AND job_id=%s", (J(det), REMOVED_TEXT, s["cv_id"], s["job_id"]))
    cur.execute("UPDATE second_pass SET reasons='[]'::jsonb, findings='[]'::jsonb WHERE cv_id = ANY(%s)", (ids,))  # the model's words about this person
    cur.execute("UPDATE run_items SET filename='erased' WHERE cv_id = ANY(%s)", (ids,))
    cur.execute("UPDATE candidates SET display_name=%s, dedupe_hash=%s, erased_at=now() WHERE id=%s", (tomb, f"erased:{receipt}", cid))
    cur.execute("INSERT INTO erasure_receipts(receipt, candidate_ref, erased_by, record_sha256, n_docs) VALUES (%s,%s,%s,%s,%s) RETURNING erased_at",
                (receipt, ref, role, digest, len(docs)))
    at = cur.fetchone()["erased_at"]
    emit(cur, "candidate.erased", {"ref": ref, "receipt": receipt, "n_docs": len(docs), "sha256": digest}, actor=role)
    return {"receipt": receipt, "candidate_ref": ref, "erased_at": at.isoformat(), "erased_by": role, "record_sha256": digest, "n_docs": len(docs)}


def _drop_typed_text(cur, tenant, docs) -> None:
    """Words people typed about this person go too (they can hold a name): band-change reasons, integrity notes, reviewers'
    reasons on the person's guest ref, the feed's file name, and the reason/note props of the person's events. The decision itself
    (band, action, cleared/confirmed) stays, so the trail is still complete."""
    from ats_core.guest import job_refs
    from ats_core.telemetry.events import FREE_TEXT

    ids = [d["id"] for d in docs]
    if not ids:
        return
    cur.execute("UPDATE shortlist_items SET rationale=NULL WHERE cv_id = ANY(%s)", (ids,))
    cur.execute("UPDATE overrides SET reason=%s WHERE cv_id = ANY(%s) AND reason IS NOT NULL", (REMOVED_TEXT, ids))
    cur.execute("UPDATE integrity_reviews SET note=NULL WHERE cv_id = ANY(%s)", (ids,))
    for d in docs:
        cur.execute("UPDATE intake_items SET filename='erased' WHERE job_id=%s AND filename=%s", (d["job_id"], d["filename"]))
        ref = job_refs(cur, tenant, d["job_id"]).get(d["id"])
        if ref:
            cur.execute("UPDATE guest_answers a SET reason=NULL FROM guest_links l, shortlist_items i WHERE a.link_id=l.id"
                        " AND i.shortlist_id=l.shortlist_id AND i.cv_id=%s AND a.ref=%s AND a.reason IS NOT NULL", (d["id"], ref))
    keys = sorted({k for ks in FREE_TEXT.values() for k in ks})
    cur.execute("UPDATE events SET props = props - %s::text[] WHERE cv_id = ANY(%s) AND name = ANY(%s)", (keys, ids, list(FREE_TEXT)))


def _drop_cache(cur, tenant, engine, docs, lines) -> None:
    """The AI cache holds facts read from the masked text: remove the entries this person's documents created."""
    from ats_core.engine import criteria_of
    from ats_core.pipeline import MaskedDoc, assess_key
    from ats_core.pipeline.parse import Line

    ids = [d["id"] for d in docs]
    cur.execute("DELETE FROM cv_assessment_cache WHERE cv_id = ANY(%s) RETURNING cache_key", (ids,))
    keys = [r["cache_key"] for r in cur.fetchall()]
    for d in docs:
        cur.execute("SELECT criteria FROM jobs WHERE id=%s", (d["job_id"],))
        j = cur.fetchone()
        if not j:
            continue
        pm = d["parsed_meta"] or {}
        ml = [Line(id=x["id"], page=1, n=i, text=x["masked"]) for i, x in enumerate(lines.get(d["id"], []))]
        md = MaskedDoc(lines=ml, counts={}, needs_ocr=False, pages=pm.get("pages", 1))
        keys.append(assess_key(md, criteria_of(j["criteria"]), tenant.model, tenant.prompt))
        sp = tenant.second_pass
        keys.append(assess_key(md, criteria_of(j["criteria"]), sp["model"], sp["prompt"]))  # the second check's cached reply too
    if keys:
        cur.execute("DELETE FROM extraction_cache WHERE key = ANY(%s)", (keys,))


def receipts(cur) -> list[dict]:
    cur.execute("SELECT * FROM erasure_receipts ORDER BY id DESC LIMIT 100")
    return [{"receipt": r["receipt"], "candidate_ref": r["candidate_ref"], "erased_at": r["erased_at"].isoformat(), "erased_by": r["erased_by"],
             "record_sha256": r["record_sha256"], "n_docs": r["n_docs"]} for r in cur.fetchall()]
