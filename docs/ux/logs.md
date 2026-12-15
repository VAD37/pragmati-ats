# Logs a human can read

Owner: logs designer. Every builder who emits an event, renders the Inspector Events tab, writes stdout logs or builds a Grafana panel follows this file. If code and this file disagree, this file wins; fix the code or tell the orchestrator. Sources: `docs/contract.md` (Events), `handover/HANDOVER.md` (metrics table), `handover/design-system.md` (D4, Inspector), `sources/pragmati_design_system_specification.md` §2.2, §2.3, §2.6, §4.4.

Why this file exists: the old event log listed raw dotted names, ids and zeros. Nobody on stage could say what happened or what it cost. From now on every event carries one plain sentence and its cost, and that sentence is the same in the Inspector, in `docker logs` and in Grafana.

## 1. Readers and what each gets in 3 seconds

| Reader | Where they look | Must get from one line in 3 s |
|---|---|---|
| FDE presenter on stage | Inspector drawer, 480 px, while talking | what just happened, to which CV, and whether it cost money, so they can narrate it without reading ids aloud |
| Jury on a projector, 3 to 8 m away | the same drawer, at low resolution | that AI calls cost cents, re-sorts cost $0.00, and guardrails fired. Icon shape and the cost column must read at a distance, with no colour needed |
| Engineer debugging | `docker logs api-carbon`, Grafana, the expanded line | the event name, run, CV, actor and raw props, one click (or one `jq`) away from the sentence |
| CFO Deal Desk checking cost | Inspector cost header, Grafana cost table | cost of this run against the $0.12 gate, cached cost per eval against $0.08, budget spent against the cap |

## 2. Line anatomy

One event is one line, in this order, left to right:

| Part | Rule | Example |
|---|---|---|
| Time | ICT `HH:MM:SS`, mono, tabular, `--prg-text-muted`. Hover shows ISO-8601 UTC (`2026-12-15T07:35:18Z`), per DS §2.6 | `14:35:18` |
| Level | icon + DS token colour on the icon and a 2 px left edge only. Text stays `--prg-text-primary` so it reads on a projector. `aria-label` carries the level word | see table below |
| Sentence | the `summary` field. Plain English, subject first, ≤ 90 characters, numbers with units, body font (not mono) | `AI read cv-12: 3,210 tokens in, 412 out, 2.3 s` |
| Cost | right-aligned, mono, tabular. Blank when the event has no cost | `$0.0041` |
| Metric tag | small neutral chip naming the HANDOVER metric the event feeds. Blank when none | `cost_per_run` |

Raw JSON (name, props, ids, actor) shows only after the user expands the line: mono, `--prg-text-mono`, inside the line, never as the line.

Levels (four only):

| Level | Icon | Colour tokens | Used for |
|---|---|---|---|
| `info` | filled dot | icon `--prg-text-muted` | normal steps and human actions |
| `cost` | `$` coin | icon `--prg-text-secondary`, cost figure bold | an AI call, a cache hit, a $0 re-sort, a run total |
| `guard` | shield | `--prg-info-solid` icon, `--prg-info-bg` on hover | a guardrail did its job: PII hidden, instruction flagged, identity hidden, budget hold |
| `warn` | triangle | `--prg-band-b-solid` icon, `--prg-band-b-bg` row tint (the DS Sev-2 amber used by `Partial Extraction`) | fallback, fault, failed file, retry, pod lock, error |

Lock modifier: `ai.off`, `budget.held` and an outbox item that gave up also match a Level 1 banner, so their icon and edge use `--prg-lock-solid` in place of the level colour. The level value stays `warn` or `guard`.

Cost format:
- Per event and per run: `$` + 4 decimals, never trimmed, so the column aligns: `$0.0041`, `$0.0210`, `$4.1200`.
- Cache hit or $0 re-sort: `$0.00 (cached)`. Rules-only fallback: `$0.00 (no AI)`. Mock AI: the mock figure + ` (mock)`.
- Budgets, caps and ladder targets: 2 decimals as the data room writes them: `$0.08`, `$0.12`, `$5.00`.
- Events that carry no cost store `cost_usd = NULL`, not 0, and show a blank cell. A column of `$0.0000` on every click is noise.

Sentence rules:
- Subject first: the actor (`Recruiter`, `FDE`, `Guest`, `Hiring manager` from tenant terminology) or the object (`cv-12`, `Run 3`, `AI`).
- Short refs only: `cv-12`, `run 3`, `cand-7`, `link 4`, `p.2 · L14`. Jobs by title, cut to 24 characters (`describe()` trims it further, with `…`, if the sentence would pass 90) (`Corporate Credit Manager`); fall back to the job id only if the title is missing.
- Never a filename. CV filenames hold candidate names (`bui-thanh-tam-credit-officer-retail.pdf`), and the Inspector is on a projector.
- Never a UUID, hash, exception text, enum value or model id in the sentence. Map enums to words (section 3); put the rest in the expand.
- Numbers carry units: `6 CVs`, `41 s`, `3,210 tokens`, `72 h`. Thousands separators. Durations under 60 s as `41 s`, longer as `3 min 12 s`.
- Cost sits in the cost column. The sentence repeats a dollar figure only on roll-ups (`run.finished`) and budget lines.

## 3. Sentence templates for every registry event

Placeholders: `{actor}` role label; `{cv}` = `cv-{cv_id}`; `{run}` = `run {run_id}` (`Run` at line start); `{job}` = job title ≤ 24 chars; `{n}` counts; `{usd}` cost in the format above. Cost column: `yes` = shows `cost_usd`; `$0` = shows `$0.00 (cached)` or `(no AI)`; blank = none. Metric = registry value after the fixes in `docs/ux/logs-review.md`.

Enum words. `ingest`: complete → `text complete`, partial → `partial text`, failed → `could not be read`, needs_ocr → `no readable text, needs a person`. `fallback reason`: ai_off → `AI is paused`, ai_timeout → `AI took too long`, ai_error → `AI returned an error`, low_confidence → `AI was unsure`, no_text → `no readable text`. `fault`: ai_timeout → `AI timeout`, low_confidence → `low confidence`. `guardrail kind`: pii → `Privacy`, injection → `Hidden-instruction`, budget → `Budget`, cost_modal → `Cold-batch cost`, ai_off → `AI-paused`. Outbox `kind`/port: placement/HireEventPort → `HCM hire sync` (Carbon) or `ERP sync` (Silico, from tenant terminology).

### Run lifecycle
| Event | Template → example | Level | Cost | Metric |
|---|---|---|---|---|
| `cvs.uploaded` | `{actor} dropped {n} CVs on {job}` → `Recruiter dropped 6 CVs on Corporate Credit Manager` | info | | time_to_shortlist (start) |
| `file.triaged` | `{cv} read: {pages} pages, {ingest}` → `cv-12 read: 2 pages, text complete` | info; warn if not complete | | |
| `run.started` | `{Run} started: {n} CVs for {job}` → `Run 3 started: 6 CVs for Corporate Credit Manager` | info | | |
| `run.finished` | `{Run} done: {n} CVs, {cached} cached, {calls} AI calls, {usd}, {s} s` → `Run 3 done: 6 CVs, 2 cached, 4 AI calls, $0.0210, 41 s`. With failures: `Run 3 done, 1 failed: 5 of 6 CVs scored, $0.0170, 44 s` | cost; warn if failed | yes | cost_per_run |

### AI calls and cache
| Event | Template → example | Level | Cost | Metric |
|---|---|---|---|---|
| `ai.call` (emit only on a real call) | `AI read {cv}: {tin} tokens in, {tout} out, {s} s` → `AI read cv-12: 3,210 tokens in, 412 out, 2.3 s`. Mock: `Mock AI read cv-12: …` | cost | yes | cost_per_run |
| `extraction.cached` | `{cv} scored from cache: no AI call` → `cv-9 scored from cache: no AI call` | cost | $0 | cache_hit_rate |
| `list.filtered` | `{actor} re-sorted {n} CVs from stored facts: no AI call` → `Recruiter re-sorted 24 CVs from stored facts: no AI call` | cost | $0 | cost_per_eval_cached |

### Guardrails
| Event | Template → example | Level | Cost | Metric |
|---|---|---|---|---|
| `pii.masked` | `{cv}: hid {n} personal details before the AI call ({kinds})` → `cv-12: hid 7 personal details before the AI call (name, email, phone)` | guard | | guardrail_catch_rate |
| `cv.instruction_flagged` | `{cv}: hidden instruction at {span} ignored; scored normally` → `cv-14: hidden instruction at p.1 · L14 ignored; scored normally` | guard | | guardrail_catch_rate |
| `guardrail.shown` | Server-side, right after its parent (`pii.masked`, `cv.instruction_flagged`, `budget.held`): fold into the parent line, no line of its own. From the UI: `{kind} guard shown to {actor}` → `Cold-batch cost guard shown to Recruiter` | guard | | guardrail_catch_rate |
| `ai.fallback` | `{cv} scored by keyword rules: {reason}` → `cv-12 scored by keyword rules: AI took too long` | warn | $0 | |
| `ai.off` | `{actor} paused AI on this site: {reason}` → `FDE paused AI on this site: demo of the kill switch` | warn + lock | | |
| `ai.on` | `{actor} turned AI back on` → `FDE turned AI back on` | info | | |
| `fault.set` | `{actor} injected a fault: {fault}. New CVs use keyword rules` / `{actor} cleared the injected fault` | warn / info | | |
| `budget.held` | `AI budget used: ${spent} of ${cap}. New CVs use keyword rules` → `AI budget used: $5.01 of $5.00. New CVs use keyword rules` | guard + lock | | budget |
| `identity.hidden` | `Identity hidden on the {job} shortlist: {n} details removed` → `Identity hidden on the Corporate Credit Manager shortlist: 14 details removed` | guard | | |

### Recruiter actions
| Event | Template → example | Level | Cost | Metric |
|---|---|---|---|---|
| `band.viewed` | `{actor} filtered to Band {band}: {n} CVs` → `Recruiter filtered to Band A: 4 CVs` | info | | |
| `cv.opened` | `{actor} opened {cv} ({score} · {band})` → `Recruiter opened cv-12 (78 · B)` | info | | override_rate (denominator) |
| `cv.file_opened` | `{actor} opened the original file of {cv}` → `Recruiter opened the original file of cv-12` (props: cv id, job id, mime; never the file name) | info | | audit |
| `reason.opened` | `{actor} read why {cv} scored {score} · {band}` → `Recruiter read why cv-12 scored 78 · B` | info | | |
| `span.opened` | `{actor} checked the quote at {span} in {cv}` → `Recruiter checked the quote at p.2 · L14 in cv-12` | info | | |
| `ai_input.opened` | `{actor} viewed the masked text the AI saw for {cv}` | info | | |
| `band.overridden` | `{actor} moved {cv} from Band {from} to {to}: "{reason≤30}"` → `Recruiter moved cv-12 from Band B to A: "led 3 SME audits"` | info | | override_rate |
| `shortlist.added` | `{actor} shortlisted {n} CVs for {job}` → `Recruiter shortlisted 3 CVs for Corporate Credit Manager` | info | | |

### Guest link
| Event | Template → example | Level | Cost | Metric |
|---|---|---|---|---|
| `guest.link_sent` | `{actor} sent a {blind} guest link for {job} ({h} h), {t} after upload` → `Recruiter sent a blind guest link for Corporate Credit Manager (72 h), 18 min after upload` | info | | time_to_shortlist (stop) |
| `guest.opened` | `Guest opened the {job} shortlist ({blind})` → `Guest opened the Corporate Credit Manager shortlist (blind)` | info | | |
| `guest.answered` | `Guest chose {action} for profile {ref}` → `Guest chose Request Interview for profile 2`. `{action}` is the tenant's label as shown on the bar | info | | |
| `link.revoked` | `{actor} revoked the guest link for {job}` | info | | |

### Outbox and adapters
| Event | Template → example | Level | Cost | Metric |
|---|---|---|---|---|
| `outbox.sent` | `{port} delivered: {what}` → `HCM hire sync delivered: cand-7 placed`. Duplicate: `… (already had it, ignored)` | info | | |
| `outbox.retry` | `{port} failed: {plain error}. Try {k} of {max}, next in {s} s` → `ERP sync failed: no reply. Try 2 of 5, next in 30 s`. Dead: `ERP sync gave up after 5 tries: no reply` | warn (+ lock if dead) | | |
| `pod.lock_warned` | `{cand} is interviewing in another pod: {status} lock, check before booking` → `cand-7 is interviewing in another pod: soft lock, check before booking`. Never name the other pod's client | warn | | |

### System
| Event | Template → example | Level | Cost | Metric |
|---|---|---|---|---|
| `inspector.toggled` | `{actor} opened the Inspector` / `closed the Inspector` | info | | |
| `core.viewed` | `{actor} opened the shared-core panel: {pct}% core` → `FDE opened the shared-core panel: 68% core` | info | | |
| `demo.reset` | `{actor} reset the demo data: {n} jobs reseeded` | info | | |
| `error.shown` | `{where} failed for {cv}: {plain}. Nothing else was lost` → `Reading failed for cv-15: the PDF is password-locked. Nothing else was lost`. Raw exception goes in props only | warn | | |

Names used in `handover/design-system.md` but not yet in the registry (`export.csv`, `ai.schema_rejected`, the "Later" screens' events): register them with a template in the same change. An event with no template is a review failure; the fallback `summary = name` exists only so emit never crashes.

## 4. Roll-ups and the cost header

Run roll-up. All events with the same `run_id` collapse into one line in the Events tab:
- While running: `Run 3 · 4 of 6 CVs · 1 cached · $0.0123 so far` (level info, cost column live).
- When done (the `run.finished` line): `Run 3 · 6 CVs · 2 cached · 4 AI calls · $0.0210 · 41 s`.
- Badges on the right of the roll-up count what is inside: `2 guards`, `1 fallback`, with their level icons. A guard or warn inside a run is never hidden by the collapse.
- Expand shows one sub-line per CV in time order: `cv-12 · 78 · B · AI · $0.0041 · 2.3 s` plus its guard and warn icons. Expand a CV sub-line to see its raw events.
- Events with no `run_id` (clicks, links, controls) stay as single lines.
- Repeated `list.filtered` lines within 10 s merge: `Recruiter re-sorted 24 CVs from stored facts: no AI call ×4`.

Cost header, pinned above the Events list (FDE and admin only; Silico recruiters never see it):

| Row | Shows | Example |
|---|---|---|
| This run | last run total, CVs, cached count | `This run  $0.0210 · 6 CVs · 2 cached` |
| Cached per eval | `cost_per_eval_cached_usd` against the $0.08 ladder line | `Cached per eval  $0.0000 · target ≤ $0.08 · under` |
| Per run | `cost_per_run_usd` against the $0.12 Deal Desk gate and today's $4.12 | `Per run  $0.0210 · Deal Desk gate ≤ $0.12 · under (was $4.12)` |
| Budget | spent / cap, bar | `Budget  $1.24 of $5.00 (25%)`; bar amber (`--prg-band-b-solid`) at ≥ 80%, lock at 100% |

`under` and `over` are printed words next to an icon; colour is never the only signal. A metric with no data shows `no data yet`, never `$0.0000`. The "50× cheaper" claim appears only beside the measured per-run figure.

## 5. stdout JSON and Grafana

stdout (one event = one line, `ensure_ascii=False`, no line breaks inside values). Field order is fixed so a human reading `docker logs` sees time, level and sentence first:

```json
{"ts":"2026-12-15T14:35:18+07:00","level":"cost","summary":"AI read cv-12: 3,210 tokens in, 412 out, 2.3 s","cost_usd":0.0041,"cached":false,"name":"ai.call","metric":"cost_per_run","tenant":"carbon","actor":"system","run_id":3,"job_id":"cb-ccm","cv_id":12}
```

- `ts` is ISO-8601 with the `+07:00` offset (ICT). The DB keeps `timestamptz`.
- `summary` is byte-for-byte the string stored in the DB and shown in the Inspector. One `describe()` makes it; the web never rewrites it.
- `cost_usd` is `null` for events with no cost; `cached` is `true` only on cache hits and $0 re-sorts.
- No props blob on stdout by default; `ATS_LOG_PROPS=1` appends `props` last for debugging. Props never hold CV text, names, emails or filenames.
- Non-event logs (uvicorn access, startup) stay plain text and are not mixed into this format.

Grafana tables use the Inspector columns in the same order: Time (ICT, dashboard timezone `Asia/Ho_Chi_Minh`), Level (value mapping to the icon word), What happened (`summary`), Cost (USD, 4 decimals, blank for null), Metric. Event name, run, CV and actor sit in hidden columns or the row detail. Cost panels use the section 4 header rows and the same targets ($0.08, $0.12, budget cap).

## 6. Anti-patterns: reject in review

| Reject | Example of the bad line | Write instead |
|---|---|---|
| Raw dotted name as the only text | `guardrail.shown` | `cv-12: hid 7 personal details before the AI call (name, email, phone)` |
| Enum or raw value in the sentence | `Fault injection set to ai_timeout`; `Guardrail shown: pii` | `FDE injected a fault: AI timeout. New CVs use keyword rules` |
| Unlabelled numbers | `Run 3: 6 2 4 0.021 41.2` | `Run 3 done: 6 CVs, 2 cached, 4 AI calls, $0.0210, 41 s` |
| UUIDs, hashes, outbox ids | `Message 9f2c1e7a-… delivered` | `HCM hire sync delivered: cand-7 placed` |
| Filenames or names | `AI read bui-thanh-tam-credit-officer-retail.pdf` | `AI read cv-12: …` |
| Cost missing on an AI line | `AI read cv-12` with a blank cost cell | cost column `$0.0041`, or `$0.00 (cached)` |
| `$0.0000` on events that cost nothing | every click shows `$0.0000` | blank cost cell (`cost_usd = NULL`) |
| Trimmed or ragged costs | `$0.004`, `$0.0041`, `$0.02` in one column | `$0.0040`, `$0.0041`, `$0.0200` |
| UTC with no zone, or UTC on screen | `07:35:18` (UTC, unmarked) | `14:35:18` ICT on screen; `2026-12-15T07:35:18Z` on hover |
| Exception text as the message | `Error: psycopg.errors.UniqueViolation: duplicate key…` | `Saving failed for cv-15: already uploaded. Nothing else was lost` |
| Passive, subject-less sentence | `CV 12 opened` | `Recruiter opened cv-12 (78 · B)` |
| Two lines for one fact | `ai.call` (cache hit) plus `extraction.cached` | one `extraction.cached` line |
| Colour as the only level signal | red text, no icon | icon shape + level word in `aria-label` |
| Sentence over 90 characters, or wrapping | `AI read … with claude-haiku-4-5: 3,210 in / 412 out tokens, $0.0041, 2.3 s` | model id goes in the expand |

Review check: `pytest core/tests -k describe` must render every registry name with sample props and assert ≤ 90 characters, no dotted event name, no filename extension, no 8+ hex run, and a non-null `cost_usd` on `ai.call`.
