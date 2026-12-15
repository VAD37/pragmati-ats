"""Original CV files (ux2-file): keep the bytes at ingest, serve them to internal roles who may see the candidate.

Bytes live in `cv_files`, keyed by the SHA-256 already on `cv_documents` (db/migrations/119_cv_files.sql), so a pool copy
between jobs points at the same row. Reads go through a document the caller can see (RLS: job tier, pod). The file is
untrusted content served from the app's origin: `Content-Security-Policy: sandbox`, `nosniff`, `no-store`.
Opening it is an auditable act: one `cv.file_opened` event (role, cv id; no file name).
"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Request, Response

from ats_core import security
from ats_core.pipeline.parse import MAX_BYTES
from ats_core.telemetry import emit

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def sniff_mime(filename: str, data: bytes) -> str:
    """Type from the bytes first (a renamed file is not trusted), then the extension for text and docx."""
    head = data[:16]
    name = (filename or "").lower()
    if data[:1024].lstrip().startswith(b"%PDF"):
        return "application/pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith(b"PK\x03\x04") and name.endswith(".docx"):
        return DOCX
    if name.endswith((".txt", ".md")) and b"\x00" not in data[:4096]:
        return "text/plain; charset=utf-8"
    return "application/octet-stream"


def store(cur, sha: str, filename: str, data: bytes) -> bool:
    """Keep the original bytes (after the cv_documents row exists in this transaction: the policy reads through it). Over the cap: not kept."""
    if len(data) > MAX_BYTES:
        return False
    cur.execute("INSERT INTO cv_files(raw_sha256, mime, size, bytes) VALUES (%s,%s,%s,%s) ON CONFLICT (raw_sha256) DO NOTHING",
                (sha, sniff_mime(filename, data), len(data), data))
    return True


def forget(cur, cv_ids: list[int]) -> int:
    """Before these documents are deleted (intake reset): drop their bytes unless another visible document still uses them."""
    if not cv_ids:
        return 0
    cur.execute("DELETE FROM cv_files f WHERE f.raw_sha256 IN (SELECT raw_sha256 FROM cv_documents WHERE id = ANY(%s))"
                " AND NOT EXISTS (SELECT 1 FROM cv_documents o WHERE o.raw_sha256 = f.raw_sha256 AND NOT (o.id = ANY(%s)))", (cv_ids, cv_ids))
    return cur.rowcount


def erase(cur, shas: list[str]) -> int:
    """Right to erasure: the original file goes with the text (call before the document's hash is overwritten)."""
    shas = [s for s in shas if s and s != "erased"]
    if not shas:
        return 0
    cur.execute("DELETE FROM cv_files WHERE raw_sha256 = ANY(%s)", (shas,))
    return cur.rowcount


def info(cur, doc: dict, allowed: bool) -> dict:
    """The evidence payload's `file` block. Roles that may not open the file see only `available: false`."""
    if not allowed or not doc.get("raw_sha256") or doc["raw_sha256"] == "erased":
        return {"available": False}
    cur.execute("SELECT mime, size FROM cv_files WHERE raw_sha256=%s", (doc["raw_sha256"],))
    r = cur.fetchone()
    if not r:
        return {"available": False}
    return {"available": True, "mime": r["mime"], "size": r["size"], "name": doc["filename"]}


def roles(tenant) -> tuple:
    """Internal roles of this deployment (config key `permissions.cv_file`, default every tenant role). Never `viewer`, never a guest."""
    return tuple(r for r in tenant.permission("cv_file", tuple(tenant.roles)) if r != "viewer")


def disposition(filename: str) -> str:
    ascii_name = "".join(ch if 32 <= ord(ch) < 127 and ch not in '"\\;' else "_" for ch in (filename or "cv"))
    return f"inline; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename or 'cv', safe='')}"


def mount(app: FastAPI, tenant, need) -> None:
    allowed = roles(tenant)
    opened = security.RateLimit(60, 60)  # M3: past 60 opens a minute per IP the file is still served, but no more events are written

    @app.get("/api/cvs/{cv_id}/file")
    def cv_file(cv_id: int, request: Request, role: str = Depends(need(*allowed))):
        with request.app.state.db.tx(role) as cur:
            cur.execute("SELECT id, job_id, filename, raw_sha256 FROM cv_documents WHERE id=%s", (cv_id,))
            d = cur.fetchone()  # RLS: another pod's or a restricted tier's document is simply not there
            if not d:
                raise HTTPException(404, "cv not found")
            cur.execute("SELECT mime, size, bytes FROM cv_files WHERE raw_sha256=%s", (d["raw_sha256"],))
            f = cur.fetchone()
            if not f:
                raise HTTPException(404, "no original file stored for this CV")
            if opened.allow(security.client_ip(request)):
                emit(cur, "cv.file_opened", {"cv_id": cv_id, "job_id": d["job_id"], "mime": f["mime"].split(";")[0]}, actor=role)
        return Response(content=bytes(f["bytes"]), media_type=f["mime"], headers={
            "Content-Disposition": disposition(d["filename"]),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "sandbox",
            "Referrer-Policy": "no-referrer",
        })
