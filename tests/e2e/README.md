# End-to-end walks

Playwright (TypeScript) walks of the whole demo path, one per tenant. Each walk is a single test made of steps. A step retries once, takes a screenshot (`out/<tenant>/<step>.png`, gitignored; failures get `<step>-FAIL.png`) and never stops the walk. `out/<tenant>/results.json` lists pass/fail and the exact error per step.

## Run

```
scripts/e2e.sh local carbon      # builds web, brings up project ats-e2e-carbon (db + api + caddy, mock AI), runs the walk, removes it by name
scripts/e2e.sh local silico
scripts/e2e.sh local all
E2E_KEEP=1 scripts/e2e.sh local carbon   # leave the stack up (http://localhost:18081, silico 18082) to debug
scripts/e2e.sh live all          # READ-ONLY smoke of https://ats-carbon.vad37.com and https://ats-silico.vad37.com (GETs only)
ATS_CARBON_URL=... ATS_SILICO_URL=... scripts/e2e.sh live carbon
ATS_LIVE_COOKIE='...' ATS_GUEST_URL=... scripts/e2e.sh live carbon   # optional: login cookie for the jobs checks, an existing guest link
```

Against a stack that is already up: `cd tests/e2e && E2E_TENANT=carbon E2E_BASE_URL=http://localhost:18081 npx playwright test`.

Needs docker, node 22+, and `npx playwright install chromium` (the script does it). Local mode never prunes docker and uses mock AI.

Live is zero AI cost (`ATS_AUTOMATED_AI=off` on the node): `e2e.sh live` runs `scripts/live_smoke.py`, GET requests only. It checks the page loads, `/api/health`, `/deploy-version`, that the jobs list and the first ranked list render, and an existing guest link if `ATS_GUEST_URL` is set. It does no uploads, no resets, no kill-switch toggles and no AI. The full walks below run only locally with mock AI; they start with a reset, so the walk is deterministic.

## Step ids (from docs/ux/walks.md; inserts use the `05a` style)

| Carbon | What it proves |
|---|---|
| C-01 | Opens on the ranked list of `cb-ccm` after a reset |
| C-02 | Demo batch: the cost modal appears (Carbon only) with a dollar figure |
| C-03 | Confirming starts the batch (202) |
| C-04 | Batch completes (API run status and drawer) |
| C-05 | Credit Director in the top 3, Band A, 3+ quotes |
| C-05a | Scanned teller PDF is Band D, bucket `manual_review`, row says "Manual Review Required" and "Needs OCR" |
| C-06 | Evidence pane shows Source Span chips and quotes |
| C-07 | Every quote equals the CV line it cites (API) and the on-screen quote is a CV line |
| C-08 | "What the AI saw": placeholders present, no email or phone in the pane or in `masked_lines` |
| C-09 | Weight change re-sorts, response `cost_usd` 0, "$0.00" on the page, Inspector has the re-sort event, `list.filtered` in events |
| C-10a | Kill switch off: "AI Scoring Paused" banner and Keyword Match rows; back on removes the banner |
| C-10 | Fault low_confidence: a new unique upload is `rules_only`, `fallback_reason` low_confidence, row shows the fallback; fault cleared |
| C-12 | Exactly 3 rows ticked, send dialog open, 72h selected |
| C-13 | Review link created |
| C-14 | Link is active, expires in 71 to 73 hours |
| C-15 | Fresh browser context with no cookies opens the guest page, no login field, 3 candidates |
| C-15a | Guest approves a candidate (answer 2xx, badge shows) |
| C-19 | Revoke from the dialog |
| C-20 | Guest page shows expired/revoked, API 410 |
| C-18 | Inspector: `guest.link_sent` event, time to shortlist > 0 (API) and on screen, cost per run on screen, event lines are sentences (not JSON) |
| C-22 | Shared-core panel: per-axis rows, total core between 60 and 75% |
| C-21 | RLS: as `branch_manager`, `cb-cro` (exec_band_L9) is not listed, its ranked route and its CV return 403/404, the UI shows nothing of it |

| Silico | What it proves |
|---|---|
| S-01 | Opens on `si-java`, no Pragmati or HCM text |
| S-02 | Demo batch starts with no dialog in between (no cost prompt) |
| S-02b | Batch completes |
| S-02a | Principal Java Architect in the top 3, Band A, quotes |
| S-03 | Injection CV: `prompt_injection` flag, still scored (score under 50, not manual review), flag visible |
| S-03a | FAILED Codility: not rank 1, flagged, bucket not `best_fit` |
| S-05 | Weight change: re-sort at cost 0, re-sort event with `$0.00` in the Inspector |
| S-06, S-06a | Evidence quotes and quote equals CV line |
| S-04a | "What the AI saw" masked |
| S-14 | Kill switch off and back on |
| S-16 | Fault low_confidence fallback row |
| S-07, S-08, S-09 | Tick 3, create blind link, active, 72h, "Identity hidden" |
| S-11 | Fresh context: guest page without login; no `Pragmati`/`HCM`, no names, emails, phones, `github.com`/`linkedin.com` in the page or the API payload |
| S-12a, S-12b | Revoke; guest sees expired/revoked |
| S-13 | Inspector events and metrics (as C-18) |
| S-18 | Shared-core panel 60 to 75% |
| S-10 | `si-go`: Go/K8s engineer has `pod_lock`, lock message set, other pod's client ("Northwind") nowhere in the page, ranked JSON or `/locks` |

Not covered: S-15 (Carbon keeps AI on while Silico is off) needs both stacks at once; S-17 is the "back on" half of S-14; HEART persona reads are done by the persona testers from the screenshots.

## Files

`tests/walk.spec.ts` the walk, `lib/walk.ts` step runner, `lib/helpers.ts` API and Inspector helpers, `compose.e2e.yml` and `Caddyfile.e2e` the one-tenant stack (web build served by Caddy, `/api` proxied to the api).
