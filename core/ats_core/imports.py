"""Imports: a job from the tenant's job source (HCM requisitions, ERP demands) and CVs in bulk from external sources.

Registered from app.py with one line. Core stays client-neutral: the source's name comes from the adapter and the tenant yaml."""
from __future__ import annotations

import asyncio
import io
import zipfile
from pathlib import PurePosixPath
from types import SimpleNamespace

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from ats_core import security
from ats_core.config import Tenant, automated_ai
from ats_core.pipeline.extract import NoAutomatedAI
from ats_core.pipeline.parse import screen
from ats_core.telemetry import emit

FIELDS = ("ref", "title", "unit", "headcount", "budget", "opened_at", "start_date", "hiring_manager")


def source_name(tenant: Tenant, port) -> str | None:
    if port is None:
        return None
    return ((tenant.get("job_source") or {}).get("name")) or getattr(port, "name", None) or "Job source"


class AlreadyImported(Exception):
    """The ref already made a job: the route answers 409 with a flat body {detail, job_id, ref}."""

    def __init__(self, job_id: str, ref: str):
        super().__init__("already imported")
        self.body = {"detail": "already imported", "job_id": job_id, "ref": ref}


def claim_ref(cur, ports, ref) -> str | None:
    """POST /api/jobs with `source_ref`: the ref must exist in the source and not be imported yet (409 names the job). Lock per ref."""
    if ref is None:
        return None
    if not isinstance(ref, str) or not ref.strip() or len(ref) > 64:
        raise HTTPException(400, "source_ref must be a short string")
    if ports.job_source is None:
        raise HTTPException(400, "no job source configured")
    ref = ref.strip()
    if ports.job_source.get(ref) is None:
        raise HTTPException(404, "no such open item in the job source")
    cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"jobsrc:{ref}",))
    cur.execute("SELECT id FROM jobs WHERE source_ref=%s", (ref,))
    r = cur.fetchone()
    if r:
        raise AlreadyImported(r["id"], ref)
    return ref


def mark_imported(cur, tenant, ports, job_id: str, ref: str | None, role: str) -> None:
    if not ref:
        return
    cur.execute("UPDATE jobs SET source_ref=%s WHERE id=%s", (ref, job_id))
    emit(cur, "job.imported", {"job_id": job_id, "ref": ref, "source": source_name(tenant, ports.job_source)}, actor=role)


def register(app: FastAPI, tenant: Tenant, **h) -> None:
    """h: need, writer, limited, job_or_404, launch, meta (closures of create_app)."""
    h = SimpleNamespace(**h)
    src_limit = security.RateLimit(10, 600)

    def ports(request: Request):
        return request.app.state.ports

    def imported(cur) -> dict[str, str]:
        cur.execute("SELECT source_ref, id FROM jobs WHERE source_ref IS NOT NULL")
        return {r["source_ref"]: r["id"] for r in cur.fetchall()}

    # ---- part A: a job from the job source -------------------------------------------------
    @app.get("/api/job-source")
    def job_source_list(request: Request, role: str = Depends(h.need())):
        p = ports(request).job_source
        if p is None:
            raise HTTPException(404, "no job source configured")
        with request.app.state.db.tx(role) as cur:
            done = imported(cur)
        items = [{k: i.get(k) for k in FIELDS} | {"imported_job_id": done.get(i["ref"])} for i in p.list_open()]
        return {"name": source_name(tenant, p), "items": items}

    @app.get("/api/job-source/{ref}")
    def job_source_item(ref: str, request: Request, role: str = Depends(h.writer)):
        h.limited(src_limit, request)
        p = ports(request).job_source
        if p is None:
            raise HTTPException(404, "no job source configured")
        i = p.get(ref)
        if i is None:
            raise HTTPException(404, "no such open item in the job source")
        with request.app.state.db.tx(role) as cur:
            done = imported(cur)
        return {k: i.get(k) for k in FIELDS} | {"text": i.get("text") or "", "imported_job_id": done.get(ref),
                                                 "name": source_name(tenant, p)}

    # ---- part B: CVs in bulk (sources, import, batches) -------------------------------------
    register_cv(app, tenant, h)


def lock_source(cur, job_id, key):
    cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"intake:{job_id}:{key}",))


def claim_batch(s, job, role, key, label, items, seed_meta, base, *, board_pull=False, limit=None):
    """Recheck after fetching. The claims, ordered receipts, run and event commit together."""
    job_id = job["id"]
    with s.db.tx(role) as cur:
        lock_source(cur, job_id, key)
        cur.execute("SELECT item_key FROM intake_items WHERE job_id=%s AND source=%s", (job_id, key))
        seen = {r["item_key"] for r in cur.fetchall()}
        already = len(seen)
        got = []
        for i in items:
            if i["key"] not in seen:
                got.append(i)
                seen.add(i["key"])
                if len(got) == limit:
                    break
        if not got:
            return None, 0, already
        rid, ids = s.engine.insert_run(cur, job_id, [i["file"] for i in got], key)
        files = []
        for item_id, i in zip(ids, got, strict=True):
            source_label = i.get("source_label") or label
            cur.execute("INSERT INTO intake_items(job_id,source,item_key,filename,source_label,received_at,run_id,run_item_id)"
                        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                        (job_id, key, i["key"], i["file"], source_label, i.get("received_at"), rid, item_id))
            files.append((i["file"], i["data"], {**(seed_meta.get(i["file"]) or {}), **base,
                          "source": "job_board" if key == "jobboard" else key,
                          "source_label": source_label, "received_at": i.get("received_at"),
                          **({"display_name": i["display_name"]} if i.get("display_name") else {})}))
        props = {"job_id": job_id, "run_id": rid}
        if board_pull:
            emit(cur, "intake.pulled", {**props, "received": len(got), "already_ingested": already,
                                         "source_label": label}, actor=role)
        else:
            emit(cur, "cvs.imported", {**props, "n": len(got), "source": label}, actor=role)
    ai = None if automated_ai() else NoAutomatedAI()
    task = asyncio.create_task(s.engine.run_async(rid, job, files, ai))
    s.tasks.add(task)
    task.add_done_callback(s.tasks.discard)
    return rid, len(got), already


def register_cv(app: FastAPI, tenant: Tenant, h) -> None:
    """Part B routes: GET /api/jobs/{id}/import-sources, POST /api/jobs/{id}/import, GET /api/jobs/{id}/batches."""
    imp_limit = security.RateLimit(10, 600)

    def sources(ports) -> list[tuple[str, object, str]]:
        """(key, port, label) of every external CV source: the job-board feed (when `intake.enabled`), then the CvSourcePort adapters."""
        out = []
        if tenant.intake["enabled"] and ports.intake is not None:
            out.append(("jobboard", ports.intake, tenant.intake["source_label"] or getattr(ports.intake, "label", "Job board")))
        return out + [(p.key, p, p.label) for p in ports.cv_sources]  # each loaded CvSourcePort adapter is its own switch

    def seen_keys(cur, job_id: str) -> dict[tuple[str, str], object]:
        cur.execute("SELECT source, item_key, ingested_at FROM intake_items WHERE job_id=%s", (job_id,))
        return {(r["source"], r["item_key"]): r["ingested_at"] for r in cur.fetchall()}

    @app.get("/api/jobs/{job_id}/import-sources")
    def import_sources(job_id: str, request: Request, role: str = Depends(h.need())):
        s = request.app.state
        with s.db.tx(role) as cur:
            h.job_or_404(cur, job_id)
            seen = seen_keys(cur, job_id)
            cur.execute("SELECT max(r.created_at) AS at FROM runs r WHERE r.job_id=%s AND r.kind='upload' AND coalesce(r.source,'upload')='upload'"
                        " AND NOT EXISTS (SELECT 1 FROM intake_items i WHERE i.run_id=r.id)", (job_id,))
            up = cur.fetchone()["at"]
        out = [{"key": "upload", "label": "Upload", "waiting": None, "last_pull_at": up.isoformat() if up else None}]
        for key, port, label in sources(s.ports):
            keys = {i["key"] for i in port.items(job_id)}
            took = [seen[key, k] for k in keys if (key, k) in seen]
            out.append({"key": key, "label": label, "waiting": len(keys) - len(took),
                        "last_pull_at": max(took).isoformat() if took else None})
        return out

    @app.post("/api/jobs/{job_id}/import", status_code=202)
    async def import_cvs(job_id: str, request: Request, role: str = Depends(h.need(*tenant.intake["pull_roles"]))):
        """Take the waiting CVs of one external source into this job as one batch (a normal run with runs.source set). Same spend
        rules as the job-board pull: with ATS_AUTOMATED_AI=off only recorded replies or keyword rules; the tenant cap still applies."""
        h.limited(imp_limit, request)
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(400, "bad json") from None
        if not isinstance(body, dict):
            raise HTTPException(400, "body must be an object")
        s = request.app.state
        by_key = {k: (p, label) for k, p, label in sources(s.ports)}
        key = body.get("source")
        if not isinstance(key, str) or key not in by_key:
            raise HTTPException(404, f"unknown source; one of: {', '.join(by_key) or 'none'}")
        cap = max_files(tenant)
        lim = body.get("limit")
        if lim is not None and (not isinstance(lim, int) or isinstance(lim, bool) or not 1 <= lim <= cap):
            raise HTTPException(400, f"limit must be 1 to {cap}")
        port, label = by_key[key]
        with s.db.tx(role) as cur:
            j = h.job_or_404(cur, job_id)
            seen = frozenset(k for src, k in seen_keys(cur, job_id) if src == key)
        try:
            items = await asyncio.to_thread(port.fetch_new, job_id, seen)
        except (ConnectionError, TimeoutError):
            raise HTTPException(503, "CV source unavailable. Try again.") from None
        items = [i for i in items if i["key"] not in seen]
        if not items:
            return JSONResponse({"batch_id": None, "n": 0, "source": key}, status_code=200)
        seed_meta = await h.meta(s)
        base = port.meta() if hasattr(port, "meta") else {"source_type": "external_direct"}
        rid, n, _ = claim_batch(s, j, role, key, label, items, seed_meta, base, limit=lim or cap)
        return JSONResponse({"batch_id": rid, "n": n, "source": key}, status_code=202 if rid else 200)

    @app.get("/api/jobs/{job_id}/batches")
    def batches(job_id: str, request: Request, role: str = Depends(h.need())):
        """The last 10 CV batches of the job, read from runs, run_items and cv_documents (no second ledger)."""
        s = request.app.state
        labels = {k: label for k, _p, label in sources(s.ports)} | {"upload": "Upload"}
        with s.db.tx(role) as cur:
            h.job_or_404(cur, job_id)
            cur.execute(
                "SELECT r.id, r.status, r.created_at, r.finished_at, r.total, r.done, r.cost_usd,"
                " coalesce(r.source, CASE WHEN EXISTS (SELECT 1 FROM intake_items i WHERE i.run_id=r.id) THEN 'jobboard' ELSE 'upload' END) AS source,"
                " (SELECT count(*) FROM run_items x WHERE x.run_id=r.id AND x.stage='scored' AND x.ingest<>'needs_ocr') AS scored,"
                " (SELECT count(*) FROM run_items x WHERE x.run_id=r.id AND x.stage='failed') AS failed,"
                " (SELECT count(*) FROM cv_documents d WHERE d.run_id=r.id AND (d.flags ? 'duplicate' OR d.flags ? 'possible_duplicate')) AS duplicates,"
                " (SELECT count(*) FROM run_items x WHERE x.run_id=r.id AND x.stage='scored' AND x.ingest='needs_ocr') AS no_text,"
                " (SELECT count(*) FROM cv_documents d WHERE d.run_id=r.id AND (d.parsed_meta->>'integrity_status'='flagged'"
                "   OR d.flags ? 'prompt_injection')) AS flagged,"
                " (SELECT count(*) FROM ai_calls a WHERE a.run_id=r.id AND a.fallback_reason IS NOT NULL) AS keyword"
                " FROM runs r WHERE r.job_id=%s AND r.kind='upload' ORDER BY r.id DESC LIMIT 10", (job_id,))
            rows = cur.fetchall()
        return [{"id": r["id"], "source": r["source"], "label": labels.get(r["source"], r["source"]), "status": r["status"],
                 "started_at": r["created_at"].isoformat(), "finished_at": r["finished_at"].isoformat() if r["finished_at"] else None,
                 "total": r["total"], "done": r["done"], "scored": r["scored"], "duplicates": r["duplicates"], "no_text": r["no_text"],
                 "flagged": r["flagged"], "failed": r["failed"], "keyword": r["keyword"], "cost_usd": float(r["cost_usd"])} for r in rows]


# ---- bulk upload: several files and .zip archives in one request ---------------------------------
CV_EXT = (".pdf", ".docx", ".txt", ".md")
ARCHIVE_EXT = (".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz")


def max_files(tenant: Tenant) -> int:
    return int((tenant.get("intake") or {}).get("max_files") or 200)


def max_total_bytes(tenant: Tenant) -> int:
    return int(float((tenant.get("intake") or {}).get("max_total_mb") or 50) * 1024 * 1024)


def unzip_cvs(name: str, data: bytes, room_files: int, room_bytes: int, cap: int = 200) -> tuple[list[tuple[str, bytes]], list[dict]] | None:
    """The CVs inside one .zip, or None when it is not a readable zip (then it goes on as one file and the pipeline names why).
    Strict: no nested archives, no path tricks, only CV file types, never more files or bytes than the room left (sizes are read,
    not trusted from the header)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        infos = zf.infolist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return None
    got, skipped = [], []
    for info in infos:
        if info.is_dir():
            continue
        member = info.filename
        base = PurePosixPath(member.replace("\\", "/")).name
        low = base.lower()
        if member.startswith(("/", "\\")) or ".." in PurePosixPath(member.replace("\\", "/")).parts or ":" in member:
            skipped.append({"file": f"{name}/{member}"[:200], "reason": "unsafe path in the archive"})
            continue
        if low.endswith(ARCHIVE_EXT):
            skipped.append({"file": f"{name}/{member}"[:200], "reason": "archive inside an archive"})
            continue
        if not low.endswith(CV_EXT) or low.startswith(("._", "~$")):
            skipped.append({"file": f"{name}/{member}"[:200], "reason": "not a CV file type (pdf, docx, txt)"})
            continue
        if len(got) >= room_files:
            raise HTTPException(413, f"too many files: at most {cap} per batch")
        if info.file_size > room_bytes:
            raise HTTPException(413, "the files are too large together")
        try:
            with zf.open(info) as fh:
                blob = fh.read(room_bytes + 1)
        except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):  # encrypted or broken member
            skipped.append({"file": f"{name}/{member}"[:200], "reason": "could not be unpacked"})
            continue
        if len(blob) > room_bytes:
            raise HTTPException(413, "the files are too large together")
        room_bytes -= len(blob)
        got.append((base, blob))
    return got, skipped


async def unpack(ups, tenant: Tenant) -> tuple[list[tuple[str, bytes]], list[dict]]:
    """Uploaded files -> (name, bytes) list, .zip archives opened. 413 past `intake.max_files` or `intake.max_total_mb`."""
    room_files, room_bytes = max_files(tenant), max_total_bytes(tenant)
    files, skipped = [], []
    for u in ups:
        data = await u.read(room_bytes + 1)
        if len(data) > room_bytes:
            raise HTTPException(413, "the files are too large together")
        name = PurePosixPath((u.filename or "file").replace("\\", "/")).name or "file"
        opened = unzip_cvs(name, data, room_files - len(files), room_bytes, room_files) if name.lower().endswith(".zip") else None
        if opened is None:
            if len(files) >= room_files:
                raise HTTPException(413, f"too many files: at most {room_files} per batch")
            files.append((name, data))
            room_bytes -= len(data)
            continue
        got, skip = opened
        files += got
        skipped += skip
        room_bytes -= sum(len(b) for _n, b in got)
    return await asyncio.to_thread(screened, files, skipped)


def screened(files: list[tuple[str, bytes]], skipped: list[dict]) -> tuple[list[tuple[str, bytes]], list[dict]]:
    """M4 upload gate (pipeline.parse.screen): a text file that is not a CV, a file that is not what its name says, or one past an
    unpack or time cap goes on the skipped list with its reason, never into a run. Everything else goes on as before."""
    keep = []
    for name, data in files:
        why = screen(name, data)
        if why:
            skipped.append({"file": name[:200], "reason": why})
        else:
            keep.append((name, data))
    return keep, skipped


def none_left(skipped: list[dict]):
    """Every file was skipped (an archive held no CV): 400 with each file's reason."""
    raise HTTPException(400, {"detail": "no CV files in this upload", "skipped": skipped})
