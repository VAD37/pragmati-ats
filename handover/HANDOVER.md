# Handover: rebuild the Pragmati ATS prototype

```text
You own the engineering of the Pragmati ATS prototype until the freeze. Build it in a new private
repo on a fresh server install. The old repo https://github.com/VAD37/pragmati-ats-prototype is
reference only: do not copy code; reimplement.

Deadline: two hosted, working URLs (Carbon Bank, Silico) by Tue 15 Dec 2026 20:00 GMT+7.

Read /Users/vad/projects/pragmati-ats-prototype/HANDOVER.md, then each file under "Read first", in
order. The 12 Dec clinic documents override anything older, the old repo included.

Choose your own agents, models and plan. Decide, log each decision in your repo, and do not ask the
owner routine questions. Report back as HANDOVER.md "Reporting" says.
```

## Goal and owners

One new ATS product, deployed twice from one shared core package. Carbon Bank gets the ATS with the HCM module; Silico gets a detached, white-label ATS. Each deployment has its own URL and database and reads its tenant from deploy config at boot. Both show brief criteria B1 to B4 live. Timeline (GMT+7): URLs live by Tue 15 Dec 20:00, then freeze (fix only what breaks the demo path). The owner emails the submission by 23:59. Rehearsal is 17 to 18 Dec, the showcase Sat 19 Dec.

You own all engineering: code, tests, CI, deploy, server setup, telemetry, guardrails, the design-system implementation, the Silico deployment and the scoring engine. The owner owns the deck, the submission email, the delivery report, the rubric self-scores and the backup video; you supply their numbers and screenshots. Keep briefs plain and short. Give each AI-written doc two reviewer or persona loops and a humanizer pass. Default stack: Python FastAPI, Postgres, React with Vite and TypeScript. It worked in the old build; change it only if you log why. Real AI runs on both demo URLs; tests and CI use mock AI.

## Day-one inputs

- The pack: this file, `handover/` and `silver/` in /Users/vad/projects/pragmati-ats-prototype. The owner commits them before handoff.
- Copy into your repo's `sources/`: the brief at /Users/vad/projects/641labs/assignments/07-final-showcase/requirements.md, and from /Users/vad/projects/641labs/docs/session-notes/clinic-2026-12-12/ the Clean Data Room v2.0, both design system specs and both preview HTML files.
- Silver labels and CV pool: local only, at /Users/vad/projects/pragmati-ats-prototype/.agents/local/silver/ (`labels.jsonl`, `pool.jsonl`, `jds/`). They hold real CV text. Never commit them.
- From the owner: the server host and SSH access (a fresh install; the rpi5 through the jump host is fine hardware), the domain and a Cloudflare tunnel token, `ANTHROPIC_API_KEY`, and the AI budget cap.

## Read first

Start screening work with the [screening brief](screening-brief.md). Its strict per-run limit supersedes the earlier Sonnet pilot proposal.

1. [handover/product.md](handover/product.md): the product, users, demo path, shape, cost, glossary.
2. [handover/requirements.md](handover/requirements.md): the impact statement, five screens, must and should.
3. [handover/scoring.md](handover/scoring.md): the 0 to 100 scorer, bands, benchmark.
4. [handover/design-system.md](handover/design-system.md): Pragmati DS v2.0 and Silico DS v1.0 in code.
5. [handover/lessons.md](handover/lessons.md): what to keep and avoid from the old build.
6. [silver/README.md](silver/README.md): the labelled CV benchmark and its scripts.

## Metrics the events must feed

| Metric | Measured from | Framework |
|---|---|---|
| `time_to_shortlist` | `cvs.uploaded` to `guest.link_sent` | E-E-S efficiency, HEART task success |
| `cache_hit_rate` | cached extractions over all extractions | E-E-S efficiency, cost ladder |
| `cost_per_run` | summed AI call cost at `run.finished` | cost ladder |
| `guardrail_catch_rate` | `guardrail.shown` (PII, injection) over seeded cases | E-E-S effectiveness |
| `override_rate` | `band.overridden` over CVs opened | HEART happiness (trust) |

## Definition of done

- Both URLs serve HTTPS and run the product.md demo path end to end on Clean Data Room fixtures (build them from data room v2.0 §5.4 `clean_seed_fixtures_v2.json`; never seed the silver CVs). Carbon uses Pragmati DS; Silico uses Silico DS with no Pragmati or HCM chrome.
- Every CV gets a 0 to 100 score, a band, a one-line reason and real quotes. The silver benchmark is written up as scoring.md asks.
- The Inspector shows live events, the metrics above, cost per run, the kill switch and fault injection.
- CI runs the shared-core check (60 to 75% across five axes; no client name in core) and is green on `main`. Only a green commit deploys. One command resets the demo data per URL. Before freeze, a reviewer agent recounts the shared-core manifest cold.
- The README covers brief criterion C: shared-core split, API contract assumptions, each mock and how to run it, critical-path tests, eval scripts. No secrets in git.

## Reporting

Keep `STATUS.md` at your repo root, updated by 15 Dec 12:00 and 20:00 GMT+7. It holds both URLs with the commit each serves, the demo click path with timings, the metric numbers (shared-core split per axis, scorer results, cost per CV and per run), what is mocked or broken, and your decisions with one line of why each.
