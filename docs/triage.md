# Triage: prototype vs final submission and deck needs

Read 14 Dec against repo head 59fa4e0 plus the builders' uncommitted work (core API, web screens, adapters, bench). Sources: brief `requirements.md` (§4 B/C, §7, §9), Clean Data Room v2.0 (CDR), assignment 07 files (checklist, ux-baseline, numbers-ledger, plan, persona-review-v3), `handover/*`, `docs/contract.md`. Clinic documents win. Internal deadline is URLs live 15 Dec 20:00; the brief's cutoff is 15 Dec 23:59 GMT+7. Status "in progress" means code exists in the working tree but is not committed, deployed or tested live; "planned" means named in contract or handover only.

Owner key: ENG = engineering; OWN = owner (deck, email, video).

| Requirement | Source § | Status | Evidence | Owner | Pri |
|---|---|---|---|---|---|
| Two live HTTPS URLs, no local setup | brief §3, B | planned | `STATUS.md` says "not deployed"; compose, Caddy, deployer, CI exist (3d8ea0e) | ENG | P0 |
| One-command demo reset, deterministic fixtures | B1, §9.7 | in progress | `core/ats_core/reset.py`, `scripts/demo-reset.sh` (SSH wrapper only), `fixtures/seed/*.json` | ENG | P0 |
| Aha path runs end to end with no broken links | B1 | in progress | API routes in `app.py`; screens in `web/src/core/screens/`; no walk test yet | ENG | P0 |
| Walk test of the whole path on both URLs (upload, rank, re-sort, shortlist, guest link, answer), timed | B1, §9.7, checklist B1a | MISSING | no `tests/` dir, no browser walk in CI; contract lists only pytest and vitest with mock AI | ENG | P0 |
| Clean Data Room fixtures (§5.4 list) | B1, CDR §5.4 | done (fixtures); in progress (seed into DB) | `fixtures/README.md` table covers 12-year director, scanned teller, exec_band_L9 req, white-font injection, FAILED Codility, 2 bench, Go/K8s dual pod, agency duplicate; `fixtures/check.py` | ENG | P0 |
| Deterministic 0-100 score, band, reason, real quotes | B1, CDR Ask 02, 18 | done (code) | `pipeline/score.py`, `rules.py`, `test_pipeline.py`; `fixtures/expected/*.json` | ENG | P0 |
| Silver benchmark run and write-up | scoring.md, deck | in progress | `bench/split.py`, `bench/criteria/jd-*.json`; no run script or report yet; 98 of 250 CVs labelled (DECISIONS) | ENG | P1 |
| 60-75% shared core, measured, per axis, in CI | M1, B2, §9.1 | in progress | `shared-core.json`, `scripts/shared_core.py`; `shared-core.report.json` shows 4 axes at 0 LOC and base UI at 78.8% (above 75%) | ENG | P0 |
| Shared-core panel on screen | B2, handover | in progress | `CorePanel.tsx`, `/api/core/manifest` | ENG | P1 |
| Cold recount of shared core by a reviewer before freeze | handover DoD | planned | named in HANDOVER.md only | ENG | P1 |
| Pragmati DS v2.0 on Carbon | B2 | in progress | `web/src/core/styles/tokens.css`; `handover/design-system.md` | ENG | P1 |
| Silico DS by tokens only, no Pragmati or HCM chrome | B2, CDR Silico Ask 19 | in progress | `web/src/tenant/silico.css`, `Wordmark.tsx`, `tenants/silico.yaml` | ENG | P1 |
| Live JSON telemetry visible on screen, each event mapped to a metric | B3, §9.6 | in progress | `telemetry/registry.py`, `events.py` (DB row plus one JSON line to stdout), `Inspector.tsx`, `/api/inspector/*` | ENG | P0 |
| Five metrics computed (time to shortlist, cache hit, cost per run, guardrail catch, override) | handover | in progress | `core/ats_core/metrics.py` | ENG | P0 |
| UX satisfaction signal (E-E-S satisfaction, HEART happiness: ease 1-5 on the reason) | A2b, ux-baseline S5 | MISSING | no `rating.given` in registry; ux-baseline expects it | ENG | P1 |
| Timed Aha walk with baselines per step (E-E-S table) | A2b, ux-baseline §1 | MISSING | events exist; no walk harness, no step timing output; ux-baseline lists baselines as "unmeasured" | ENG measures, OWN writes slide | P1 |
| Active guardrail: PII masked before the LLM, "what the AI saw" | B4, CDR Silico/Carbon | in progress | `pipeline/mask.py`, `ai_input.opened` event, `EvidencePane.tsx` | ENG | P0 |
| Guardrail: prompt-injection catch on white-font CV, scored normally | B4, CDR Silico Ask 13 | in progress | `pipeline/guard.py`, `parse.py` hidden_spans, fixture `ha-minh-triet-appsec-engineer.pdf` | ENG | P0 |
| Adversarial eval corpus with a held-out set | lessons.md Keep | MISSING | old repo had `guard_eval.py`; nothing in new repo | ENG | P1 |
| Graceful fallback (timeout, error, low confidence) to rules-only | B4 | in progress | `extract.py` fallback_reason; `/api/inspector/fault` | ENG | P0 |
| Per-tenant kill switch, visible live | B4, §9.6 | in progress | `/api/inspector/kill`, `ai.off` event | ENG | P0 |
| Show "Silico off, Carbon still on" in one view | B4, brief §8 | MISSING | deployments are separate (contract: one API per tenant, two DBs); Inspector only sees its own tenant, so the proof needs two tabs | ENG | P1 |
| Spend cap per tenant and cost endpoint | lessons.md, A3a | in progress | `ai.budget_usd_env`, `budget` in metrics, `budget.held` event | ENG | P1 |
| Cost ladder shown: cold batch, $0 re-sort, per-eval, per-run | CDR §5.3, Deal Desk gate | in progress | `list.filtered` cost_usd 0, `cost_per_eval_cached_usd`, `/estimate` modal | ENG | P0 |
| Cost measured on a real run on the live URL (real model, 120 CVs) | CDR §1.1, ledger M1/M2 | MISSING | no cost script or report; `ai.model` haiku configured, no recorded run in repo | ENG | P0 |
| Silico: 1-click server redaction, residual PII PASS | CDR Silico Ask 05, 12 | in progress | `pipeline/redact.py`, guest `compliance` field | ENG | P0 |
| Silico: multi-pod blind soft/hard lock | CDR §5.1 | in progress | `locks.py`, `/api/candidates/{id}/locks`, `/api/submittals/{sid}/status` | ENG | P1 |
| Silico: Bench ERP intake, 01:00-01:30 lock, 409, outbox retry | CDR Silico Ask 07, 15 | in progress | `outbox.py`, `adapters/bench_erp/` (stub only in git), Inspector `outbox.*` events | ENG | P1 |
| Silico: FAILED Codility never first | CDR §5.4 | in progress | `ranking.py`, `tenants/silico.yaml` rules | ENG | P1 |
| Silico: duplicate agency submission flag | CDR Silico Ask 09 | in progress | fixture present; `duplicate` flag in contract | ENG | P2 |
| Carbon: 12-year director ranks top with citations (fixes 39% vs 85%) | CDR Carbon Ask 02 | done (fixture), in progress (live) | fixture `nguyen-thi-lan-anh-...pdf`, expected A 85-100 | ENG | P0 |
| Carbon: scanned teller shows Band D "needs OCR or human read" | CDR Carbon Ask 09 | in progress | `parse.py` needs_ocr; real OCR is a Should | ENG | P1 |
| Carbon: role isolation (exec_band_L9) with a test | CDR Carbon Ask 13, CISO veto | in progress | `tenants/carbon.yaml` rls; `db/`; no isolation test found in `core/tests/` | ENG | P1 |
| Carbon: salary edit after Risk sign-off re-freezes the offer | CDR Carbon Ask 07/20 | planned | `adapters/matrix_approval` stub; handover marks it Should | ENG | P2 |
| Carbon: 1366x768 layout, VDI autosave | CDR Carbon Ask 07, B2 | MISSING | tokens mention VDI-safe flat elevation; no viewport check, no autosave | ENG | P2 |
| Tokenized guest link, 72 h, revocable, no login, 0% 403 | CDR Carbon Ask 05, Silico Ask 19 | in progress | `guest.py`, `Guest.tsx`, `/api/links/{id}/revoke` | ENG | P0 |
| Repo README: shared-core split, API assumptions, mocks, tests, eval scripts | C | MISSING | no `README.md`; `docs/` holds only `contract.md` | ENG | P1 |
| Screenshots of each screen, both tenants, plus Inspector JSON, for the deck | deck, plan §D | MISSING | no capture script; deck-outline expects stills and a silent 3-5 min backup video | ENG (script, stills), OWN (video, slides) | P0 |
| STATUS.md with URLs, commits, click path timings, metric numbers (12:00 and 20:00 15 Dec) | HANDOVER Reporting | planned | `STATUS.md` is the 14 Dec stub | ENG | P0 |
| Build-vs-buy anchors in app (HirePulse $75K, internal $2K/month, ROI line) | CDR §5.5, B | in progress | `tenants/*.yaml` `build_vs_buy`, `metrics.roi` | ENG numbers, OWN slide | P1 |
| Impact statement chain with measured leading metric | §4A.3 | in progress | `time_to_shortlist_s`, `roi` | ENG measure, OWN equation | P1 |
| Scope traps (Annex B: credit engine, FX CRM, blacklist, Week-3 launch) | CDR §5.6, qa-bank | not a build item | `handover/requirements.md` says "Ambush asks: deck, owner" | OWN | P1 |
| Deck, submission email, subject line, commitment sentence, coordinator address | §7 | not engineering | checklist says owner | OWN | P0 |
| Silent backup video of the Aha path (hidden appendix) | §9.7, deck-outline A2 | not started | none | OWN (ENG supplies a clean reset and the click path) | P0 |
| Q&A cheat sheet (3 lenses), rehearsal booking 16 Dec | §9.6, §6.3 | not engineering | qa-bank drafts | OWN | P1 |
| Closed-loop plan (telemetry plus voice, inner/outer) | A2c | not engineering | ux-baseline §3 | OWN | P2 |

## Gaps in the handover

- Telemetry stack: the pack drops Grafana (DECISIONS 14 Dec) and relies on the Inspector. That is allowed by the brief (B3 accepts a debug drawer). The build already prints one JSON line per event to stdout with a plain-language `summary`, so `docker compose logs` is readable. Missing: nothing keeps the Inspector's events after `demo.reset`, no log-tail command is documented, and no one has checked that the Pi's container logs rotate. Add one line to the README: how to tail logs per tenant.
- AI and run cost visibility: events carry `cost_usd`, and `/inspector/ai-calls` and `/runs` exist. Two problems. First, `cost_per_eval_cached_usd` is computed as cost of `list.filtered` over CVs re-sorted, which is always 0 by construction. The CDR's `$0.074` and `<= $0.08/eval` is a different unit (a workflow run with top-12 LLM scoring, tiered with a local reranker). Ledger M2 already warns against putting the two side by side. The deck must quote: "re-sort $0.00, measured", and "first read about $X per CV, measured on the live URL", and cite the CDR $0.34 cold batch and $0.023 per run as the data room's target. Second, the contract's claim "a cold batch always passes the $0.25 line" does not hold for the demo batch: the demo batches are 4 to 6 CVs at about $0.0035 each by the tenant price config, so the Carbon modal will not appear unless the estimate is raised or the presenter uploads about 70 CVs. Decide how the cost-prompt moment is shown (the modal is a Pragmati DS requirement for Carbon only; Silico must never show it).
- CDR §5.3 describes a tiered path (BM25, local `bge-reranker`, LLM on top-15) and a Redis SHA-256 cache. The build reads every CV once with the LLM and caches in Postgres (DECISIONS: no Redis). That is cheaper to run and honest if the deck says so. Do not claim the reranker tier.
- Persona and next-step clarity: handover lists screens but no per-screen "what do I do next" rule, no hiring-manager or Risk Committee reviewer script, and no candidate persona (brief names Recruiters, Hiring Managers, Candidates; checklist A2a says the candidate side is thin). There is no `rating.given` event, so E-E-S satisfaction and HEART happiness cannot be measured. The persona-tester and UX owner agents should run cold on screenshots once the screens exist; they have not.
- End-to-end demo path test: contract and CI run pytest with mock AI and vitest only. Nothing walks the real path on the live URL, times each step, or checks the five metrics after the walk. The old repo had checker walks (`tests/CLAUDE.md`); none were carried over. Persona review v3 names "Carbon Aha path unwalked" as the main FDE-dimension risk.
- Numbers the deck must quote: the handover asks for metric values in STATUS.md but no script produces them. Needed: shared-core split per axis from CI output, scorer agreement on the test split, cost per CV and per run on a real run, time to shortlist from a timed walk, guardrail catch rate against `seeded_guardrail_cases` (the setting that sets the denominator must be filled by the seed, or the rate is 1.0 on any single catch).
- ROI line: `manual_minutes_per_cv: 5` and `recruiter_cost_per_hour_usd: 15` in `tenants/carbon.yaml` have no source. The ledger's only sourced figure is 30 minutes per CV to anonymize by hand (clinic account, one person) and the CDR's 20-40 minutes. Use CDR figures, label the rate as a tenant setting, or the CFO persona will flag it (v3).
- Shared core: `shared-core.report.json` currently shows 4 of 5 axes at 0 LOC and base UI at 78.8% core, which is above the 75% cap. The brief's target is 60-75%; reporting above 75% invites "your adapters are hollow". The manifest must count adapters, tenant config and theme honestly across all five axes before freeze. The CDR reference split is about 68/16/16.
- The brief's deadline is 23:59 on 15 Dec; the handover sets 20:00 for the URLs. That is fine, but the owner still has deck, video and email in the last four hours and needs STATUS.md and screenshots by 12:00 to 15:00.
- Carbon coverage thinner than Silico: handover marks Carbon OCR, salary-freeze, VDI autosave, 1366x768 as Should. The CDR's Carbon pillar B (retiring `v14.xlsm`) is largely off the screening path. Say so in the deck as Phase 2 scope; do not let the demo claim them.
- Per-tenant kill switch with two deployments: the brief wants "independent control across clients". The proof is two tabs. A single Inspector line showing both tenants' AI state would make it self-evident in 60 seconds (brief §9.6).
- Silver benchmark: scoring.md says run it once the demo path is green; only 98 of 250 CVs are labelled. The write-up must say "labels are one model's judgement" and report on what exists.

## Numbers the deck needs

| Number | Where measured | Status |
|---|---|---|
| Shared core % per axis and total (target 60-75%, data room reference ~68%) | `scripts/shared_core.py` in CI, shown in `CorePanel`, cold recount by reviewer | in progress; report currently 4 axes empty and 78.8% on base UI |
| Time to shortlist (upload to guest link), per batch | `metrics.time_to_shortlist_s` from a timed walk on the live URL | in progress; no walk |
| Re-sort cost $0.00 and cache hit rate on re-filter | `list.filtered`, `cache_hit_rate` in Inspector | in progress; per-eval definition needs the unit note above |
| Cost per CV and per run, cold, real model (compare CDR $0.34 per 120-CV cold batch, $0.08 per eval, $0.12 per run gate) | `run.finished` cost on a 120-CV real batch on the live URL; `ai-calls` table | MISSING |
| Cost saved vs $4.12 per run baseline | same run; baseline from CDR, caveat: ledger row 6 says unit is disputed | MISSING |
| Guardrail catch rate (PII and injection, seeded cases) | `metrics.guardrail_catch_rate`; need the held-out adversarial run | in progress; held-out set MISSING |
| Override rate (trust proxy) | `band.overridden` over `cv.opened` | in progress; needs walk traffic |
| Satisfaction (ease 1-5 on the reason) | needs `rating.given` event | MISSING |
| Scorer band agreement and 38%-vs-85% case on the real fixtures | `bench/` run on the test split; `fixtures/expected/*.json` check on live | in progress; run script MISSING |
| Fallback proof (fault injected, rules-only score returned, event fired) | Inspector, `ai.fallback` | in progress; no recorded run |
| Kill switch proof (Silico AI off, Carbon on) | two Inspectors or one combined view | in progress |
| Silico JD-to-shortlist 40 h -> <= 3.5 h, Carbon screening 6 -> 2 days | CDR §3.3, §2.3 baselines; our side is the measured walk (minutes) | baseline sourced; ours MISSING. Ledger rule: quote measured minutes as a run, not as the 3.5 h result |
| ROI per requisition (minutes saved x rate) | `metrics.roi` | in progress; inputs unsourced (see gaps) |
| Build vs buy: HirePulse $75K/yr, internal $2K/month vs $135K ACV | CDR §5.5; `tenants/*.yaml` | sourced; owner slide |
| API latency P95 against 450 ms target | not measured anywhere | MISSING; P2, say "not measured" if asked |
