# Build contract (orchestrator-owned)

Every builder reads this first. If code and this file disagree, ask the orchestrator in your report; do not silently change a shape another builder depends on. Product truth: `handover/*.md`, then `sources/` (clinic docs win).

## Stack and layout

Python 3.12 + FastAPI + psycopg 3 + Postgres 16. React 18 + Vite + TypeScript. uv for Python, npm for web. One API image serves either tenant: `ATS_TENANT=carbon|silico` picks `tenants/<name>.yaml` at boot.

| Path | Owner | What |
|---|---|---|
| `core/ats_core/pipeline/` | pipeline builder | parse, mask, injection scan, extraction (AI port, mock, Anthropic, cache), rules-only extraction, scorer, blind redaction |
| `core/ats_core/` (everything else), `db/`, `adapters/`, `tenants/` | api builder | FastAPI app, DB, RLS, runs, shortlist, guest links, telemetry, inspector, ports, outbox, mocks, reset |
| `fixtures/` | fixtures builder | Clean Data Room fixtures: jobs, criteria, CV files, seed JSON, expected bands |
| `web/` | web builder | the five screens, tokens, tenant theme |
| `deploy/`, `.github/`, `scripts/`, `shared-core.json`, `Dockerfile*`, `compose*.yml` | infra builder | images, compose, Caddy, tunnel, deployer, CI, shared-core check, deploy check |
| `docs/`, `STATUS.md`, `DECISIONS.md`, `README.md`, `CLAUDE.md` | orchestrator | builders append to DECISIONS.md only |

Tests: `core/tests/` (pytest; pipeline tests under `core/tests/pipeline/`, api tests elsewhere), `web/src/**/*.test.ts` (vitest). Mock AI in all tests (`ATS_AI=mock`).

## Rules for every builder

- Client names (`carbon`, `silico`, `Carbon Bank`, `Silico`, case-insensitive) never appear in `core/` or `web/src/core/`. They live only in `tenants/`, `adapters/`, `fixtures/`, `web/src/tenant/`, `deploy/`. Core reads flags from tenant config, never the tenant id.
- Core never imports `adapters/`; adapters are loaded by name from tenant config (`adapters:` list) through `ats_core.ports`.
- Every event name is in `core/ats_core/telemetry/registry.py`; unknown names are rejected.
- No secrets in git. Real AI only when `ATS_AI=anthropic` and `ANTHROPIC_API_KEY` set.
- Work on `main` in `/Users/vad/projects/pragmati-ats`. Commit only your own paths (`git add <paths>`), small commits, `git pull --rebase` before push. Never `git add -A`.
- Docker: name things with project `ats`; never `docker * prune`.
- CI on GitHub is off (Actions minutes ran out). Before every push run the checks for what you touched; the orchestrator runs `scripts/ci-local.sh --promote` to deploy. Never push to `live` or `deploy` yourself.
- Terse output: no narration; final report = what works, proof command tail, commit ids, what is left.

## Pipeline interface (`ats_core.pipeline`, pure functions, no DB)

```python
@dataclass class Line: id: str  # "p1.L14" (page 1, line 14)
                      page: int; n: int; text: str
@dataclass class ParsedDoc: lines: list[Line]; pages: int; needs_ocr: bool  # no readable text
                            hidden_spans: list[str]  # white/tiny text found in PDF
                            meta: dict  # PDF Author/Title etc.
def parse_file(filename: str, data: bytes) -> ParsedDoc          # .pdf (PyMuPDF), .txt, .md, .docx optional
@dataclass class MaskedDoc: lines: list[Line]  # same ids, masked text: [NAME] [EMAIL] [PHONE] [ID] [URL] [ADDRESS] [SALARY]
                            counts: dict[str, int]
def mask(doc: ParsedDoc, known_names: list[str] = (), employers: list[str] = ()) -> MaskedDoc  # runs before ANY AI call; masks names, contact data, addresses, employers ([EMPLOYER])
@dataclass class Flag: kind: str  # "prompt_injection"
                       line_id: str | None; snippet: str
def scan_injection(doc: ParsedDoc) -> list[Flag]  # flagged CV is still scored normally; injected text never reaches the prompt as instructions
@dataclass class Fact: kind: str  # role|skill|cert|language|education|assessment
                       value: dict; line_ids: list[str]
@dataclass class Extraction: facts: list[Fact]; role_family: str; total_years: float
    screened_by: str   # "ai" | "rules_only" | "needs_person"
    confidence: float; model: str | None; prompt_version: str
    tokens_in: int; tokens_out: int; cost_usd: float; cache_hit: bool; latency_ms: int
    fallback_reason: str | None   # "ai_off"|"ai_timeout"|"ai_error"|"ai_quota"|"low_confidence"|"no_text"|None
class AIPort(Protocol): def assess(self, masked: MaskedDoc, crit: Criteria, prompt_version: str) -> dict  # raises AITimeout/AIError; one call per (CV, job)
class ExtractionCache(Protocol): def get(self, key) -> dict | None; def put(self, key, value: dict) -> None
@dataclass class PipelineCtx: ai: AIPort | None; ai_enabled: bool; fault: str | None  # None|"ai_timeout"|"low_confidence"
                              cache: ExtractionCache; model: str
@dataclass class Assessment(Extraction): items: list[dict] | None; relevant_years: float; years_line_ids: list[str]  # items = [{id m1../n1../s1.., verdict met|partial|not_found, line_ids}]
def assess(masked: MaskedDoc, crit: Criteria, ctx: PipelineCtx) -> Assessment  # prompt assess_v1; cache key sha256(masked text + criteria hash + prompt_version + model); fallback to keyword rules (rules_only); facts are rules-derived (blind profile, Silico rule)
@dataclass class Criteria: title: str; role_family: str; required_years: float
    must_haves: list[dict]   # {id, text, keywords: [..]}
    skills: list[str]; nice_to_haves: list[dict]  # {id, text, keywords}
@dataclass class Score: score: int; band: str; bucket: str; reason: str; rule_version: str
    parts: list[dict]        # {part: "must_haves"|"years"|"skills"|"nice", points: float, max: int, evidence: [{line_id, quote}], detail: str}
    must_haves: list[dict]   # {id, text, verdict: "met"|"partial"|"not_found", line_ids}
    screened_by: str
def score(ex: Assessment, crit: Criteria, lines: list[Line], weights: dict | None = None) -> Score
    # weights default {"must_haves":50,"years":20,"skills":20,"nice":10}; quotes copied by code from `lines` by id; a part with no quote scores 0
    # floor 30 outside wrong_placement; backend/data/devops are adjacent families; families also mobile, qa, non_swe
    # needs_person (no text) -> band "D", bucket "manual_review", reason "Needs OCR or human read", never 0-card
@dataclass class BlindProfile: payload: dict; removed: dict[str, int]; pii_tokens_masked_count: int; residual_pii_scan: str  # "PASS"|"FAIL"
def blind_profile(doc: ParsedDoc, ex: Extraction, sc: Score, employer_aliases: dict[str, str]) -> BlindProfile
    # strips name, phone, email, ID, GitHub/LinkedIn/portfolio URLs, past employers (alias), header/footer zones; HTML/JSON-safe output
```

As built (5f502ad): `keywords` entries are ALL required; synonyms sit inside one entry as `"a|b"`. Role families: backend, frontend, fullstack, data, devops, security, credit, teller, management, other. `Line.zone` is header|footer|"". `MaskedDoc.names` never goes to the AI. Pass the masked lines to `score()`.

Bands on score: A ≥ 80, B 55–79, C 30–54, D < 30 or no text. Buckets per `handover/scoring.md` order. Reason format: `78 · B · 4/5 must-haves (no Kubernetes) · 7 years Java (5 asked) · 7/9 skills · 1/3 nice-to-haves`.

Tenant rules applied after scoring by core (`ats_core/ranking.py`, api builder), from tenant config, e.g.
`rules: [{when_fact: {kind: assessment, value.status: FAILED}, cap_bucket: good, never_rank_first: true, flag: assessment_failed}]`.

## Tenant config (`tenants/<name>.yaml`)

Fields: `id` (theme id used for `data-tenant`; carbon has none → `default`), `tenant_mode` (`with_hcm`|`standalone`), `ui` = SIL §5.2 `TenantUIConfig` (`shellLayout: rail|topnav`, `density: compact|comfortable`, `showCoreHcmChrome`, `showRecruiterFinOpsPopups`, `terminology: {job, unit, hiring_manager, ...}`, `brand: {productName, wordmark}`, `guestActions: [...]`), `adapters: [..]`, `rules: [..]`, `cost: {cold_batch_modal_usd: 0.25 | null, recruiter_cost_per_hour_usd, build_vs_buy: {...}}`, `roles: [...]`, `ai: {model, budget_usd}`, `employer_aliases: {...}`, `rls: {restricted_tiers: [...]}`.

## HTTP API (api builder implements, web builder consumes). JSON, cookie session `ats_role`.

| Method path | Body / query | Returns |
|---|---|---|
| GET `/api/health` | | `{ok, tenant_theme, commit, ai_mode}` |
| GET `/api/tenant` | | tenant UI config (no secrets): `{theme, tenant_mode, ui, cost, roles, adapters}` |
| GET `/api/tenant.js` | | JS that sets `document.documentElement.dataset.tenant` before paint (no attr for default) |
| GET/POST `/api/session` | `{role}` | `{role, roles}`; mock sign-in picks a role only. Default role `fde` |
| GET `/api/jobs` | | `[{id, title, unit, confidentiality, cv_count, band_counts:{A,B,C,D}}]` (RLS filtered) |
| GET `/api/jobs/{id}` | | `{id, title, unit, criteria, confirmed: true}` |
| GET `/api/jobs/{id}/ranked` | `?w_must=&w_years=&w_skills=&w_nice=&band=&min_score=&q=&include_bench=` | `{rows:[Row], weights, cost_usd: 0, cached: true, rule_version}` |
| POST `/api/jobs/{id}/estimate` | `{n_files}` | `{est_cost_usd, cold: bool, modal: bool}` |
| POST `/api/jobs/{id}/cvs` | multipart `files[]` | 202 `{run_id}` |
| POST `/api/jobs/{id}/demo-batch` | | 202 `{run_id}` (uploads the job's fixture batch server-side) |
| GET `/api/runs/{id}` | | `{id, status: queued|running|done|partial, total, done, cost_usd, items:[{cv_id, filename, stage: parsed|redacted|scored|failed, ingest: complete|partial|failed|needs_ocr}]}` |
| GET `/api/cvs/{cv_id}?job_id=` | | `Evidence` (below) |
| POST `/api/cvs/{cv_id}/override` | `{job_id, band, reason}` | `{ok}` |
| POST `/api/shortlists` | `{job_id, cv_ids}` | `{id, job_id, items}` |
| GET `/api/shortlists/{id}` | | `{id, job_id, items:[Row], links:[Link]}` |
| POST `/api/shortlists/{id}/links` | `{expiry_hours: 24|48|72, blind: bool}` | `Link {id, url, token, expires_at, blind, status}` |
| POST `/api/links/{id}/revoke` | | `Link` |
| GET `/api/guest/{token}` | | `{job_title, expires_at, blind, actions, profiles:[{ref, score, band, reason, evidence, removed, residual_pii_scan}], compliance:{masked_fields, pii_tokens_masked_count}}`; 410 expired/revoked |
| POST `/api/guest/{token}/answer` | `{ref, action, reason}` | `{ok}` |
| GET `/api/inspector/events` | `?after=<id>` | `[{id, ts, name, props, metric}]` |
| GET `/api/inspector/metrics` | | `{time_to_shortlist_s, cache_hit_rate, cost_per_run_usd, cost_per_eval_cached_usd, guardrail_catch_rate, override_rate, budget:{spent_usd, cap_usd}, roi:{minutes_saved, usd_saved}}` |
| POST `/api/inspector/kill` | `{ai_on: bool, reason}` (fde/admin) | `{ai_on}` |
| POST `/api/inspector/fault` | `{fault: null|"ai_timeout"|"low_confidence"}` (fde only) | `{fault}` |
| GET `/api/core/manifest` | | `{axes:[{axis, core_pct, adapter_pct, config_pct}], total_core_pct, units:[{path, axis, class}]}` |
| POST `/api/events` | `{name, props}` | `{ok}` (registry-checked, UI events) |
| GET `/api/candidates/{id}/locks` | | `{status, message}` (blind; never names another pod's client) |
| POST `/api/admin/reset` | (fde) | `{ok}` same as CLI `python -m ats_core.reset` |

`Row = {cv_id, candidate_id, display_name, score, band, bucket, reason, must_haves:[verdict], screened_by, flags:[...], source_type, ingest, lock?: {status, message}, overridden_band?}`. Flags include `prompt_injection`, `needs_ocr`, `assessment_failed`, `pod_lock`, `bench`, `duplicate`.

`Evidence = {cv_id, job_id, display_name, score: Score, extraction: {screened_by, model, cache_hit, cost_usd, fallback_reason}, lines:[{id, text}], masked_lines:[{id, text}], pii_counts, flags, original_band, overridden_band}`.

## Events (registry names; props always include `tenant`, `job_id`/`run_id` when known)

`cvs.uploaded`, `file.triaged`, `run.started`, `run.finished` (`cost_usd`), `ai.call` (model, tokens, cost, cache_hit, latency), `extraction.cached`, `pii.masked`, `cv.instruction_flagged`, `guardrail.shown` (`kind`), `ai.fallback` (`reason`), `ai.off`, `ai.on`, `fault.set`, `budget.held`, `band.viewed`, `list.filtered` (`cost_usd: 0`), `cv.opened`, `reason.opened`, `span.opened`, `ai_input.opened`, `band.overridden`, `shortlist.added`, `identity.hidden`, `guest.link_sent`, `guest.opened`, `guest.answered`, `link.revoked`, `inspector.toggled`, `core.viewed`, `outbox.sent`, `outbox.retry`, `pod.lock_warned`, `demo.reset`, `error.shown`.
Metric map: `time_to_shortlist` = first `cvs.uploaded` → `guest.link_sent` per job; `cache_hit_rate` = cached / all extractions; `cost_per_run` = sum `ai.call.cost` per run at `run.finished`; `guardrail_catch_rate` = `guardrail.shown` (pii, injection) over seeded cases; `override_rate` = `band.overridden` / `cv.opened`.

## Automated intake and integrity report (added 14 Dec, builders A = backend+fixtures, B = web)

**Purpose.** New applications arrive from a job board feed, not only from a person's upload. Screening flags CVs that try to game the screen. It shows a plain report for each flagged CV, and a person decides. **Wording rule:** never call a candidate "malicious" or "fraud". Say "Possible manipulation found", then name what was found and what the system did. AI gives evidence; people decide.

**Port and adapter.**
- `IntakePort.fetch_new(job_id) -> [{file, received_at, source_label}]` in `ports.py`.
- Mock adapter `adapters/jobboard_mock/`. It reads `fixtures/intake/<tenant>.json` (items per job) and returns the items not yet ingested for that job.
- Tenant yaml block: `intake: {enabled: true, source_label: "<shown name>"}`. A disabled tenant has no button and the endpoint answers 404.

**HTTP API.**
- `POST /api/jobs/{job_id}/intake/pull`. Roles: recruiter, fde, admin; a viewer gets 403.
  - Answer: `{run_id, received, already_ingested}`.
  - It runs the normal pipeline as one run, with `source_type: external_direct` and `source: "job_board"` on the document.
  - It counts as a human action. On live (`ATS_AUTOMATED_AI=off`) the AI client still refuses calls nobody asked for. The feed CVs are in `fixtures/ai_cache`, so a pull costs $0.
- `POST /api/jobs/{job_id}/intake/reset` (fde/admin): forgets ingested intake items, so the demo can be pulled again. `demo.reset` does this too.
- `GET /api/jobs/{job_id}/integrity`. Roles: recruiter, fde, admin.
  - Answer: `{flagged: [IntegrityRow], cleared: n, reviewed: n}`.
  - `IntegrityRow = {cv_id, display_name, score, band, status, findings, reviewed?: {decision, by, at, note}}`.
- `POST /api/cvs/{cv_id}/integrity/review` with body `{decision: "confirmed"|"cleared", note}`. Roles: recruiter, fde, admin. Emits `cv.integrity_reviewed`.
- `GET /api/runs/{id}` gains `flagged: n`.

**Data shapes.**
- `Row` and `Evidence` gain `integrity: {status: "clear"|"flagged", findings: [Finding]}`.
- `Finding = {kind, label, line_refs: ["p1 L12"], action}`.
  - `kind` is one of: `prompt_injection`, `hidden_text`, `keyword_block`, `skills_only`, `jd_echo`, `years_inconsistent`, `forged_reply`, `ai_unassessed`, `truncated`.
  - `ai_unassessed` (15 Dec): the AI read the CV and could not assess it (`fallback_reason` `refusal` or `low_confidence`). Label "The AI could not assess this CV, so it was scored by keyword rules and capped at 54. Check it yourself."
  - `truncated` (15 Dec): the 60k-character / 12-page AI input cap cut the CV and the AI scored it. Label "Only the first 60,000 characters reached the AI; the rest was not read". Flag only; the score is unchanged. `line_refs` holds the first line the AI did not read in full.
  - `label` is plain words, for example "Hidden instruction to the screening AI".
  - `action` is what the system did, for example "Held back from the AI", "Score capped at 69" or "Years counted from dated roles only".
- **Keyword fallback cap (15 Dec, `rules-2026.12.4`).** A `rules_only` row is shown at most 54 (top of Band C) when (a) `fallback_reason` is `refusal` or `low_confidence` (finding `ai_unassessed`), or (b) the AI was unavailable for everyone (`ai_off`, `ai_quota`, `budget`, `ai_timeout`, `ai_error`) and the CV has any integrity finding (reason "Keyword rules cannot weigh a CV with possible manipulation; capped at 54 until a person reviews it"; each finding's `action` ends "score capped at 54"). `Score.fallback_capped` is `ai_unassessed` or `manipulation`; `checklist_score` keeps the uncapped keyword score. A clean CV in degraded mode keeps its keyword score. `refusal` is a new `fallback_reason` (was `ai_error`); like `low_confidence` it is not re-scorable and not a degraded window. A fixture cache may record `unassessed: {key: reason}`, which a reset replays without a call.
- Findings are derived from the existing detectors and flags. A new detector is allowed only with tests and benign-lookalike checks (guard_eval benign must stay 100%).

**Events.**
- `intake.pulled` (`received`, `source_label`).
- `cv.integrity_flagged`: level `guard`, props `kinds`, summary "cv-12: possible manipulation (hidden instruction held back from the AI)". Metric `guardrail_catch_rate`.
- `cv.integrity_reviewed`: props `decision`.
- `run.finished` summary adds "N flagged for review" when N > 0.

**Settled 14 Dec, after the web build (97c4bf5):**
- `/api/tenant` returns `intake: {enabled, source_label}`.
- `Row.integrity` and `Evidence.integrity` carry `reviewed?: {decision, by, at, note}`.
- In `GET /integrity`, `cleared` counts CVs with status clear, and `reviewed` counts flagged CVs a person has decided.
- `runs/{id}.flagged` is set on the finished response.
- Pull roles are recruiter, fde and admin only.
- `line_refs` use the form "p1 L12", which maps to line id "p1.L12" in `Evidence.lines`.
- The benign lookalike's result is shown as it comes out, never special-cased.

## Deploy

rpi5 (arm64, 4 GB, shared with other stacks) via `ssh vadpc` then `ssh home-pi5`. Compose project `ats`. Services: `db-carbon`, `db-silico` (one Postgres per deployment), `api-carbon` (`ATS_TENANT=carbon`), `api-silico` (`ATS_TENANT=silico`), `proxy` (Caddy serving the one web build + routing by host), `cloudflared` (existing tunnel token; ingress sends all to `http://proxy:80`). Hosts: `ats-carbon.vad37.com`, `ats-silico.vad37.com`. CI on green `main` fast-forwards `live`; the node deployer pulls `live`.
