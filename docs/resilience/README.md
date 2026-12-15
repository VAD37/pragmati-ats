# Resilience: what breaks, and how well the ATS copes

Merged 14 Dec 2026 by the synthesizer from `ai-cost.md` (AI-), `data-scoring.md` (DS-), `security-privacy.md` (SEC-), `platform-ops.md` (OPS-) and new synthesizer scenarios (X-). Detail and file:line for each id live in its domain file; this page is the index. Second merge pass (`showcase.md` SHOW-, `production-clients.md` PROD-, `ai-redteam.md` RT-, `finops.md` FIN-) appends sections to §3 with the same columns.

**Main** = `main` at b3a3625 (degraded backend and scoring integrity landed at 15:14–15:40). **Live** = 3c90049 on both tenant URLs (`/api/health`, `/deploy-version`, `git ls-remote origin live`), 18 commits behind main. Every fix below helps the showcase only once it reaches `live`.

## 1. Summary for the owner

The scenario you asked about, "the AI budget ran out", already happened on 14 Dec: the shared provider key hit its usage limit and both URLs have scored every new CV by keyword rules since about 06:34 UTC. On **live**, nothing told anyone: the health check stays green, rows only carry a small "Keyword Match · AI error" pill, and the guest page still tells the client the AI read the profile. On **main**, that case is now handled: a stored provider hold, one incident and support ticket, a banner for every persona, a confirm step before keyword-scored people go to a client, a disclosure on the guest page, and an automatic re-score once the AI is back. Live has none of this until it is deployed. Keyword fallback is about two thirds as good as the AI (rank agreement 0.51 vs 0.76, wrong-role CVs caught 45% vs 80%), so it works for triage but not for a decision. The biggest risks before 19 Dec are not the AI. Anyone on the public URL is an FDE who can reset the demo or switch the AI off. Grafana and the export are open to anonymous visitors. Live runs old code behind a deploy gate that nothing enforces. And there is no offline plan if the venue network fails. A security builder is fixing the first two now.

Grades: **HANDLED** works today, with a test or a probe. **PARTIAL** is safe on the demo path, but a realistic variant breaks it. **NONE** means no defence. Fix status: **landed** (on main), **in progress** (a builder has it now), **planned** (in a reviewer's before-freeze list, not started), **not planned** (after freeze or roadmap).

## 2. Adversarial re-check (cold, 21 grades)

Method: code read at `git show HEAD:` (other builders' uncommitted edits ignored), plus 13 read-only GETs to live (User-Agent `resilience-synth/1.0`, no writes, no AI calls).

| Id | Was | Now | Evidence |
|---|---|---|---|
| AI-08 | HANDLED | confirmed | invalid JSON and refusals fall to rules (`extract.py:280-288`, `assess.py:203-206`); the model never returns a score |
| AI-09 | HANDLED (ids) | confirmed | ids are filtered twice (`assess.py:163-165`, `score.py:75-77`); quotes are copied by code (`score.py:55-56`) |
| AI-12 | HANDLED | **downgraded to PARTIAL** | Paid low-confidence replies are written as $0 (`assess.py:206`, `engine.py` ai_calls insert), and the cap only sums that column. Live has 10 `low_confidence` rows at $0, 7 of them with 3–6 s real latency. Uploads have no size or count cap. Live 3c90049 has no AI input cap at all (no `cap_for_ai`). Thin CVs burn provider money that the tenant cap never sees. |
| AI-05 | PARTIAL | confirmed | fixed 1.5 s retry, `retry-after` ignored (`extract.py:226,236`) |
| AI-04 | PARTIAL | **upgraded on main to HANDLED** | b3a3625: monthly window (`engine.py:122-123` → `allowance.month_spent`) and `degraded` in `/api/health` for every role. Live is still a lifetime cap (live metrics: $0.0198 of $10). |
| AI-01 | PARTIAL / NONE live | **main upgraded to HANDLED**, live NONE confirmed | Main: `provider_hold` persists in settings, probe and resolve, one ticket per incident (`engine.py:125-160`, `degraded.py`). Live: health shows `ai_on:true, fault:null`; ledger has 17 Carbon and 26 Silico `ai_error` rows and 0 `ai_quota` rows. |
| AI-13 | PARTIAL | **upgraded on main to HANDLED** | d665db5 + b3a3625: keyword-only rows, `confirm_keyword_only` 409, guest `disclosure` frozen at send, credited auto re-score on `incident.resolved`. Live: row pill only (drill report). |
| AI-14 | NONE | confirmed | `assess.py:206` still drops usage on low_confidence; live: all 10 such rows are $0 |
| DS-09 | HANDLED | confirmed | No code sets a rejected status (`git grep reject`). Caveat: a parse failure leaves no row at all (`engine.py:249-252`), see DS-03. |
| DS-11 | NONE | **upgraded on main to HANDLED** | f9aff54: guest and job counts read the live ranked band, and `test_scoring_integrity.py` covers it. Live is unchanged. |
| DS-13 | HANDLED | confirmed | Cap of 60k chars / 12 pages (`guard.py:126-150`). Live has no cap, so nothing is truncated there (the cost side is AI-12). |
| SEC-01 | NONE | confirmed live | no cookie: `/api/session` → `role: fde`; `/api/jobs` lists `cb-cro` (exec_band_L9) |
| SEC-02 | NONE | confirmed live | `ats.vad37.com/telemetry/api/frontend/settings` 200 anonymous; `compose.telemetry.yml:51-52` |
| SEC-03 | PARTIAL | confirmed live | events export: 10 events with `job_id cb-cro`, 1 summary names "Chief Risk Officer"; `export.py:151` reads as admin |
| SEC-07 | HANDLED | confirmed | 192-bit token, hash only (`guest.py:25`); live random token → 404 |
| SEC-09 | HANDLED | confirmed | `emit()` drops file and name props and reduces errors to a plain cause (`events.py:263-269`) |
| SEC-13 | HANDLED | confirmed | full-history grep for key and tunnel-token shapes: 0 hits; only `.env.example` is tracked |
| SEC-15 | PARTIAL | confirmed | every summary template starts with an actor, a cv id or fixed text; props go out as one JSON cell (`export.py:80-94`) |
| SEC-17 | HANDLED | confirmed | no `innerHTML`, `dangerouslySetInnerHTML` or dynamic `href` in `web/src` |
| OPS-06 | NONE | **upgraded on main to PARTIAL**, live NONE | bf72f97 adds `scripts/ci-local.sh --promote`, but it is voluntary: `live` is unprotected, origin has no `deploy` branch, and live is 18 commits behind |
| OPS-09 / OPS-12 / OPS-16 | HANDLED / HANDLED / PARTIAL | confirmed | ERP lock in explicit ICT (`bench_erp:16,34-38`); Grafana capped at 256m with GOMEMLIMIT (`compose.telemetry.yml:41-42,63`); health suppresses DB errors (`app.py:117-124`) |

## 3. Scenario matrix

L = likelihood, I = impact (H/M/L). Merged duplicates are listed under "Also". Notes are for the owner; the detail is in the domain file.

### AI provider, model and cost (AI-, ai-cost.md)
| Id | Scenario | L | I | Main | Live | Fix | Note |
|---|---|---|---|---|---|---|---|
| AI-01 | Provider usage limit (400), the 14 Dec incident | happened | H | HANDLED | NONE | landed | Main: hold, incident, ticket, banners, probe, re-score. Live: silent keyword scoring. Deploy it. |
| AI-02 | Spend cap as 429 `enforced_spend_limit_reached`, or 402 billing | M | H | NONE | NONE | planned | Treated as transient: 2 calls per CV, no hold, no banner |
| AI-03 | API key revoked, rotated or empty (401/403) | L-M | H | NONE | NONE | planned | Falls back silently; only the logs tell the FDE |
| AI-04 | Tenant monthly AI allowance reached | M | M | HANDLED | PARTIAL | landed | Main: monthly window, request flow, banner. Live: a lifetime cap that never clears |
| AI-05 | 429 rate limit under a 120-CV batch | L | M | PARTIAL | PARTIAL | not planned | Fixed 1.5 s retry, then keyword for good |
| AI-06 | Provider outage / 5xx / 529 mid-batch | M | H | PARTIAL | PARTIAL | landed (banner) / planned (hold) | B-SLOW banner after 3 errors in 2 min; every CV still tries twice |
| AI-07 | Latency spike during the live demo | M | H | PARTIAL | PARTIAL | planned | Worst case 41.5 s per CV; 8 s interactive timeout not built |
| AI-08 | Malformed, truncated or refused output | L | L | HANDLED | HANDLED | landed | Falls to rules; the money is lost from the ledger (AI-14) |
| AI-09 | Hallucinated line ids or quotes | M | M | HANDLED | HANDLED | landed | Real but irrelevant line cited as "met" still passes (not planned) |
| AI-10 | Model or prompt change shifts scores | M | H | NONE | NONE | planned | Prompt edit without a version bump reuses old cached verdicts; no bench gate in CI |
| AI-11 | Prompt injection that beats the guard | M | H | PARTIAL | PARTIAL | landed (72b8084, main only) | Paraphrases pass the regex; quotes stay real CV lines |
| AI-12 | Cost runaway (huge, thin or many CVs) | L-M | M | PARTIAL | PARTIAL | planned | Downgraded: paid low-confidence replies are not counted; no upload caps |
| AI-13 | Mixed AI and keyword rows; nothing re-scores. Also DS-01 | live now | H | HANDLED | PARTIAL | landed | Main: confirm, disclosure, auto re-score. Live: per-row pill only |
| AI-14 | Ledger vs provider bill drift | certain | M | NONE | NONE | planned | Live: 10 paid replies logged at $0; modal estimate uses ~8x the real price |
| AI-15 | Anyone uploads hundreds of CVs and burns the allowance. Also SEC-16 | M | M | PARTIAL | PARTIAL | in progress (writer role) / planned (caps) | Money capped; the demo then runs on keywords; no size limit, so OOM is possible |

### CV data, scoring, fairness, HR process (DS-, data-scoring.md)
| Id | Scenario | L | I | Main | Live | Fix | Note |
|---|---|---|---|---|---|---|---|
| DS-02 | Scanned or image-only PDFs (50% provincial) | H | H | PARTIAL | PARTIAL | planned | CamScanner-watermarked scan scores 30 C "junior" instead of "needs a person" |
| DS-03 | .doc, .hwp, ZIP, photo, encrypted PDF | H | M | NONE | NONE | planned | Binary noise scored as junior; an encrypted PDF vanishes from the list |
| DS-04 | Duplicates: agency header email, namesakes, re-applications | H | H | PARTIAL | PARTIAL | landed (fb6d9e3, not re-checked) | Was: two people behind one agency email merge into one candidate |
| DS-05 | Age, gender, marital status, religion reach the AI | H | H | PARTIAL | PARTIAL | planned | Not masked; no bias test. Labour Code Art. 8, Decree 13 |
| DS-06 | Senior banker scored D under keyword fallback ("38% again") | M-H | H | PARTIAL | PARTIAL | planned | "Trưởng phòng" maps to management, giving wrong_placement |
| DS-07 | Vietnamese date formats, "present" drift | H | M | PARTIAL | PARTIAL | planned | `03-2019`, `2019.03`, `Tháng 3 năm` give 0 years |
| DS-08 | Override abuse; overrides do not reach sort, filter or guest | M | H | PARTIAL | PARTIAL | landed (f9aff54) | Main: reason required, override drives everything. Still no named person, only a role |
| DS-09 | Automatic rejection | L | H | HANDLED | HANDLED | landed | No code rejects; D reads "Manual Review Required" |
| DS-10 | Criteria edited after scoring: verdicts shift | L | H | PARTIAL | PARTIAL | planned | Verdicts stored by position; no criteria hash stored |
| DS-11 | Guest page shows the stored band, the list shows the live band | H | H | HANDLED | NONE | landed | Live: failed-Codility engineer shown to the client as A/100 |
| DS-12 | "Why was I ranked here?", no decision snapshot | M | H | PARTIAL | PARTIAL | landed (guest disclosure) / planned (snapshot) | Quotes are real; the score at send time is not frozen |
| DS-13 | Long bilingual CV truncated | L | M | HANDLED | HANDLED | landed | Main caps at 60k chars / 12 pages, silently |

### Security, privacy, compliance (SEC-, security-privacy.md)
| Id | Scenario | L | I | Main | Live | Fix | Note |
|---|---|---|---|---|---|---|---|
| SEC-01 | Any visitor is `fde`: reset, kill switch, fault, L9 job, mock locks. Also OPS-15 | H | H | NONE | NONE | in progress | Signed role cookie, `viewer` default, ops code, mock guard (sec-fix worktree) |
| SEC-02 | Anonymous Grafana reads both DBs with BYPASSRLS | M | H | NONE | NONE | in progress | Aggregate views in migration 103 |
| SEC-03 | Public export runs as admin; leaks the L9 job title | H | M | PARTIAL | PARTIAL | in progress | Confirmed live |
| SEC-04 | Forged events poison KPIs and reach judges' Claude via MCP | M | M | NONE | NONE | in progress | Browser event allowlist with typed props |
| SEC-05 | RLS fail-open default role; superuser login | L | H | PARTIAL | PARTIAL | planned | `tx()` defaults to admin |
| SEC-06 | Guest link forwarded or screenshotted | H | M | PARTIAL | PARTIAL | landed (8034296) / planned (headers) | Bearer link; no noindex or frame-ancestors |
| SEC-07 | Guest token guessing | L | L | HANDLED | HANDLED | landed | 192-bit, hashed |
| SEC-08 | Unmasked CCCD or salary leaves in the prompt | M | H | PARTIAL | PARTIAL | landed (72b8084, main only) | No residual scan before the provider call |
| SEC-09 | PII in logs and errors | L | M | HANDLED | HANDLED | landed | |
| SEC-10 | Decree 13 erasure vs SBV 7-year audit. Also DS-14 | certain (prod) | H | NONE | NONE | not planned | Put it in the pitch as roadmap |
| SEC-11 | Cross-tenant: shared Grafana org, DB password | M | H | PARTIAL | PARTIAL | in progress / planned | Separate DB passwords not started |
| SEC-12 | Silico cross-pod bleed (no pod RLS) | M | M | NONE | NONE | not planned | Say so in the pitch |
| SEC-13 | Secrets in git, images, CI | L | H | HANDLED | HANDLED | landed | No gitleaks step |
| SEC-15 | CSV formula injection | L | L | PARTIAL | PARTIAL | planned | Safe by accident |
| SEC-17 | Stored XSS from CV text | L | H | HANDLED | HANDLED | landed | No CSP as a second layer |

### Platform, integrations, demo operations (OPS-, platform-ops.md)
| Id | Scenario | L | I | Main | Live | Fix | Note |
|---|---|---|---|---|---|---|---|
| OPS-01 | Pi power loss or reboot | L | H | PARTIAL | PARTIAL | planned (drill) | Cold boot never timed; the clinic shares the Pi |
| OPS-02 | Memory pressure next to the clinic stack | L | H | PARTIAL | PARTIAL | planned | proxy at 72% of 64 MiB |
| OPS-03 | Disk full | VL | H | HANDLED | HANDLED | landed | 109 GB free |
| OPS-04 | Tunnel, DNS or home uplink down | L | total | PARTIAL | PARTIAL | planned | Single node, no standby |
| OPS-05 | Bad commit deploys just before the demo | M | H | PARTIAL | PARTIAL | planned | Tag `showcase-good`, `disable --now` the timer |
| OPS-06 | Deploy gate not enforced. Also SEC-14 | now | H | PARTIAL | NONE | landed (ci-local) / planned (protect `live`) | Upgraded: the gate exists, but anyone can push `live` |
| OPS-07 | Demo reset fails or leaves adapter state | M | M | PARTIAL | PARTIAL | planned | PaySync lock and ERP clock survive a reset |
| OPS-08 | Cold start on first request | M | L | PARTIAL | PARTIAL | planned (runbook) | Warm up at T-30 min |
| OPS-09 | Clock and timezone errors | L | M | HANDLED | HANDLED | landed | |
| OPS-10 | Bench ERP 423 lock drops placements | M | M | PARTIAL | PARTIAL | planned | Dead after ~2 min; lock lasts 30 min |
| OPS-11 | PeopleCore down / PaySync locked on send | M | M | PARTIAL | PARTIAL | planned | A port exception returns 500 on link create |
| OPS-12 | Grafana OOM | L | L | HANDLED | HANDLED | landed | |
| OPS-13 | Venue Wi-Fi fails | M | total | NONE | NONE | planned | No video, no local stack rehearsed |
| OPS-14 | Every deploy is a short full outage | certain | M | PARTIAL | PARTIAL | not planned | The freeze covers it |
| OPS-16 | Health green with the DB gone; no autoheal | L | M | PARTIAL | PARTIAL | planned | |
| OPS-17 | Ops access lost (the jump host, VPN) | L | M | PARTIAL | PARTIAL | planned | |

### Not covered by any reviewer (X-, synthesizer)
| Id | Scenario | L | I | Main | Live | Fix | Note |
|---|---|---|---|---|---|---|---|
| X-01 | API restarts mid-batch (deploy, OOM): run stays `running`, CVs lost | M | M | NONE | NONE | not planned | In-process worker; nothing in `lifespan` resumes or fails open runs (`app.py:53-67`) |
| X-02 | Demo reset while a batch is running | M | M | NONE | NONE | not planned | `_reset_lock` only blocks a second reset; `TRUNCATE ... RESTART IDENTITY` (`reset.py:54`) runs under live tasks, so new ids can collide (code read, not run) |
| X-03 | Per-IP limits throttle the whole venue behind one NAT IP | M | H | PARTIAL | PARTIAL | in progress (adds limits) | MCP: 60/min per IP (`mcp/server.py:165-180`). sec-fix adds 60 UI events/min and 10 role switches/min per IP. One room of judges shares one IP |
| X-04 | Staff free text (override reason, kill reason) in the public export and MCP | M | M | NONE | NONE | not planned | 30 chars of reason go into the summary (`events.py:160-162`); export scrubs only email and phone; a name typed in a reason goes public |
| X-05 | Late fix wave breaks the demo path | H | H | NONE | n/a | in progress | 3 builders edit `app.py` and tenant yaml on the freeze day; sec-fix makes `viewer` the default and an empty `ATS_OPS_CODE` blocks `fde`, so no Inspector without the code in `.env` |
| X-06 | Rehearsal artefacts expire or get wiped | H | M | PARTIAL | PARTIAL | planned (runbook) | Guest links last 24–72 h; reset truncates shortlists and links |
| X-07 | No Postgres backup for pilot data | L (demo) / H (pilot) | H | NONE | NONE | not planned | No `pg_dump` anywhere; the demo recovers only by reset |

**Counts** (63 reviewer scenarios − 5 merged + 7 new = 65 rows; X-05 live n/a): main HANDLED 15, PARTIAL 34, NONE 16; live HANDLED 11, PARTIAL 35, NONE 18, n/a 1. Grades changed by this pass: 1 downgraded (AI-12), 5 upgraded on main (AI-01, AI-04, AI-13, DS-11 by newly landed code; OPS-06 by ci-local). DS-08's fix landed in part; its grade stays PARTIAL.

## 4. Fallback scoring vs AI (measured)

Source: `reports/fallback-vs-ai.md` and `reports/scorer-review.md`. Test split: 81 CVs × 10 jobs. Rules = E0 (the product's Keyword Match). AI = E2 (haiku-5-5, JD-aware, the product scorer). Measured at 7de849a.

| | Keyword rules | AI | Target |
|---|---|---|---|
| Rank agreement (Spearman, pooled) | 0.51 (dev 0.53) | 0.76 (dev 0.74) | 0.70 |
| Band agreement | 63% | 83% | 80% |
| Wrong-role CVs caught | 45% | 80% | 95% |
| Vietnamese CVs: band / wrong-role | 51% / 35% | 79% / 83% | |
| Top-10 overlap with reference (random 1.2) | 3.7 | 4.9 | |
| Pairs ordered wrongly (gap ≥ 15) | 15.6% | 4.9% | |

- Rules miss wrong-role CVs inside engineering (backend 27%, data 20%) and label them "junior" at the score floor. 56% of rules scores sit at exactly 29–30, so order inside that pile is arbitrary. Rules over-score data and backend fits by 8–16 points.
- Mixed lists lose quality in a straight line, about 0.04 rho per 10% of CVs on rules, with no cliff. Calibration gains under 0.01. Splitting keyword rows below the AI rows hurts (rho 0.43 at 25%). **Keep one list and mark each row.**
- Re-scoring costs $0.00052 per CV per job (100 CVs: $0.05), and a cached CV costs $0.
- Caveat: the rules on main have since improved (E0 rho 0.633, band 0.726, wrong-role 0.628), so the gap above is an upper bound. The core AI path was not re-measured because the key is at its limit. Rerun once a key works.

**What the product does now.** Main (d665db5, b3a3625) follows the report: one list with a keyword-only mark per row; the score number is hidden on guest cards; a confirm (409 `needs_confirm`) before keyword-scored people go to a client; the guest disclosure is frozen at send time; and on `incident.resolved` an automatic re-score runs, credited to Pragmati. Live does none of this. Live shows full-strength "A · 100" on keyword rows, pre-ticks them for sending, and tells the guest "hidden before the AI read it" (drill, `carbon_guest.png`).

## 5. Top 10 risks before the 19 Dec showcase (drill on 17–18 Dec)

1. **The AI is still off on showcase day** (AI-01/02, key "regain access 2027-01-01"). Drill: on 17 Dec, with the separate demo key in `.env`, run one 5-CV cold batch per tenant. Pass: 5 `ai.call` events with cost > 0. Then inject `provider_limit`, check the banner for recruiter, admin and FDE, clear it, and see the auto re-score.
2. **Live is 18 commits behind main and nothing enforces the gate** (OPS-06, OPS-05). Drill: `scripts/ci-local.sh --promote` on the freeze candidate. Pass: `/deploy-version` equals the sha on all three hosts. Then tag `showcase-good` and run `systemctl --user disable --now ats-deployer.timer`. Try a manual push to `live` and record that it is refused, or note that it is not.
3. **Any visitor is FDE** (SEC-01, OPS-15). Drill: in incognito on phone data, try `POST /api/admin/reset`, `/api/inspector/fault` and `/mock/vn-paysync/lock`. Pass: all 403. Then the presenter with the ops code resets once and it works.
4. **Late fix wave breaks the demo path** (X-05). Drill: on 17 Dec, run the full D-01..D-14 walk and both tenant e2e walks against live after the last deploy. Confirm `ATS_OPS_CODE` is set on rpi5 and the presenter can still open the Inspector.
5. **Anonymous Grafana and export leaks** (SEC-02, SEC-03, SEC-04, X-04). Drill: anonymous `GET /telemetry/api/frontend/settings` must give 401 or only the aggregate views. Grep the events export for `cb-cro` and "Chief Risk": 0 hits. `POST /api/events {"name":"guest.link_sent"}` must give 400.
6. **Venue network or Pi fails, with no fallback** (OPS-13, OPS-04, OPS-01). Drill: on 18 Dec, turn Wi-Fi off, start `E2E_KEEP=1 scripts/e2e.sh local carbon` and present for 3 min, then switch to the recorded video. Pass: both start within 60 s. Phone hotspot charged.
7. **A client sees a wrong or stale band** (DS-11, AI-13 on live). Drill: shortlist si-java cv 20 (FAILED Codility) and one keyword-scored row, then send. Pass: the confirm appears, the guest shows band ≤ B with the flag, and the disclosure line is there.
8. **Per-IP limits throttle the judges' room** (X-03). Drill: from one IP, open 5 browsers and 2 MCP clients for 5 min of normal clicking. Pass: no 429 in the browser console or the MCP. If it fails, raise the limits or key them per session.
9. **Reset or restart mid-batch corrupts the demo** (X-01, X-02, OPS-07). Drill: start a demo batch, reset 2 s later, then run `seed_check`. Restart `api-carbon` mid-batch and check `/api/runs/{id}`. Pass: `seed_check` all ok and no run stuck `running`. Also check that the PaySync lock and the ERP clock are cleared after a reset.
10. **Keyword fallback mis-scores a strong senior CV in front of Carbon** (DS-06, DS-07). Drill: with fault `ai_timeout`, upload the "Trưởng phòng" CV and the dash/dot-date CV. Pass: B or better. If it fails, keep the AI on, and have the presenter avoid keyword mode on the Carbon story.

Next after the top 10: ERP 423 dead letters (OPS-10, a presenter-triggered lock demo), scanned PDFs scored as junior (DS-02), and protected attributes sent to the AI (DS-05, a CISO question).

## 6. Merge log

- AI-13 absorbs DS-01 (no re-score after an outage). AI-15 absorbs SEC-16 (anonymous uploads and budget). SEC-01 absorbs OPS-15 (public reset, fault, mock locks). SEC-10 absorbs DS-14 (erasure and retention). OPS-06 absorbs SEC-14 (unprotected `live`, gate bypass).
- Grades in the domain files were edited only where this pass changed them, each with a "re-checked by synthesizer" line.
- Second pass: add `### Showcase (SHOW-)`, `### Production clients (PROD-)`, `### AI red team (RT-)`, `### FinOps (FIN-)` under §3 with the same columns. Merge their duplicates into the existing ids and update the counts and §5.
