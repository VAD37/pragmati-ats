"""Ingestion engine: parse -> mask -> injection scan -> extract (DB cache) -> score -> persist -> events."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from datetime import UTC, datetime, timedelta

from ats_core import allowance, degraded, files, integrity
from ats_core.cache import DbCache
from ats_core.config import Tenant, automated_ai
from ats_core.db import DB, J, set_setting, setting
from ats_core.pipeline import (  # noqa: F401  (contract signatures)
    Assessment,
    Criteria,
    Line,
    MaskedDoc,
    PipelineCtx,
    assess,
    assess_key,
    jobdraft,
    mask,
    parse_file,
    scan_injection,
    score,
)
from ats_core.pipeline.assess import assessment_keys, fingerprint
from ats_core.pipeline.extract import AINotAllowed, AIQuota, AIRefusal, AITimeout, NoAutomatedAI, prompt_doc
from ats_core.pipeline.mask import find_names
from ats_core.pipeline.parse import UNREADABLE_REASONS
from ats_core.run_budget import screening_run
from ats_core.serial import build, to_dict
from ats_core.telemetry import emit

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
CONCURRENCY = 4
log = logging.getLogger(__name__)


def provider_of(ai) -> str | None:
    """ai_calls.provider: 'anthropic' for the real client, 'mock' for MockAI, NULL for no client. Only 'anthropic' rows can be billed."""
    return getattr(ai, "provider", None)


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


# Mailboxes and lines that belong to an agency, a tenant or a job board, never to the candidate.
_SHARED_LOCAL = re.compile(r"^(?:hr|hiring|jobs?|careers?|recruit\w*|talent|cv|info|contact|admin|apply|intake|noreply|no-reply|agency[\w.-]*|"
                           r"[\w.-]*(?:intake|recruit|hiring|careers)[\w.-]*)$", re.IGNORECASE)
_SHARED_DOMAINS = ("pragmati",)  # tenant and agency domains are caught by the mailbox pattern and the name tokens in the key
_BOILER = re.compile(r"(?i)(?:agency|presented by|submitted by|sourced by|recruiter|consultant|headhunt|tuyển dụng|liên hệ nhân sự|contact us|powered by|reference)")
RE_APPLY_DAYS = 180


def _fold(text: str) -> str:
    import unicodedata

    t = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def name_tokens(name: str) -> str:
    return " ".join(sorted({t for t in re.findall(r"[a-z]+", _fold(name)) if len(t) > 1}))


def own_contact(doc) -> str | None:
    """The candidate's own email or phone: body lines only (never header/footer zones or agency boilerplate), first hit wins."""
    body = [ln for ln in doc.lines if getattr(ln, "zone", "") not in ("header", "footer") and not _BOILER.search(ln.text)]
    for ln in body:
        for m in EMAIL.finditer(ln.text):
            e = m.group(0).lower()
            local, _, dom = e.partition("@")
            if _SHARED_LOCAL.match(local) or any(d in dom for d in _SHARED_DOMAINS):
                continue
            return "email:" + e
    for ln in body:
        for m in PHONE.finditer(ln.text):
            digits = re.sub(r"\D", "", m.group(0))
            if len(digits) >= 9 and not re.fullmatch(r"(?:19|20)\d{2}\D*(?:19|20)\d{2}", m.group(0).strip()):
                return "phone:" + digits[-9:]
    return None


def dedupe_hash(doc, name: str, sha: str = "") -> str:
    """Contact + name tokens. Never name alone: with no contact, only a byte-identical file merges."""
    c = own_contact(doc)
    key = f"{c}|{name_tokens(name)}" if c else f"file:{sha or hashlib.sha256(chr(10).join(ln.text for ln in doc.lines).encode()).hexdigest()}"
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
        self.sp_ai = None  # the second-check client (tenant second_pass model); set by the app
        self.cache = DbCache(db, tenant.name)
        self._sem: asyncio.Semaphore | None = None

    # ---- controls -------------------------------------------------------------------------
    def spent(self, cur) -> float:
        return allowance.month_spent(cur)

    def make_ctx(self, ignore_budget: bool = False, ai=None, *, second: bool = False) -> PipelineCtx:
        """Kill switch > provider hold > allowance > injected fault. Each fallback carries its own reason."""
        with self.db.tx() as cur:
            ai_on = bool(setting(cur, "ai_on", True))
            fault = setting(cur, "fault")
            spent, cap = self.spent(cur), allowance.cap(cur, self.tenant)
            held = not allowance.provider_only() and spent >= cap and not ignore_budget
            credit_stop = not allowance.provider_only() and ignore_budget and allowance.credited_left(cur, self.tenant) <= 0  # credited ledger has its own monthly cap
            allowance.check_warn(cur, self.tenant, spent, cap)
            if held and not setting(cur, "budget_held", False):
                set_setting(cur, "budget_held", True)
                emit(cur, "budget.held", {"spent_usd": spent, "cap_usd": cap})
                emit(cur, "guardrail.shown", {"kind": "budget", "folded": True})
            elif not held and not ignore_budget and setting(cur, "budget_held", False):
                set_setting(cur, "budget_held", False)  # a new month or an approved request
            if setting(cur, "provider_hold") or fault == "provider_limit":
                fault = "provider_limit"
            elif held or credit_stop:
                fault = "budget"
            degraded.sync(cur)
        ctx = self.cache_context(ai=ai, second=second)
        ctx.ai_enabled, ctx.fault = ai_on, fault or None
        return ctx

    def cache_context(self, ai=None, *, second: bool = False) -> PipelineCtx:
        sp = self.tenant.second_pass if second else {}
        configured = self.sp_ai if second else self.ai
        client = configured if ai is None else ai
        cache_client = configured if isinstance(client, NoAutomatedAI) else client
        provider = provider_of(cache_client) or self.ai_mode
        return PipelineCtx(ai=client, ai_enabled=True, fault=None, cache=self.cache,
                           model=getattr(cache_client, "model", sp.get("model", self.tenant.model)),
                           prompt=sp.get("prompt", self.tenant.prompt),
                           cache_scope=(self.tenant.name, "second" if second else "first", provider),
                           effort=getattr(cache_client, "effort", sp.get("effort", "low")),
                           max_tokens=getattr(cache_client, "max_tokens", sp.get("max_tokens", 3000)))

    def probe_ai(self, actor: str | None = None, automated: bool = False) -> dict:
        """One tiny call. Never while the kill switch is on. Success ends a provider incident (unless a provider_limit fault is still set)."""
        if automated and not automated_ai():
            return {"skipped": "automated_ai_off"}
        with self.db.tx() as cur:
            if not setting(cur, "ai_on", True):
                return {"skipped": "kill_switch"}
            if not setting(cur, "provider_hold"):
                return {"skipped": "no_incident"}
            degraded.mark_probe(cur)
            faulty = setting(cur, "fault") == "provider_limit"
        ok = False
        if not faulty and self.ai is not None:
            try:
                ping = getattr(self.ai, "ping", None)
                if ping:
                    ping()
                ok = True
            except Exception:  # noqa: BLE001  still refusing: stay degraded
                ok = False
        if ok:
            with self.db.tx() as cur:
                degraded.resolve_provider(cur, actor)
                degraded.sync(cur)
            if not automated_ai():  # the FDE presses "Re-score with AI"; nothing spends on its own
                return {"ok": True, "resolved": True, "rescored": [], "rescore_pending": True}
            return {"ok": True, "resolved": True, "rescored": self.auto_rescore(actor)}
        return {"ok": False, "resolved": False}

    def auto_rescore(self, actor: str | None = None) -> list[dict]:
        from ats_core import views

        """After an incident ends: re-score the keyword rows, one run per job, credited, capped by what is left of the allowance."""
        if not automated_ai():
            return []
        with self.db.tx() as cur:
            if degraded.current(cur):
                return []
            left = allowance.cap(cur, self.tenant) - allowance.month_spent(cur)
            left = allowance.credited_left(cur, self.tenant)  # auto re-score is credited: its own cap, not the tenant allowance
            budget_n = int(left / max(self.tenant.est_cost_per_cv(), 1e-9))
            cur.execute("SELECT id FROM jobs ORDER BY id")
            jobs = [r["id"] for r in cur.fetchall()]
        out = []
        for jid in jobs:
            if budget_n <= 0:
                break
            with self.db.tx() as cur:
                job = views.get_job(cur, jid)
                rows = [r for r in self.fallback_rows(cur, jid) if r["reason"] == "ai_quota"][:budget_n]
            if not rows:
                continue
            budget_n -= len(rows)
            rid = self.create_run(jid, [f"cv-{r['id']}" for r in rows], emit_upload=False)
            with self.db.tx() as cur:
                cur.execute("UPDATE runs SET kind='rescore' WHERE id=%s", (rid,))
            out.append({"job_id": jid, "run_id": rid, **self.rescore_run(rid, job, rows, actor)})
        return out

    def _preview_doc(self, filename: str, data: bytes) -> MaskedDoc:
        """Match the parse and mask steps in ingest_cv without writing a document."""
        doc = parse_file(filename, data)
        for ln in doc.lines:
            ln.text = nonul(ln.text)
        return mask(doc, [guess_name(doc, filename)], list(self.tenant.employer_aliases))

    def extraction_key(self, filename: str, data: bytes, criteria: dict) -> str:
        return assess_key(self._preview_doc(filename, data), criteria_of(criteria), self.tenant.model, self.tenant.prompt)

    def preview_keys(self, filename: str, data: bytes, criteria: dict) -> tuple[str, ...]:
        masked = self._preview_doc(filename, data)
        if masked.needs_ocr or not any(line.text.strip() for line in masked.lines):
            return ()
        return assessment_keys(masked, prompt_doc(masked), criteria_of(criteria), self.cache_context())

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

    def ingest_cv(self, job: dict, filename: str, data: bytes, run_id: int | None = None, meta: dict | None = None, ai=None, *, item_id: int | None = None) -> int:
        """`ai` replaces the engine's client for this CV only (the job-board pull on a node with ATS_AUTOMATED_AI=off: cache or rules)."""
        meta = meta or {}
        doc = parse_file(filename, data)
        for ln in doc.lines:
            ln.text = nonul(ln.text)
        doc.meta, doc.hidden_spans = nonul(doc.meta), nonul(doc.hidden_spans)
        self._stage(run_id, item_id, "parsed")
        name = guess_name(doc, filename)
        masked = mask(doc, [name], list(self.tenant.employer_aliases))
        self._stage(run_id, item_id, "redacted")
        inj = scan_injection(doc)
        found = integrity.scan_doc(doc.lines, doc.hidden_spans, doc.meta)
        ctx = self.make_ctx(ai=ai)
        t0 = time.time()
        crit = criteria_of(job["criteria"])
        with screening_run(self.db, run_id, tenant=self.tenant):
            ex = assess(masked, crit, ctx)
        latency = getattr(ex, "latency_ms", 0) or int((time.time() - t0) * 1000)
        sc = score(ex, crit, masked.lines, sort_by=self.tenant.sort_by,
                   doc_flags=[f for f, on in (('prompt_injection', inj), ('hidden_text', doc.hidden_spans)) if on])
        flags = []
        unsupported = (doc.meta or {}).get("unsupported")
        if unsupported:  # never scored, never sent to the model: Band D with a plain reason
            ex.fallback_reason = unsupported
            sc.reason = UNREADABLE_REASONS.get(unsupported, sc.reason)
            flags.append("unsupported_file")
        if inj:
            flags.append("prompt_injection")
        if doc.needs_ocr:
            flags.append("needs_ocr")
        integ = integrity.report(found, sc, masked.lines, crit, flags)
        partial = ex.fallback_reason == "low_confidence" or (not doc.needs_ocr and len(doc.lines) < 3)
        ingest = "needs_ocr" if doc.needs_ocr else ("partial" if partial else "complete")
        # The built-in sample's line transcript preserves the original evidence IDs.
        # Only explicitly seeded samples can attach their typeset PDF as the original.
        if meta.get("demo_original"):
            from ats_core.fixture_profiles import sample_original
            filename, data = sample_original(self.tenant, filename, data)
        sha = hashlib.sha256(data).hexdigest()
        src = meta.get("source_type") or "external_direct"
        agency = meta.get("agency")
        raw_lines = {ln.id: ln for ln in doc.lines}
        counts = dict(getattr(masked, "counts", {}) or {})
        base = {"job_id": job["id"], "run_id": run_id}
        with self.db.tx() as cur:
            dhash = dedupe_hash(doc, name, sha)  # one hash for lookup and insert
            # Concurrent submissions of the same person must both reach the duplicate checks.
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("candidate:" + dhash,))
            cur.execute("SELECT id, display_name, source_type, agency, agency_ownership_expires_at FROM candidates WHERE dedupe_hash=%s FOR KEY SHARE", (dhash,))
            cand = cur.fetchone()
            if cand is not None:
                name = cand["display_name"]  # same contact and same name tokens: the same person
            else:
                cur.execute("SELECT count(*) AS n FROM candidates")
                name = self.display_name(doc, meta, cur.fetchone()["n"] + 1)
            now = datetime.now(UTC)
            dup_note = None
            if cand is None:
                cur.execute("SELECT 1 FROM candidates WHERE lower(display_name)=lower(%s) LIMIT 1", (name,))
                if cur.fetchone() and not name.startswith(("Candidate ", "Unread scan ")):
                    flags.append("possible_duplicate")  # same name, no shared contact: a person decides, never merged
                exp = now + timedelta(days=self.tenant.agency_ownership_days) if src == "external_agency" and self.tenant.agency_ownership_days else None
                cur.execute(
                    "INSERT INTO candidates(dedupe_hash, display_name, source_type, agency, agency_ownership_expires_at, bench_rolloff_date)"
                    " VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                    (dhash, name, src, agency, exp, meta.get("bench_rolloff_date")),
                )
                cid = cur.fetchone()["id"]
            else:
                cid = cand["id"]
                owned = cand["agency_ownership_expires_at"] and cand["agency_ownership_expires_at"] > now
                if (owned and (src != cand["source_type"] or agency != cand["agency"])) or (
                    src == "external_agency" and cand["source_type"] == "external_agency" and agency != cand["agency"]
                ):
                    flags.append("duplicate")
                cur.execute("SELECT max(created_at) AS at FROM cv_documents WHERE candidate_id=%s", (cid,))
                prev = (cur.fetchone() or {}).get("at")
                if src == "external_agency" and cand["source_type"] != "external_agency":  # an agency sends someone we already hold: a person decides, ownership stays
                    if "duplicate" not in flags:
                        flags.append("duplicate")
                    dup_note = "already in the pool before this agency submission"
                if prev and now - prev <= timedelta(days=RE_APPLY_DAYS):
                    if "duplicate" not in flags:
                        flags.append("duplicate")
                    dup_note = f"applied before on {prev.date().isoformat()}"
                elif "duplicate" in flags and prev:
                    dup_note = f"applied before on {prev.date().isoformat()}"
            cur.execute(
                "INSERT INTO cv_documents(job_id, candidate_id, filename, raw_sha256, display_name, source_type, agency, ingest, flags,"
                " extraction, parsed_meta, pii_counts, run_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (job["id"], cid, filename, sha, name, src, agency, ingest, J(flags), J(to_dict(ex)),
                 J({"pages": doc.pages, "needs_ocr": doc.needs_ocr, "hidden_spans": doc.hidden_spans, "meta": doc.meta, "names": list(masked.names),
                    "integrity_scan": found, "integrity_status": integ["status"],
                    **{k: meta[k] for k in ("source", "source_label", "received_at") if meta.get(k)},
                    **({"duplicate_note": dup_note} if dup_note else {})}),
                 J(counts), run_id),
            )
            cv_id = cur.fetchone()["id"]
            self.cache.link(cur, cv_id, ex.cache_key)
            files.store(cur, sha, filename, data)  # the original bytes, for "open the original" (content-addressed: one row per file)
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
                "INSERT INTO ai_calls(run_id, job_id, cv_id, model, tokens_in, tokens_out, cost_usd, cache_hit, latency_ms, screened_by, fallback_reason, provider)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (run_id, job["id"], cv_id, ex.model, ex.tokens_in, ex.tokens_out, 0 if ex.cache_hit else ex.cost_usd,
                 ex.cache_hit, latency, ex.screened_by, ex.fallback_reason, provider_of(ctx.ai)),
            )
            emit(cur, "file.triaged", {**base, "cv_id": cv_id, "pages": doc.pages, "ingest": ingest})
            if sum(counts.values()) > 0:
                emit(cur, "pii.masked", {**base, "cv_id": cv_id, "counts": counts})
                emit(cur, "guardrail.shown", {**base, "kind": "pii", "cv_id": cv_id, "folded": True})
            if inj:
                emit(cur, "cv.instruction_flagged", {**base, "cv_id": cv_id, "n": len(inj), "line_id": getattr(inj[0], "line_id", None)})
                emit(cur, "guardrail.shown", {**base, "kind": "injection", "cv_id": cv_id, "folded": True})
            if integ["status"] == "flagged":
                kinds = integrity.summary_kinds(integ)
                emit(cur, "cv.integrity_flagged", {**base, "cv_id": cv_id, "kinds": kinds, "n": len(integ["findings"]), "what": integrity.short(kinds)})
            if ex.screened_by == "ai" and not ex.cache_hit:
                emit(cur, "ai.call", {**base, "cv_id": cv_id, "model": ex.model, "tokens_in": ex.tokens_in, "tokens_out": ex.tokens_out,
                                      "cost_usd": ex.cost_usd, "latency_ms": latency, "screened_by": ex.screened_by})
            if ex.cache_hit:
                emit(cur, "extraction.cached", {**base, "cv_id": cv_id, "cost_usd": 0, "cached": True, "model": ex.model})
            if ex.fallback_reason:
                emit(cur, "ai.fallback", {**base, "cv_id": cv_id, "reason": ex.fallback_reason, "cost_usd": ex.cost_usd})
                if ex.fallback_reason == "ai_quota" and degraded.open_provider(cur):
                    log.error("AI provider usage limit reached: scoring by keyword rules until the probe succeeds")
            if item_id is not None:
                # Persist the document and its receipt together or neither survives a restart.
                cur.execute("UPDATE run_items SET cv_id=%s, stage='scored', ingest=%s WHERE run_id=%s AND id=%s"
                            " AND stage IN ('queued','parsed','redacted')", (cv_id, ingest, run_id, item_id))
                if cur.rowcount != 1:
                    raise RuntimeError("inactive import item")
                cur.execute("UPDATE runs SET done=done+1 WHERE id=%s", (run_id,))
        return cv_id

    # ---- runs -----------------------------------------------------------------------------
    def create_run(self, job_id: str, names: list[str], role: str = "admin", emit_upload: bool = True) -> int:
        with self.db.tx(role) as cur:
            rid, _ = self.insert_run(cur, job_id, names)
            if emit_upload:
                emit(cur, "cvs.uploaded", {"job_id": job_id, "run_id": rid, "n": len(names)})
        return rid

    @staticmethod
    def insert_run(cur, job_id, names, source=None):
        cur.execute("INSERT INTO runs(job_id, status, total, source) VALUES (%s,'queued',%s,%s) RETURNING id",
                    (job_id, len(names), source))
        rid = cur.fetchone()["id"]
        ids = []
        for name in names:
            cur.execute("INSERT INTO run_items(run_id, filename) VALUES (%s,%s) RETURNING id", (rid, name))
            ids.append(cur.fetchone()["id"])
        return rid, ids

    def _stage(self, run_id, item_id, stage: str) -> None:
        if item_id is None:
            return
        with self.db.tx() as cur:
            cur.execute("UPDATE run_items SET stage=%s, ingest=CASE WHEN %s='parsed' THEN 'partial' ELSE ingest END"
                        " WHERE run_id=%s AND id=%s AND stage IN ('queued','parsed')", (stage, stage, run_id, item_id))
            if cur.rowcount != 1:
                raise RuntimeError("inactive import item")

    def process_item(self, run_id, item_id, job, filename, data, meta, ai=None):
        try:
            self.ingest_cv(job, filename, data, run_id, meta, ai=ai, item_id=item_id)
        except Exception as e:  # noqa: BLE001 - isolate a single failed CV
            with self.db.tx() as cur:
                cur.execute("UPDATE run_items SET stage='failed', ingest='failed' WHERE run_id=%s AND id=%s"
                            " AND stage IN ('queued','parsed','redacted')", (run_id, item_id))
                if cur.rowcount:
                    cur.execute("UPDATE runs SET done=done+1 WHERE id=%s", (run_id,))
                    emit(cur, "error.shown", {"run_id": run_id, "job_id": job["id"], "where": "ingest",
                                              "error": "Could not process this file", "detail": type(e).__name__})

    def start_run(self, run_id):
        with self.db.tx() as cur:
            cur.execute("UPDATE runs SET status='running' WHERE id=%s AND status='queued' RETURNING job_id", (run_id,))
            if not (row := cur.fetchone()):
                return None
            emit(cur, "run.started", {"run_id": run_id, "job_id": row["job_id"]})
            cur.execute("SELECT id FROM run_items WHERE run_id=%s ORDER BY id", (run_id,))
            return [x["id"] for x in cur.fetchall()]

    def recover_uploads(self):
        """Single API worker only. No pre-restart task is still running. Never replay AI work."""
        with self.db.tx() as cur:
            cur.execute("SELECT id FROM runs WHERE kind='upload' AND status IN ('queued','running')")
            pending = cur.fetchall()
        for row in pending:
            self.finish_run(row["id"])

    def finish_run(self, run_id):
        with self.db.tx() as cur:
            cur.execute("SELECT kind FROM runs WHERE id=%s AND status IN ('queued','running') FOR UPDATE", (run_id,))
            if not (run := cur.fetchone()):
                return
            if run["kind"] == "upload":
                cur.execute("UPDATE run_items SET stage='failed', ingest='failed' WHERE run_id=%s"
                            " AND stage IN ('queued','parsed','redacted')", (run_id,))
                cur.execute("DELETE FROM intake_items i USING run_items x WHERE i.run_id=%s AND x.run_id=i.run_id"
                            " AND x.id=i.run_item_id AND x.stage='failed'", (run_id,))
                cur.execute("UPDATE runs SET done=total WHERE id=%s", (run_id,))
            cur.execute("SELECT COALESCE(SUM(cost_usd),0) AS c, count(*) AS n, count(*) FILTER (WHERE cache_hit) AS h,"
                        " count(*) FILTER (WHERE screened_by='ai' AND NOT cache_hit) AS ai FROM ai_calls WHERE run_id=%s", (run_id,))
            a = cur.fetchone()
            cur.execute("SELECT count(*) FILTER (WHERE stage='failed') AS f FROM run_items WHERE run_id=%s", (run_id,))
            failed = cur.fetchone()["f"]
            cur.execute("SELECT count(*) AS k FROM cv_documents WHERE run_id=%s AND parsed_meta->>'integrity_status'='flagged'", (run_id,))
            flagged = cur.fetchone()["k"]
            cur.execute("UPDATE runs SET status=%s, cost_usd=%s, finished_at=now() WHERE id=%s RETURNING job_id, extract(epoch FROM (finished_at-created_at)) AS d",
                        ("partial" if failed else "done", a["c"], run_id))
            r = cur.fetchone()
            emit(cur, "run.finished", {"run_id": run_id, "job_id": r["job_id"], "cost_usd": float(a["c"]), "failed": failed,
                                       "cvs": a["n"], "cache_hits": a["h"], "ai_calls": a["ai"], "duration_s": round(float(r["d"]), 1),
                                       **({"flagged": flagged} if flagged else {})})
            cur.execute("SELECT fallback_reason AS r, count(*) AS n FROM ai_calls WHERE run_id=%s AND screened_by='rules_only' AND fallback_reason IS NOT NULL"
                        " AND fallback_reason NOT IN ('low_confidence', 'refusal') GROUP BY 1", (run_id,))
            fb = {x["r"]: x["n"] for x in cur.fetchall()}
            if fb and not self._is_rescore(cur, run_id):  # one roll-up per run besides the per-CV fallbacks
                emit(cur, "run.degraded", {"run_id": run_id, "job_id": r["job_id"], "n": sum(fb.values()), "cause": next(iter(fb)) if len(fb) == 1 else "mixed"})

    @staticmethod
    def _is_rescore(cur, run_id) -> bool:
        cur.execute("SELECT kind FROM runs WHERE id=%s", (run_id,))
        return (cur.fetchone() or {}).get("kind") == "rescore"

    def run_sync(self, run_id: int, job: dict, files: list[tuple[str, bytes, dict | None]], ai=None):
        ids = self.start_run(run_id)
        if ids is None:
            return
        try:
            for item_id, file in zip(ids, files, strict=True):
                self.process_item(run_id, item_id, job, *file, ai=ai)
        finally:
            self.finish_run(run_id)

    async def run_async(self, run_id: int, job: dict, files: list[tuple[str, bytes, dict | None]], ai=None):
        if self._sem is None:
            self._sem = asyncio.Semaphore(CONCURRENCY)

        async def one(item_id, file):
            async with self._sem:
                await asyncio.to_thread(self.process_item, run_id, item_id, job, *file, ai)

        from ats_core.readcache import importing

        with importing():
            try:
                ids = await asyncio.to_thread(self.start_run, run_id)
                if ids is None:
                    return
                work = list(zip(ids, files, strict=True))
                # Drain siblings even when one failed outside its normal error handler.
                results = await asyncio.gather(*(one(*pair) for pair in work), return_exceptions=True)
                if any(isinstance(r, BaseException) for r in results):
                    log.error("Import %s had worker failures", run_id)
            except Exception:
                log.exception("Import %s interrupted", run_id)
            await asyncio.to_thread(self.finish_run, run_id)

    # ---- re-score keyword rows once the AI is back ---------------------------------------------
    RESCORABLE = ("ai_off", "ai_quota", "budget", "ai_timeout", "ai_error")  # low_confidence / refusal are the CV itself: a re-score will not fix it

    def fallback_rows(self, cur, job_id: str) -> list[dict]:
        cur.execute("SELECT d.id, d.extraction->>'fallback_reason' AS reason FROM cv_documents d WHERE d.job_id=%s"
                    " AND d.extraction->>'screened_by'='rules_only' ORDER BY d.id", (job_id,))
        return [r for r in cur.fetchall() if r["reason"] in self.RESCORABLE]

    def rescore_cv(self, job: dict, cv_id: int, run_id: int, credited: bool) -> tuple[str, str, str]:
        with self.cache.hold_cv(cv_id):
            return self._rescore_cv(job, cv_id, run_id, credited)

    def _rescore_cv(self, job: dict, cv_id: int, run_id: int, credited: bool) -> tuple[str, str, str]:
        from ats_core import views

        crit = criteria_of(job["criteria"])
        with self.db.tx() as cur:
            cur.execute("SELECT parsed_meta, pii_counts, flags FROM cv_documents WHERE id=%s", (cv_id,))
            d = cur.fetchone()
            cur.execute("SELECT band FROM scores WHERE cv_id=%s AND job_id=%s", (cv_id, job["id"]))
            old = cur.fetchone()["band"]
            lines = views.lines_for(cur, [cv_id])[cv_id]
        pm = d["parsed_meta"] or {}
        masked = MaskedDoc(lines=lines, counts=d["pii_counts"] or {}, needs_ocr=False, pages=pm.get("pages", 1), names=pm.get("names", []))
        ctx = self.make_ctx(ignore_budget=credited)
        with screening_run(self.db, run_id, tenant=self.tenant, credited=credited):
            ex = assess(masked, crit, ctx)
        sc = score(ex, crit, lines, sort_by=self.tenant.sort_by, doc_flags=[*(d["flags"] or []), *(["hidden_text"] if pm.get("hidden_spans") else [])])
        with self.db.tx() as cur:
            cur.execute("UPDATE cv_documents SET extraction=%s WHERE id=%s", (J(to_dict(ex)), cv_id))
            self.cache.link(cur, cv_id, ex.cache_key)
            cur.execute("UPDATE scores SET score=%s, band=%s, bucket=%s, reason=%s, rule_version=%s, detail=%s, screened_by=%s WHERE cv_id=%s AND job_id=%s",
                        (sc.score, sc.band, sc.bucket, sc.reason, sc.rule_version, J(to_dict(sc)), sc.screened_by, cv_id, job["id"]))
            cur.execute("INSERT INTO ai_calls(run_id, job_id, cv_id, model, tokens_in, tokens_out, cost_usd, cache_hit, latency_ms, screened_by, fallback_reason, credited,"
                        " provider) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (run_id, job["id"], cv_id, ex.model, ex.tokens_in, ex.tokens_out, 0 if ex.cache_hit else ex.cost_usd, ex.cache_hit,
                         getattr(ex, "latency_ms", 0), ex.screened_by, ex.fallback_reason, credited and (ex.screened_by == "ai" or ex.cost_usd > 0),
                         provider_of(ctx.ai)))
            cur.execute("UPDATE run_items SET cv_id=%s, stage='scored' WHERE run_id=%s AND filename=%s", (cv_id, run_id, f"cv-{cv_id}"))
            cur.execute("UPDATE runs SET done=done+1, status='running' WHERE id=%s", (run_id,))
        return old, sc.band, ex.screened_by

    def rescore_run(self, run_id: int, job: dict, rows: list[dict], actor: str | None = None) -> dict:
        self.start_run(run_id)
        changed, done_ids, cost = 0, [], 0.0
        for r in rows:
            try:
                old, new, by = self.rescore_cv(job, r["id"], run_id, r["reason"] == "ai_quota")
            except Exception:
                log.exception("rescore failed for cv-%s", r["id"])
                continue
            if by == "ai":
                done_ids.append(r["id"])
                changed += old != new
                r["old"], r["new"] = old, new
        with self.db.tx() as cur:
            cur.execute("SELECT COALESCE(sum(cost_usd),0) AS c FROM ai_calls WHERE run_id=%s", (run_id,))
            cost = float(cur.fetchone()["c"])
            cur.execute("UPDATE runs SET status='done', cost_usd=%s, finished_at=now() WHERE id=%s", (cost, run_id))
            before_after = [{"cv_id": r["id"], "from": r["old"], "to": r["new"]} for r in rows if r["id"] in done_ids]
            emit(cur, "ai.rescored", {"run_id": run_id, "job_id": job["id"], "n": len(done_ids), "changed": changed, "cost_usd": cost, "rows": before_after}, actor=actor)
            self._note_links(cur, job["id"], {r["id"]: r for r in rows if r["id"] in done_ids})
        return {"n": len(done_ids), "changed": changed, "cost_usd": cost}

    def _note_links(self, cur, job_id: str, done: dict[int, dict]) -> None:
        """Tell the sender of every link that carried keyword-only people we just re-scored. The guest link itself is not touched."""
        cur.execute("SELECT l.id, l.shortlist_id, l.keyword_cv_ids FROM guest_links l JOIN shortlists s ON s.id=l.shortlist_id"
                    " WHERE s.job_id=%s AND l.keyword_only_count>0", (job_id,))
        for l in cur.fetchall():
            ids = [i for i in l["keyword_cv_ids"] if i in done]
            if not ids:
                continue
            d = sum(1 for i in ids if done[i].get("old") != done[i].get("new"))
            note = {"k": len(l["keyword_cv_ids"]), "changed": d}
            cur.execute("UPDATE guest_links SET rescored_note=%s WHERE id=%s", (J(note), l["id"]))
            cur.execute("SELECT actor FROM events WHERE name='guest.link_sent' AND props->>'link_id'=%s ORDER BY id LIMIT 1", (str(l["id"]),))
            who = cur.fetchone()
            emit(cur, "link.rescored_note", {"job_id": job_id, "link_id": l["id"], "shortlist_id": l["shortlist_id"], **note}, actor=who["actor"] if who else None)

    async def rescore_async(self, run_id: int, job: dict, rows: list[dict], actor: str | None = None):
        await asyncio.to_thread(self.rescore_run, run_id, job, rows, actor)


    # ---- new jobs: draft criteria from a job text, rank the existing pool ------------------------
    def draft_job(self, text: str, names: list[str] | None = None, actor: str | None = None) -> dict:
        """Masked job text -> draft criteria. AI (one small call, or a recorded reply from the cache at $0) when allowed; otherwise
        the keyword draft. Never raises for an AI problem: `fallback_reason` says why the AI was not used."""
        cleaned, dropped = jobdraft.clean(text, names)
        model = self.tenant.model
        ctx = self.make_ctx()
        raw, reason, hit, usage = self._draft_reply(cleaned, ctx)
        cost = float(usage.get("cost_usd") or 0)
        source = "ai" if raw is not None else "keywords"
        crit = jobdraft.normalize(raw) if raw is not None else None
        if crit is None or not jobdraft.enough(crit):
            if crit is not None:
                reason = "ai_thin"
            crit, source = jobdraft.normalize(jobdraft.keywords_draft(cleaned)), "keywords"
        with self.db.tx() as cur:
            if usage or hit:
                cur.execute("INSERT INTO ai_calls(model, tokens_in, tokens_out, cost_usd, cache_hit, screened_by, fallback_reason, provider)"
                            " VALUES (%s,%s,%s,%s,%s,'job_draft',%s,%s)",
                            (model, usage.get("tokens_in", 0), usage.get("tokens_out", 0), cost, hit, reason, provider_of(ctx.ai)))
            emit(cur, "job.drafted", {"source": source, "cost_usd": cost, "cached": hit, "masked": dropped, "reason": reason}, actor=actor)
        return {"title": crit["title"], "criteria": crit, "source": source, "fallback_reason": None if source == "ai" else reason,
                "cost_usd": round(cost, 6), "cached": hit, "masked": dropped, "cleaned": cleaned}

    def _draft_reply(self, cleaned: str, ctx: PipelineCtx) -> tuple[dict | None, str | None, bool, dict]:
        if not ctx.ai_enabled:
            return None, "ai_off", False, {}
        recipe = fingerprint(jobdraft.DRAFT_SYSTEM, jobdraft.DRAFT_SCHEMA)
        key = fingerprint("job-draft-v1", ctx.cache_scope, ctx.model, recipe, jobdraft.DRAFT_EFFORT,
                          jobdraft.DRAFT_MAX_TOKENS, jobdraft.render_user(cleaned))
        fixture = self.cache.fixture_key(jobdraft.draft_key(cleaned, ctx.model))

        def replay():
            cached = self.cache.get(key)
            if (not cached and jobdraft.DRAFT_EFFORT == "low" and jobdraft.DRAFT_MAX_TOKENS == 1500
                    and recipe == "702c6ce4d9ec7baf2fa4ede479b1189a87520d2fbc330bc249208373eb15f7a1"):
                cached = self.cache.get(fixture)
            if cached and isinstance(cached.get("draft"), dict):
                return cached["draft"], None, True, {}
            if cached and cached.get("draft_failure"):
                return None, cached["draft_failure"], True, {}
            return None

        if (stored := replay()) is not None:
            return stored
        if ctx.fault:
            return None, {"budget": "budget", "provider_limit": "ai_quota"}.get(ctx.fault, "fault"), False, {}
        if getattr(ctx.ai, "draft_criteria", None) is None:
            return None, "no_ai", False, {}
        with self.cache.claim(key):
            if (stored := replay()) is not None:
                return stored
            usage = {}
            try:
                got = ctx.ai.draft_criteria(cleaned)
                usage = got.get("usage") or {}
                raw = jobdraft.normalize(got)
                self.cache.put(key, {"draft": raw, "model": ctx.model, "cost_usd": usage.get("cost_usd", 0)})
                return raw, None, False, usage
            except AINotAllowed:
                return None, "ai_off", False, {}
            except AIQuota:
                with self.db.tx() as cur:
                    degraded.open_provider(cur)
                return None, "ai_quota", False, {}
            except AITimeout as e:
                return None, "ai_timeout", False, getattr(e, "usage", None) or {}
            except AIRefusal as e:
                self.cache.put(key, {"draft_failure": "ai_error"})
                return None, "ai_error", False, getattr(e, "usage", None) or {}
            except Exception as e:  # noqa: BLE001  any AI failure falls back to keywords
                usage = getattr(e, "usage", None) or usage
                if usage.get("tokens_in") or usage.get("tokens_out") or usage.get("cost_usd"):
                    self.cache.put(key, {"draft_failure": "ai_error"})
                log.warning("job draft AI call failed: %s", type(e).__name__)
                return None, "ai_error", False, usage

    def pool_plan(self, cur, job: dict) -> tuple[list[dict], int]:
        """(source CVs to copy, candidates already in this job). Source = the latest scored CV per candidate in the jobs the caller sees."""
        cur.execute("SELECT candidate_id FROM cv_documents WHERE job_id=%s AND candidate_id IS NOT NULL", (job["id"],))
        have = {r["candidate_id"] for r in cur.fetchall()}
        src = [r for r in self.pool_sources(cur, job["id"]) if r["candidate_id"] not in have]
        return src, len(have)

    @staticmethod
    def pool_sources(cur, job_id: str | None = None) -> list[dict]:
        """The latest scored CV per candidate in the jobs this cursor's role sees, other than job_id. No job_id: what a brand-new job would copy."""
        cur.execute("SELECT DISTINCT ON (candidate_id) id, candidate_id FROM cv_documents WHERE job_id IS DISTINCT FROM %s AND candidate_id IS NOT NULL"
                    " AND extraction IS NOT NULL AND NOT flags ? 'erased' ORDER BY candidate_id, created_at DESC, id DESC", (job_id,))
        return cur.fetchall()

    def pool_copy(self, cur, job: dict, src_ids: list[int], run_id: int) -> list[int]:
        """Copy CVs (document + lines, no score) into the job. The unique pool index makes a second copy of one candidate a no-op."""
        out = []
        for sid in src_ids:
            cur.execute("SELECT c.id FROM candidates c JOIN cv_documents d ON d.candidate_id=c.id "
                        "WHERE d.id=%s AND c.erased_at IS NULL FOR KEY SHARE OF c", (sid,))
            if not cur.fetchone():
                continue
            cur.execute(
                "INSERT INTO cv_documents(job_id, candidate_id, filename, raw_sha256, display_name, source_type, agency, ingest, flags, extraction,"
                " parsed_meta, pii_counts, run_id) SELECT %s, candidate_id, filename, raw_sha256, display_name, source_type, agency, ingest,"
                " flags - 'duplicate' - 'possible_duplicate', NULL, parsed_meta || jsonb_build_object('pool_from', id), pii_counts, %s"
                " FROM cv_documents WHERE id=%s ON CONFLICT DO NOTHING RETURNING id", (job["id"], run_id, sid))
            r = cur.fetchone()
            if not r:
                continue
            cur.execute("INSERT INTO cv_lines(cv_id, line_id, page, n, zone, raw_text, masked_text)"
                        " SELECT %s, line_id, page, n, zone, raw_text, masked_text FROM cv_lines WHERE cv_id=%s", (r["id"], sid))
            cur.execute("UPDATE run_items SET cv_id=%s WHERE run_id=%s AND filename=%s", (r["id"], run_id, f"cv-{sid}"))
            out.append(r["id"])
        return out

    def score_pool_cv(self, job: dict, cv_id: int, run_id: int, ai=None) -> None:
        with self.cache.hold_cv(cv_id):
            return self._score_pool_cv(job, cv_id, run_id, ai)

    def _score_pool_cv(self, job: dict, cv_id: int, run_id: int, ai=None) -> None:
        """Assess + score one copied CV for this job (as ingest_cv does, from the stored masked lines)."""
        from ats_core import views

        crit = criteria_of(job["criteria"])
        with self.db.tx() as cur:
            cur.execute("SELECT parsed_meta, pii_counts, flags FROM cv_documents WHERE id=%s", (cv_id,))
            d = cur.fetchone()
            lines = views.lines_for(cur, [cv_id])[cv_id]
        pm = d["parsed_meta"] or {}
        masked = MaskedDoc(lines=lines, counts=d["pii_counts"] or {}, needs_ocr=bool(pm.get("needs_ocr")) and not lines,
                           pages=pm.get("pages", 1), names=pm.get("names", []))
        ctx = self.make_ctx(ai=ai)
        with screening_run(self.db, run_id, tenant=self.tenant):
            ex = assess(masked, crit, ctx)
        flags = list(d["flags"] or [])
        sc = score(ex, crit, lines, sort_by=self.tenant.sort_by, doc_flags=[*flags, *(["hidden_text"] if pm.get("hidden_spans") else [])])
        integ = integrity.report(pm.get("integrity_scan"), sc, lines, crit, flags)
        with self.db.tx() as cur:
            cur.execute("UPDATE cv_documents SET extraction=%s, parsed_meta=parsed_meta || %s WHERE id=%s",
                        (J(to_dict(ex)), J({"integrity_status": integ["status"]}), cv_id))
            self.cache.link(cur, cv_id, ex.cache_key)
            cur.execute(
                "INSERT INTO scores(cv_id, job_id, score, band, bucket, reason, rule_version, detail, screened_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)"
                " ON CONFLICT (cv_id, job_id) DO UPDATE SET score=EXCLUDED.score, band=EXCLUDED.band, bucket=EXCLUDED.bucket, reason=EXCLUDED.reason,"
                " rule_version=EXCLUDED.rule_version, detail=EXCLUDED.detail, screened_by=EXCLUDED.screened_by",
                (cv_id, job["id"], sc.score, sc.band, sc.bucket, sc.reason, sc.rule_version, J(to_dict(sc)), sc.screened_by))
            cur.execute(
                "INSERT INTO ai_calls(run_id, job_id, cv_id, model, tokens_in, tokens_out, cost_usd, cache_hit, latency_ms, screened_by, fallback_reason, provider)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (run_id, job["id"], cv_id, ex.model, ex.tokens_in, ex.tokens_out, 0 if ex.cache_hit else ex.cost_usd, ex.cache_hit,
                 getattr(ex, "latency_ms", 0), ex.screened_by, ex.fallback_reason, provider_of(ctx.ai)))
            base = {"job_id": job["id"], "run_id": run_id, "cv_id": cv_id}
            if ex.cache_hit:
                emit(cur, "extraction.cached", {**base, "cost_usd": 0, "cached": True, "model": ex.model})
            elif ex.screened_by == "ai":
                emit(cur, "ai.call", {**base, "model": ex.model, "tokens_in": ex.tokens_in, "tokens_out": ex.tokens_out, "cost_usd": ex.cost_usd,
                                      "latency_ms": getattr(ex, "latency_ms", 0), "screened_by": ex.screened_by})
            if ex.fallback_reason:
                emit(cur, "ai.fallback", {**base, "reason": ex.fallback_reason, "cost_usd": ex.cost_usd})
            if integ["status"] == "flagged":
                kinds = integrity.summary_kinds(integ)
                emit(cur, "cv.integrity_flagged", {**base, "kinds": kinds, "n": len(integ["findings"]), "what": integrity.short(kinds)})

    def score_pool_run(self, run_id: int, job: dict, cv_ids: list[int], ai=None) -> None:
        self.start_run(run_id)
        for cid in cv_ids:
            try:
                self.score_pool_cv(job, cid, run_id, ai=ai)
                with self.db.tx() as cur:
                    cur.execute("UPDATE run_items SET stage='scored', ingest='complete' WHERE run_id=%s AND cv_id=%s", (run_id, cid))
            except Exception as e:
                log.exception("pool scoring failed for cv-%s", cid)
                with self.db.tx() as cur:
                    cur.execute("UPDATE run_items SET stage='failed', ingest='failed' WHERE run_id=%s AND cv_id=%s", (run_id, cid))
                    emit(cur, "error.shown", {"run_id": run_id, "job_id": job["id"], "where": "ingest", "error": str(e)[:200], "detail": type(e).__name__})
            finally:
                with self.db.tx() as cur:
                    cur.execute("UPDATE runs SET done=done+1, status='running' WHERE id=%s", (run_id,))
        self.finish_run(run_id)

    async def score_pool_async(self, run_id: int, job: dict, cv_ids: list[int]):
        await asyncio.to_thread(self.score_pool_run, run_id, job, cv_ids)
