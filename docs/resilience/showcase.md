# Resilience review: the showcase (stage, jury ambush, numbers)

Red-team review, 14 Dec 2026, for the rehearsal (17–18 Dec) and the showcase (Sat 19 Dec: 15 min hard stop, then 10 min jury Q&A as Pragmati, Carbon Bank and Silico). Repo `main` at f9aff54. Live on all hosts: **3c90049** (`/api/health` on both tenants, checked today). Live probes: 14 GETs, User-Agent `showcase-redteam/1.0`, no writes, no AI calls. One offline run: `scripts/guard_eval.py --json` (mock AI).

This file does not repeat the 63 scenarios in `ai-cost.md`, `platform-ops.md`, `data-scoring.md` and `security-privacy.md`. Where a stage failure has its root cause there, the row points to it (for example `ops#13`) and adds only the stage part: what the jury sees, the line to say and the click.

Grades: **HANDLED** works on live today. **PARTIAL** works on the demo path, but a likely variant breaks it, or it works only on `main`. **NONE**: no defence or no honest answer today. Fix: S under half a day, M 1–2 days, L more. "Freeze" means it must land before 15 Dec 20:00. "Rehearsal" means a drill or a line, with no code.

## Read this first

1. **The AI is off on the day unless the owner acts.** The provider key hit its account limit at about 13:34 ICT on 14 Dec ("regain access on 2027-01-01", STATUS). The last real AI call in the Carbon ledger is 13:23 ICT (`/api/inspector/ai-calls`, 96 rows, all before the limit). Silico runs 4 and 5 (15:05 ICT) made 0 AI calls. `/api/health` still says `"ai_on":true`. Without a new key that has its own limit, every beat in the Aha path shows `Keyword Match`.
2. **What you rehearse is not what is live.** Degraded-mode banners, Inspector Health, re-score (d665db5) and the scoring-integrity fix (f9aff54) are on `main` only. GitHub Actions minutes are spent, so promote by hand: `scripts/ci-local.sh`, then push the sha to `live`, then `scripts/deploy_check.py`. Rehearse only against the sha that `/api/health` returns.
3. **The deck still quotes the retired prototype.** `641labs/.../deck-outline.md` (9 Dec) uses 63.4%/75.5% shared core, "49 CVs in 87 s for $0.0285", 32/33 golden cases and pragmati-demo.vad37.com. The live Inspector says 70.5%. A juror who reads the PDF next to the screen will see the mismatch.

## Summary

| Group | HANDLED | PARTIAL | NONE | Total |
|---|---|---|---|---|
| A. On stage | 1 | 8 | 4 | 13 |
| B. Ambush asks | 4 | 9 | 4 | 17 |
| C. Numbers | 0 | 5 | 2 | 7 |
| **All** | **5** | **22** | **10** | **37** |

## A. On-stage failures, in demo order

Stage order (walks.md "answer first"): ranked list → send → guest answer → back to batch drop → masking/injection/fallback → re-weight $0 → evidence → Inspector → Silico blind link → kill switch → shared core.

| # | Step · what breaks | L / I | Verified state | Grade | Fix (size, when) | Drill |
|---|---|---|---|---|---|---|
| A1 | **Every step · AI provider limit still active.** The answer-first list, evidence and cost beats all show `Keyword Match`. The Aha ("cited AI evidence") turns into a keyword demo | High / High | Above, item 1. Live si-java and cb-ccm rows are `rules_only` (data-scoring#1) | NONE | Owner: a separate demo key with its own spend limit (DECISIONS 14 Dec already says so) (S, freeze). Then `scripts/demo-reset.sh all` re-scores with the model | T-2 h: upload 1 unique TXT CV, then Inspector › AI calls shows `screened_by ai` with cost > 0. If it fails, use the A1 line on the card and tell the incident story (B12) |
| A2 | **Any step · rehearsed screens missing on live.** The presenter clicks `Health` or `Re-score with AI` and they are not there | Med / High | live 3c90049, main f9aff54; ops#6 | PARTIAL | Promote the freeze candidate (S, freeze). Write the stage sha on the card | At rehearsal, read `/api/health.commit` aloud before the first click |
| A3 | **Ranked list · stale or dirty data.** Live si-java has 14 CVs, 9 of them Band A (`/api/jobs`); the demo batch was dropped twice (runs 4–5). "Everyone is A" reads as grade inflation. A second drop on stage adds duplicates | High / Med | Reset exists, never timed (ops#7). Anyone can drop a batch (sec#1) | PARTIAL | None in code. Reset at T-2 h, then `seed_check` must be all `ok`. Nobody touches live after that | Reset, then count rows per job against seed; note the band counts on the card |
| A4 | **Batch drop · 5–40 s of silence while the cold batch scores** (E2 about 2.5 s a call median, 4 workers; worst case 41.5 s a CV, ai-cost#7) | Med / Med | Warm pages 0.23–0.37 s today | PARTIAL | Rehearsal only: a filler line (card). Drop the batch, then talk through the evidence of a preloaded row while it runs | Time 3 drops at rehearsal; if any goes over 20 s, `Inject AI timeout` becomes plan B |
| A5 | **Carbon cost modal · estimate is about 10× the actual.** The modal prices Haiku at $1/$5 per Mtok (`tenants/carbon.yaml:73-74`, README §3). The ledger uses $0.10/$0.50 (`extract.py:30`), which is Haiku 5.5's list price. 20 s later the Inspector shows a cost about 7× lower than the modal promised | High / Med | Both tables on main and live (ai-cost#14 found the drift; this row is the on-screen effect) | NONE | Set both yaml prices to 0.10/0.50 and fix README (S, freeze) | Drop 5 CVs on Carbon and compare modal $ with `runs.cost_usd` |
| A6 | **Masking / injection beat survives the outage.** Masking and the injection flag run in code before any AI call (`guard.py`), so `What the AI saw` and `Hidden instruction ignored` work with AI down | – / – | Design; guard_eval 292/292 offline | HANDLED | – | Show C-08 and S-04 even in keyword mode |
| A7 | **Re-weight $0 · proves nothing when no AI ran.** If every row is keyword, "$0 from cache" is trivially true, and a CFO juror will say so | High if A1 / Med | Depends on A1 | PARTIAL | Fix A1. Then say the cold cost line first and the $0 second | Inspector: point at the cold `ai.call` cost line before you move the slider |
| A8 | **Guest link · a juror opens it on a phone.** `web/src` has no `@media` rule; `.guest-body` is a fixed 2-column grid (`base.css:203`); the 40 px strip clips the Carbon text (about 100 chars). Static `<title>TalentFlow ATS</title>` (`web/index.html:6`): a Silico link unfurled in Slack, Zalo or iMessage shows the vendor name, against CDR §3.1 ask 3. A juror's answer overwrites the presenter's, because the latest answer wins (`app.py:338`) | High / Med | Code read; live index.html title checked | PARTIAL | One `@media (max-width:640px)` block (single column, strip `height:auto`) and a neutral static title (S, freeze) | Open the link on a real phone over mobile data. Paste it into Slack and Zalo and read the unfurl |
| A9 | **Projector, zoom, screen share.** Walks pass only at 1366×768 (Carbon) and 1440×900 (Silico) at 100%. A 1280×720 projector or 125% OS scaling gives horizontal scroll with the evidence pane open. Zoom or Meet downscales 13 px text until it cannot be read | Med / Med | No responsive rules (A8) | PARTIAL | Rehearsal: share one 1366×768 browser window, never the full screen; Ctrl+0 before you start | Ask the coach to read row 3's score and the Inspector cost aloud over Zoom |
| A10 | **Ops code, both ways.** No ops code exists today (no `OPS_KEY` in code). (a) If sec#1 or ops#15 lands, a fresh browser locks the presenter out of reset and kill. (b) If it does not, a juror browsing the public URL is `fde` and can kill AI or reset mid-demo (no-cookie GET `/api/inspector/metrics` returned 200 today) | Med / High | sec#1 NONE, ops#15 NONE | NONE | Land the passphrase (S, freeze). Keep it in a pre-signed-in browser profile and on paper, never on a slide | Fresh incognito: Inspector reset is refused. Presenter profile: it works |
| A11 | **Reset takes 60 s or more mid-demo,** or it leaves the PaySync lock or ERP clock set (ops#7b) | Med / Med | Never timed | PARTIAL | Rule: never reset on stage. If data looks wrong, switch job or tenant, or play the video | `time scripts/demo-reset.sh all` twice at rehearsal; write the time on the card |
| A12 | **Network drop mid-demo.** No video recorded, no local stack tried (ops#13) | Med / Total | ops#13 NONE | NONE | Record the 3–5 min silent video after a clean reset with AI on (S, before the 15 Dec 23:59 submission; it is also the async walkthrough) | 18 Dec: Wi-Fi off, play the video within 30 s |
| A13 | **Time overrun.** The walks.md stage order is 8 min. The spec window is 6:30 (2:30–9:00) and the deck plans 355 s. Overrun eats the ask | High / High | Not timed end to end on this build | PARTIAL | Cut to C-01, C-12…C-15, C-08, C-10/11, S-11, S-14/15, C-18 (about 5:30) (rehearsal) | Two timed runs; stop at 14:00 |

## B. Jury ambush asks and odd workflows

Checked against the live route list (`app.py`), `/api/tenant` on both hosts and the walks. "Line" is the honest answer in under 20 s.

| # | Ask | Live today | Grade | Line | Click | 1-line fix |
|---|---|---|---|---|---|---|
| B1 | "Upload my own CV now" | Works (PDF, DOCX, TXT; `parse.py:45-47`). Their real PII lands in a public demo DB with no delete route and goes (masked) to the provider | PARTIAL | "Yes. It is masked before the AI. There is no delete button yet, so I'll wipe it in tonight's reset. Or use this one I made: it has a hidden instruction in it." | Choose files → their file, or `jury-test.pdf` from the desktop | Keep a synthetic CV with injection, footer phone and a GitHub URL on the desktop (rehearsal) |
| B2 | "Change the must-haves live" | No criteria-edit or job-create route | NONE | "Criteria are confirmed at requisition setup; editing them re-reads every CV, which costs money, so it is not in this build. Weights change live for $0:" | Weights slider → Inspector `$0.00` | Criteria edit + re-assess (M, after; data-scoring#10) |
| B3 | "Turn off AI for Silico only, show Carbon still on" | Per-deployment kill (S-14/S-15). Under A1, Carbon "on" also shows keyword rows, so the proof is hollow | PARTIAL | "Two deployments, two switches. Silico off, Carbon untouched." | Silico Inspector › `Turn AI off` → Carbon tab › new CV | Fix A1 |
| B4 | "Show a Vietnamese scanned CV" | OCR not built; the scanned teller goes to `D · Manual Review Required`, never 0 (C-05) | PARTIAL | "Half of provincial CVs are scans. Today a person reads them; we never show a fake 0%. OCR is a core item in the data room's own §4 and is next." | cb-teller row → `Needs OCR or human read` | – |
| B5 | "1,000 CVs: how long, how much?" | Never run past 81 CVs (bench). Measured $0.000494 (Carbon) and $0.000553 (Silico) per cold CV (Inspector, today) | PARTIAL | "About $0.50 and about 10 minutes at 4 parallel reads. That is an estimate from measured per-CV numbers, not a run. The data room ceiling is $0.40 per 120; we measure about $0.06." | Inspector › metrics | One timed 120-CV run on live after A1 (S, about $0.06, freeze) |
| B6 | "Why is #2 not #1?" | Evidence shows points per part (must 50, years 20, skills 20, nice 10) with quotes; code scores, the model does not | HANDLED | "The model only says met, partial or not found, with line numbers. Code adds the points. #1 has the years line, #2 does not." | Row 1 then row 2, evidence pane | – |
| B7 | "What does the AI see, exactly?" | `What the AI saw` (C-07/08), counts line; flagged lines dropped before the prompt | HANDLED | "These masked lines and the criteria, nothing else. The prompt is a file in the repo." | Evidence › `What the AI saw`; repo tab `core/ats_core/pipeline/prompts/assess_v1.md` | – |
| B8 | "Prove the 50× cheaper claim" | $4.12 per run of 150 CVs = $0.0275 per CV (CDR §1.3) against about $0.0005 measured = 50–56×; about 150× under the $0.08/eval target | PARTIAL | "Our number covers model tokens only, measured on live today. The $4.12 also pays for embeddings, rerank and 3.1× reruns. So: about 50× on the line we replaced, not on total cost." | Inspector `Cost per CV (cold)` | Fix A5 first, or the modal shows only 5× |
| B9 | "A candidate asks to be forgotten" | No delete route; data-scoring#14, sec#10 NONE | NONE | "Not built. The design is a PII vault with crypto-shredding, so Decree 13 erasure does not break the SBV 7-year hash chain (CDR §2.1 ask 4). It is a pilot gate for Carbon." | – | – (L, after) |
| B10 | "Same candidate in two pods" | S-10: `Soft-Locked · other pod`, no client name. RLS has no pod dimension (sec#12) | PARTIAL | "The lock stops a double pitch and hides the other client. Pod-level row security is the pilot build, not this one." | si-go → Dao Minh Quan row | – |
| B11 | "Can a client VP forward the link?" | Yes: bearer token, answers anonymous, latest wins (`app.py:453`); 72 h; revoke gives 410; opens logged (`guest.opened`) | PARTIAL | "Yes, like an anyone-with-the-link doc. That is the trade for zero 403s. 72 hours, revocable, blind, every open logged. Named links with email OTP come in the pilot." | Shortlist page › `Revoke link` → reload guest (C-20) | – |
| B12 | "What happens when your API budget runs out?" | It happened 14 Dec. On live (3c90049): rows say `Keyword Match · AI error`, health says AI on, nobody was told. On main: banners per persona, ticket, guest disclosure, re-score | PARTIAL (main) / NONE (live) | "It happened on Monday, and nobody was told. So we built this:" (only if d665db5 is live) | Inspector › Health; Silico guest disclosure line | Promote main (A2) |
| B13 | "Where is the HCM in Silico?" | `tenant_mode standalone`, `showCoreHcmChrome false` (`/api/tenant`); Bench ERP instead of PeopleCore | HANDLED | "There isn't one, and that's the point: 0 HCM rows, the ERP is the source." | Silico top nav; `ERP Webhooks` | Neutral `<title>` (A8) |
| B14 | Scope traps: SBV credit engine, Zalo OA, SmartCA e-sign, fine-tuned Vietnamese LLM, HirePulse outreach | Not built, by design (CDR §4, §5.6) | HANDLED | "Annex B excludes the credit engine; we fix the 403 that was mislabelled as one. Zalo and SmartCA are adapters on the outbox port in phase 2. A fine-tuned model is unnecessary now that truncation is gone." | Architecture slide (ports) | – |
| B15 | CISO: "'Vietnam Sovereign VPC', show me" | Carbon UI label `Vietnam Sovereign VPC · RLS Active` (`tenants/carbon.yaml:26`, `strings.ts:51`). The host is a Raspberry Pi behind Cloudflare; the AI is the Anthropic API with no region pinned and no DPA | NONE | "That label is wrong for this demo and I'll own it: this is a demo host. In the pilot, Carbon starts with AI off until you sign the data terms." | Inspector › `Turn AI off` on Carbon | Relabel to `RLS active · demo host` (S, freeze) |
| B16 | Carbon: "Your ask says AI off for us, yet your demo sends our CVs to a model" | `carbon.yaml` has AI on with the cost modal; ask-memo §1 says Carbon AI off until the CISO signs | PARTIAL | "Correct: the pilot ships Carbon with this switch off. The demo shows what you would get once you sign." | Carbon Inspector › `Turn AI off` | Say it up front in the Carbon beat (rehearsal) |
| B17 | "Is that number real or mocked?" (any screen) | Health shows `ai_mode anthropic`, but under A1 every row is keyword; the outside systems (PeopleCore, PaySync, Bench ERP) are mocks | NONE | "Model calls are real; the bank and ERP systems are simulators on the same contract, labelled in the README." | Inspector status line | Add a `mock` chip on adapter screens (S, freeze) |

## C. Numbers the jury will challenge

| # | Figure (where quoted) | Measured? On screen? | Weak point a sceptic finds | Grade | Defensible line | Fix |
|---|---|---|---|---|---|---|
| C1 | Shared core **70.5%** (STATUS, README, Inspector, S-18) | Script output, 78 units; live `/api/core/manifest` returns 70.5 | Workflows axis is **56.2%**, under 60. LOC view says 93.3 (STATUS) and 93.4 (README). The CI gate fails *above* 75%, which invites "you'd fail the build for sharing more?" The units are self-classified (`shared-core.json`). STATUS lists tenant-id branching while the manifest shows 0 warnings | PARTIAL | "70.5% of 78 capability units, by the data room's own method (it lands at about 68%). Workflows are the weakest at 56%, because approvals and pod locks differ by client: that is config, not forks. Above 75% we'd be forcing one client's workflow on the other." | Align deck, fix 93.3 vs 93.4, refresh STATUS gaps (S, freeze) |
| C2 | Cost per CV: STATUS "about $0.0004"; Inspector $0.000494 / $0.000553; bench E2 $0.000519 per pair; README "$0.00068 (E1)"; deck $0.0006 / $0.000788 (old) | Yes, Inspector live | Five different figures across documents. The ledger drops usage on low-confidence replies (ai-cost#14), so the figure is understated. The modal disagrees (A5) | PARTIAL | "About five hundredths of a cent per CV per job, Haiku 5.5, measured on live." | One figure everywhere: the Inspector's (S, freeze) |
| C3 | Time to shortlist: Inspector **83 s** (Carbon) / **113 s** (Silico) | `cvs.uploaded` → `guest.link_sent`, from e2e robot walks | A robot clicked. It leaves out reading and deciding. The baseline is 40 h (Silico) / 7 days (Carbon shortlist), not comparable. It changes on every reset | PARTIAL | "System time on the critical path. The human part is what the pilot's week-7 gate measures." | One timed human walk with a classmate, or label it "machine path" (S, freeze) |
| C4 | Scorer vs silver: E2 Spearman 0.762, bands 0.833, wrong-role recall 0.798 (README, DECISIONS); STATUS says "pending" | Yes, `reports/silver-benchmark.md`, test split of 81 CVs, run once | One model's labels (Fable), not people. Bands 0.833 rely on the score-30 floor (0.647 without it). Worst JD 0.452 FAIL; wrong-role 0.80 vs 0.95 FAIL; Vietnamese bands 0.787 FAIL. README §6 still calls E1 the shipped scorer, but DECISIONS 14 Dec adopted E2 | PARTIAL | "Passes 2 of 4 targets on held-out CVs against model labels. The misses are wrong-role recall and the hardest job, which is why a person ticks every row." | Fix STATUS and README §6; show the FAIL rows yourself (S, freeze) |
| C5 | Guardrail catch rate **100%** (Inspector: 1/1 Carbon, 2/2 Silico) | Yes. Offline guard_eval today: 292/292 checks on 69 cases | Every case was written by us, so this is in-sample. The 9 Dec held-out test leaked 14 fields (pii-masking-options.md). README §10 still says guard_eval.py does not exist | PARTIAL | "100% on the 69 cases we wrote, not a held-out rate. An injection that got through still cannot set the band, because code does." | 20 held-out paraphrases written by someone else; quote that rate (S, freeze) |
| C6 | ROI: Inspector **$257 / $651 saved** | Computed (`metrics.py:50-56`) | Assumes 0 minutes of human reading per CV after AI. Carbon's 20 min and $43/h are flagged assumptions | NONE | Do not quote it. If asked: "a formula with flagged assumptions; the pilot measures it." | Subtract a review time per CV, or hide the $ (S, freeze) |
| C7 | Deck numbers from the old prototype (63.4%/75.5%, 49 CVs in 87 s, $0.0285, 32/33 golden, old URL) | Measured on a retired build | Do not match anything the live screens show | NONE | – | Re-source every deck number from STATUS and the Inspector before the 15 Dec 23:59 submission (S) |

Not claimed, and say so if asked: uptime or P95 against the data room's 99.90% / 450 ms (one Pi, no SLO measured); any hours-saved figure; any margin "we reach".

## Must land before the 15 Dec 20:00 freeze (in order)

1. A1: a demo key with its own limit, then reset; probe that `screened_by=ai`.
2. A2: promote `main` with `ci-local.sh` → `live` → `deploy_check.py`; tag `showcase-good`.
3. A5 + B8: prices 0.10/0.50 in both tenant files and the README.
4. B15: relabel the sovereign-VPC pill. A8: phone CSS and a neutral title. A10: passphrase.
5. C1–C7: one number per figure across deck, README and STATUS. Record the video after the fixes (A12).

---

## Presenter's recovery card (print it; times ICT)

Stage sha: `________` · reset time measured: `____ s` · ops passphrase: on paper, not on a slide · video: desktop + USB.

| If this happens | Say | Click |
|---|---|---|
| Rows show `Keyword Match` (AI limit) | "The model account hit its limit on Monday. Watch what the product does about it: every row says how it was scored, and nothing is ticked blindly." | Evidence › `What the AI saw` (masking still ran) → Inspector › Health |
| Cold batch is still scoring after 10 s | "This is the only paid step, about five hundredths of a cent per CV. Every re-sort after it is free." | Talk through row 1's evidence; come back to the drawer |
| Cost modal and Inspector disagree | "The modal is a deliberate upper bound; the Inspector line is what we paid." (until A5 is fixed) | Inspector cost line |
| Data looks wrong (extra rows, all Band A) | "Rehearsal data; this other job is clean." Never reset on stage | Switch job, or the other tenant |
| Page error, 502 or 1033 | "The demo box is at home; here is the same path recorded this morning." | Hidden appendix slide → video |
| Juror opens the guest link on a phone | "That is the zero-login page your Risk Committee gets. Please don't answer yet, it overwrites mine." | Carry on; revoke at the end (C-19) |
| Juror asks to upload their CV | "Sure, it is masked first. Or this one has a hidden instruction in it." | Choose files → `jury-test.pdf` |
| "Change the criteria live" | "Criteria are set at requisition; weights change live for $0." | Weights slider → `$0.00` event |
| "Silico off, Carbon on" | "Two deployments, two switches." | Silico Inspector `Turn AI off` → Carbon tab |
| "Why is #2 not #1?" | "Code adds points from quoted lines; the model never scores." | Row 1, row 2 evidence parts |
| "Vietnam Sovereign VPC?" | "Wrong label for a demo host. The pilot starts Carbon with AI off until your CISO signs." | Carbon `Turn AI off` |
| "Prove 50×" | "Tokens only, measured today, against the $4.12 line it replaces: about 50×." | Inspector `Cost per CV (cold)` |
| "Right to be forgotten?" | "Not built. Crypto-shred design keeps the SBV chain; it is a Carbon pilot gate." | none |
| "Can the VP forward it?" | "Yes, by design: 72 hours, revocable, every open logged." | `Revoke link` → reload guest = gone |
| "1,000 CVs?" | "Estimate: about $0.50 and 10 minutes. Measured per CV, not as a run." | Inspector metrics |
| "Is 100% guardrail real?" | "100% on cases we wrote. Code sets the band, so a slipped injection cannot." | none |
| "70.5% shared, but workflows 56%?" | "Approvals and locks differ by client; that is config, not forks." | avatar › Shared core |
| Running past 12:30 | Skip the kill-switch beat, go straight to the ask | Slide 12 |
| Locked out (passphrase) | "One second, I'm signing in as the operator." | Presenter browser profile |
