"""Ingestion engine: parse -> mask -> injection scan -> extract (DB cache) -> score -> persist -> events."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from datetime import UTC, datetime, timedelta

from ats_core.cache import DbCache
from ats_core.config import Tenant
from ats_core.db import DB, J, set_setting, setting
from ats_core.pipeline import (  # noqa: F401  (contract signatures)
    Assessment,
    Criteria,
    Line,
    PipelineCtx,
    assess,
    assess_key,
    mask,
    parse_file,
    scan_injection,
    score,
)
from ats_core.pipeline.mask import find_names
from ats_core.serial import build, to_dict
from ats_core.telemetry import emit

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
CONCURRENCY = 4
QUOTA_NOTE_S = 600  # same window as the provider-limit circuit breaker in pipeline/extract.py
log = logging.getLogger(__name__)


def nonul(x):
    """Postgres text and jsonb reject NUL; some PDFs carry them in text or metadata. Strip, never fail the CV."""
    if isinstance(x, str):
        return x.replace("\x00", "")
    if isinstance(x, dict):
        return {nonul(k): nonul(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [nonul(v) for v in x]
    return x


def guess_name(doc, filename: str) -> str:
    for ln in doc.lines[:8]:
        if getattr(ln, "zone", "") in ("header", "footer"):
            continue
        t = ln.text.strip()
        if 2 <= len(t.split()) <= 5 and len(t) <= 48 and not re.search(r"[\d@:/]", t):
            return t
    stem = re.sub(r"\.[A-Za-z0-9]+$", "", filename)
    return re.sub(r"[_-]+", " ", stem).strip().title() or "Unknown"


def dedupe_hash(doc, name: str) -> str:
    text = "\n".join(ln.text for ln in doc.lines)
    m = EMAIL.search(text)
    if m:
        key = "email:" + m.group(0).lower()
    else:
        p = PHONE.search(text)
        digits = re.sub(r"\D", "", p.group(0)) if p else ""
        key = ("phone:" + digits[-9:]) if len(digits) >= 9 else "name:" + re.sub(r"\s+", " ", name.lower())
    return hashlib.sha256(key.encode()).hexdigest()


def load_extraction(d: dict):
    from ats_core.pipeline import Fact

    facts = [build(Fact, f) for f in d.get("facts", [])]
    return build(Assessment, d, facts=facts)


def criteria_of(d: dict):
    return build(Criteria, d)


class Engine:
    def __init__(self, tenant: Tenant, db: DB, ai=None, ai_mode: str = "mock"):
        self.tenant, self.db, self.ai, self.ai_mode = tenant, db, ai, ai_mode
        self.cache = DbCache(db)
        self._sem: asyncio.Semaphore | None = None

    # ---- controls -------------------------------------------------------------------------
    def spent(self, cur) -> float:
        cur.execute("SELECT COALESCE(SUM(cost_usd),0) AS s FROM ai_calls")
        return float(cur.fetchone()["s"])

    def make_ctx(self) -> PipelineCtx:
        with self.db.tx() as cur:
            ai_on = bool(setting(cur, "ai_on", True))
            fault = setting(cur, "fault")
            spent = self.spent(cur)
            held = spent >= self.tenant.budget_usd
            if held and not setting(cur, "budget_held", False):
                set_setting(cur, "budget_held", True)
                emit(cur, "budget.held", {"spent_usd": spent, "cap_usd": self.tenant.budget_usd})
                emit(cur, "guardrail.shown", {"kind": "budget", "folded": True})
        return PipelineCtx(ai=self.ai, ai_enabled=ai_on and not held, fault=fault or None,
                           cache=self.cache, model=self.tenant.model)

    def extraction_key(self, filename: str, data: bytes, criteria: dict) -> str:
        """The assessment-cache key this file gets for this job on ingest (same parse and mask path as ingest_cv)."""
        doc = parse_file(filename, data)
        for ln in doc.lines:
            ln.text = nonul(ln.text)
        return assess_key(mask(doc, [guess_name(doc, filename)], list(self.tenant.employer_aliases)), criteria_of(criteria), self.tenant.model)

    # ---- one CV ---------------------------------------------------------------------------
    @staticmethod
    def display_name(doc, meta: dict, n: int) -> str:
        """Seed name, else the name the masker detects in the text, else a numbered placeholder. Never the file name."""
        if meta.get("display_name"):
            return meta["display_name"]
        if doc.needs_ocr and not doc.lines:
            return f"Unread scan {n}"
        found = find_names(doc.lines)
        return found[0] if found else f"Candidate {n}"

    def ingest_cv(self, job: dict, filename: str, data: bytes, run_id: int | None = None, meta: dict | None = None) -> int:
        meta = meta or {}
        doc = parse_file(filename, data)
        for ln in doc.lines:
            ln.text = nonul(ln.text)
        doc.meta, doc.hidden_spans = nonul(doc.meta), nonul(doc.hidden_spans)
        self._stage(run_id, filename, "parsed")
        name = guess_name(doc, filename)
        masked = mask(doc, [name], list(self.tenant.employer_aliases))
        self._stage(run_id, filename, "redacted")
        inj = scan_injection(doc)
        ctx = self.make_ctx()
        t0 = time.time()
        crit = criteria_of(job["criteria"])
        ex = assess(masked, crit, ctx)
        latency = getattr(ex, "latency_ms", 0) or int((time.time() - t0) * 1000)
        sc = score(ex, crit, masked.lines)
        flags = []
        if inj:
            flags.append("prompt_injection")
        if doc.needs_ocr:
            flags.append("needs_ocr")
        partial = ex.fallback_reason == "low_confidence" or (not doc.needs_ocr and len(doc.lines) < 3)
        ingest = "needs_ocr" if doc.needs_ocr else ("partial" if partial else "complete")
        sha = hashlib.sha256(data).hexdigest()
        src = meta.get("source_type") or "external_direct"
        agency = meta.get("agency")
        raw_lines = {ln.id: ln for ln in doc.lines}
        counts = dict(getattr(masked, "counts", {}) or {})
        base = {"job_id": job["id"], "run_id": run_id}
        with self.db.tx() as cur:
            cur.execute("SELECT id, display_name, source_type, agency, agency_ownership_expires_at FROM candidates WHERE dedupe_hash=%s", (dedupe_hash(doc, name),))
            cand = cur.fetchone()
            if cand is not None:
                name = cand["display_name"]
            else:
                cur.execute("SELECT count(*) AS n FROM candidates")
                name = self.display_name(doc, meta, cur.fetchone()["n"] + 1)
            now = datetime.now(UTC)
            if cand is None:
                exp = now + timedelta(days=self.tenant.agency_ownership_days) if src == "external_agency" and self.tenant.agency_ownership_days else None
                cur.execute(
                    "INSERT INTO candidates(dedupe_hash, display_name, source_type, agency, agency_ownership_expires_at, bench_rolloff_date)"
                    " VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                    (dedupe_hash(doc, name), name, src, agency, exp, meta.get("bench_rolloff_date")),
                )
                cid = cur.fetchone()["id"]
            else:
                cid = cand["id"]
                owned = cand["agency_ownership_expires_at"] and cand["agency_ownership_expires_at"] > now
                if (owned and (src != cand["source_type"] or agency != cand["agency"])) or (
                    src == "external_agency" and cand["source_type"] == "external_agency" and agency != cand["agency"]
                ):
                    flags.append("duplicate")
            cur.execute(
                "INSERT INTO cv_documents(job_id, candidate_id, filename, raw_sha256, display_name, source_type, agency, ingest, flags,"
                " extraction, parsed_meta, pii_counts, run_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (job["id"], cid, filename, sha, name, src, agency, ingest, J(flags), J(to_dict(ex)),
                 J({"pages": doc.pages, "needs_ocr": doc.needs_ocr, "hidden_spans": doc.hidden_spans, "meta": doc.meta, "names": list(masked.names)}),
                 J(counts), run_id),
            )
            cv_id = cur.fetchone()["id"]
            for ml in masked.lines:
                rl = raw_lines.get(ml.id)
                cur.execute(
                    "INSERT INTO cv_lines(cv_id, line_id, page, n, zone, raw_text, masked_text) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (cv_id, ml.id, ml.page, ml.n, getattr(rl, "zone", "") or "", rl.text if rl else "", ml.text),
                )
            cur.execute(
                "INSERT INTO scores(cv_id, job_id, score, band, bucket, reason, rule_version, detail, screened_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (cv_id, job["id"], sc.score, sc.band, sc.bucket, sc.reason, sc.rule_version, J(to_dict(sc)), sc.screened_by),
            )
            cur.execute(
                "INSERT INTO ai_calls(run_id, job_id, cv_id, model, tokens_in, tokens_out, cost_usd, cache_hit, latency_ms, screened_by, fallback_reason)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (run_id, job["id"], cv_id, ex.model, ex.tokens_in, ex.tokens_out, 0 if ex.cache_hit else ex.cost_usd,
                 ex.cache_hit, latency, ex.screened_by, ex.fallback_reason),
            )
            emit(cur, "file.triaged", {**base, "cv_id": cv_id, "pages": doc.pages, "ingest": ingest})
            if sum(counts.values()) > 0:
                emit(cur, "pii.masked", {**base, "cv_id": cv_id, "counts": counts})
                emit(cur, "guardrail.shown", {**base, "kind": "pii", "cv_id": cv_id, "folded": True})
            if inj:
                emit(cur, "cv.instruction_flagged", {**base, "cv_id": cv_id, "n": len(inj), "line_id": getattr(inj[0], "line_id", None)})
                emit(cur, "guardrail.shown", {**base, "kind": "injection", "cv_id": cv_id, "folded": True})
            if ex.screened_by == "ai" and not ex.cache_hit:
                emit(cur, "ai.call", {**base, "cv_id": cv_id, "model": ex.model, "tokens_in": ex.tokens_in, "tokens_out": ex.tokens_out,
                                      "cost_usd": ex.cost_usd, "latency_ms": latency, "screened_by": ex.screened_by})
            if ex.cache_hit:
                emit(cur, "extraction.cached", {**base, "cv_id": cv_id, "cost_usd": 0, "cached": True, "model": ex.model})
            if ex.fallback_reason:
                emit(cur, "ai.fallback", {**base, "cv_id": cv_id, "reason": ex.fallback_reason, "cost_usd": 0})
                if ex.fallback_reason == "ai_quota" and time.time() - float(setting(cur, "quota_noted_at", 0) or 0) > QUOTA_NOTE_S:
                    set_setting(cur, "quota_noted_at", time.time())  # one Inspector event per circuit-breaker window, not one per CV
                    emit(cur, "ai.quota", {**base, "cost_usd": 0})
                    log.error("AI provider usage limit reached: scoring by keyword rules until it clears")
        return cv_id

    # ---- runs -----------------------------------------------------------------------------
    def create_run(self, job_id: str, names: list[str], role: str = "admin", emit_upload: bool = True) -> int:
        with self.db.tx(role) as cur:
            cur.execute("INSERT INTO runs(job_id, status, total) VALUES (%s,'queued',%s) RETURNING id", (job_id, len(names)))
            rid = cur.fetchone()["id"]
            for n in names:
                cur.execute("INSERT INTO run_items(run_id, filename) VALUES (%s,%s)", (rid, n))
            if emit_upload:
                emit(cur, "cvs.uploaded", {"job_id": job_id, "run_id": rid, "n": len(names)})
        return rid

    def _stage(self, run_id: int | None, filename: str, stage: str) -> None:
        """Progress for the batch drawer: queued -> parsed -> redacted -> scored|failed."""
        if run_id is None:
            return
        with self.db.tx() as cur:
            cur.execute("UPDATE run_items SET stage=%s, ingest=CASE WHEN %s='parsed' THEN 'partial' ELSE ingest END"
                        " WHERE run_id=%s AND filename=%s AND cv_id IS NULL AND stage IN ('queued','parsed')", (stage, stage, run_id, filename))

    def process_item(self, run_id: int, job: dict, filename: str, data: bytes, meta: dict | None):
        try:
            cv_id = self.ingest_cv(job, filename, data, run_id, meta)
            with self.db.tx() as cur:
                cur.execute("SELECT ingest FROM cv_documents WHERE id=%s", (cv_id,))
                ing = cur.fetchone()["ingest"]
                cur.execute("UPDATE run_items SET cv_id=%s, stage='scored', ingest=%s WHERE run_id=%s AND filename=%s AND cv_id IS NULL AND stage IN ('queued','parsed','redacted')",
                            (cv_id, ing, run_id, filename))
        except Exception as e:  # noqa: BLE001
            with self.db.tx() as cur:
                cur.execute("UPDATE run_items SET stage='failed', ingest='failed' WHERE run_id=%s AND filename=%s AND stage IN ('queued','parsed','redacted')", (run_id, filename))
                emit(cur, "error.shown", {"run_id": run_id, "job_id": job["id"], "where": "ingest", "error": str(e)[:200], "detail": type(e).__name__})
        finally:
            with self.db.tx() as cur:
                cur.execute("UPDATE runs SET done=done+1, status='running' WHERE id=%s", (run_id,))

    def start_run(self, run_id):
        with self.db.tx() as cur:
            cur.execute("UPDATE runs SET status='running' WHERE id=%s", (run_id,))
            cur.execute("SELECT job_id FROM runs WHERE id=%s", (run_id,))
            emit(cur, "run.started", {"run_id": run_id, "job_id": cur.fetchone()["job_id"]})

    def finish_run(self, run_id):
        with self.db.tx() as cur:
            cur.execute("SELECT COALESCE(SUM(cost_usd),0) AS c, count(*) AS n, count(*) FILTER (WHERE cache_hit) AS h,"
                        " count(*) FILTER (WHERE screened_by='ai' AND NOT cache_hit) AS ai FROM ai_calls WHERE run_id=%s", (run_id,))
            a = cur.fetchone()
            cur.execute("SELECT count(*) FILTER (WHERE stage='failed') AS f FROM run_items WHERE run_id=%s", (run_id,))
            failed = cur.fetchone()["f"]
            cur.execute("UPDATE runs SET status=%s, cost_usd=%s, finished_at=now() WHERE id=%s RETURNING job_id, extract(epoch FROM (finished_at-created_at)) AS d",
                        ("partial" if failed else "done", a["c"], run_id))
            r = cur.fetchone()
            emit(cur, "run.finished", {"run_id": run_id, "job_id": r["job_id"], "cost_usd": float(a["c"]), "failed": failed,
                                       "cvs": a["n"], "cache_hits": a["h"], "ai_calls": a["ai"], "duration_s": round(float(r["d"]), 1)})

    def run_sync(self, run_id: int, job: dict, files: list[tuple[str, bytes, dict | None]]):
        self.start_run(run_id)
        for name, data, meta in files:
            self.process_item(run_id, job, name, data, meta)
        self.finish_run(run_id)

    async def run_async(self, run_id: int, job: dict, files: list[tuple[str, bytes, dict | None]]):
        if self._sem is None:
            self._sem = asyncio.Semaphore(CONCURRENCY)
        await asyncio.to_thread(self.start_run, run_id)

        async def one(f):
            async with self._sem:
                await asyncio.to_thread(self.process_item, run_id, job, f[0], f[1], f[2])

        await asyncio.gather(*(one(f) for f in files))
        await asyncio.to_thread(self.finish_run, run_id)
