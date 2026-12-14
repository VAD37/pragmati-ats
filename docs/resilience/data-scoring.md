# Resilience review: CV data, scoring quality, fairness, HR process

Adversarial review, 14 Dec 2026, repo at dc4b6aa. Live checked by read-only GETs (`/api/health`, `/api/jobs`, `/api/jobs/{id}/ranked`; the last one logs a `list.filtered` event) on ats-silico and ats-carbon, both on commit 3c90049. No uploads and no AI calls. "Verified locally" means a throwaway script called the core pipeline functions directly; nothing was committed except this file.

Grades: **HANDLED** means the system does the right thing today. **PARTIAL** means it is safe on the demo path but a realistic variant breaks it. **NONE** means there is no defence. Fix size: S is under half a day, M is 1 to 2 days, L is more. "Freeze" means the fix should land before code freeze.

## Summary

| # | Scenario | Likelihood | Impact | Grade | Fix | Freeze? |
|---|---|---|---|---|---|---|
| 1 | AI outage or quota leaves keyword scores in the list for good | High (live now) | High | PARTIAL | M | Yes |
| 2 | Scanned or image-only PDFs at scale, CamScanner watermark | High (50% provincial) | High | PARTIAL | S (OCR: L) | S yes, OCR no |
| 3 | Unsupported, binary, encrypted or oversized files | High | Medium | NONE | S | Yes |
| 4 | Duplicate candidates: agencies, namesakes, re-applications | High | High | PARTIAL | S | Yes |
| 5 | Protected attributes reach the AI (age, gender, marital status, ethnicity, religion) | High | High (legal) | PARTIAL | S | Yes |
| 6 | Strong senior banker scored low under keyword fallback ("38% vs 85%" again) | Medium-High | High | PARTIAL | S | Yes |
| 7 | Vietnamese date formats mis-parsed; "present" moves scores | High | Medium | PARTIAL | S | Yes |
| 8 | Recruiter override abuse; overrides never reach guest, sort or filter | Medium | High | PARTIAL | M | Yes (server-side reason: S) |
| 9 | Automatic rejection path | Low | High | HANDLED | – | – |
| 10 | Criteria edited after scoring: verdicts land on the wrong criterion | Low now, High after an edit screen | High | PARTIAL | S | Yes |
| 11 | Two sources of truth: the guest page shows the stored band, the list shows the live band | High (live now) | High | HANDLED on main f9aff54 (NONE live) | S | Yes |
| 12 | "Why was I ranked here?" from a candidate, the Risk Committee or an auditor | Medium | High | PARTIAL | M | Snapshot yes |
| 13 | Long bilingual CV truncated | Low | Medium | HANDLED | S | Optional |
| 14 | Erasure or retention request (Decree 13, Silico 90/180-day MSAs) | Medium | High (legal) | NONE | L | No (document it) |

Counts: HANDLED 2, PARTIAL 10, NONE 2 (one of the NONE rows is #14, outside the demo).

---

## 1. AI outage or quota: keyword scores stay in the list for good
- **Trigger.** Provider limit, timeout, error, kill switch or budget hold. The 14 Dec incident is this case.
- **Today.** `assess()` falls back to `_rules_only` on every failure (core/ats_core/pipeline/assess.py:186-202). The row carries `screened_by=rules_only` and the `Keyword Match · {reason}` pill (web/src/core/components/ui.tsx:45). Live: all 14 si-java rows and all 13 cb-ccm rows are `rules_only / ai_error`. Nothing re-runs a row once AI is back. The fallback is stored in `cv_documents.extraction` (engine.py:181), and the cache only holds AI replies (assess.py:207). The re-score button is specified in docs/ux/degraded.md:105-107 but not built.
- **Quality cost.** E0 keyword rules on the test split: Spearman 0.51 against 0.76 for AI, band agreement 63% against 83%, and Vietnamese band agreement 0.51 (reports/scorer-review.md §2-5).
- **Persona.** Recruiter: "the list looks normal, so I trust it." Risk Committee: approves a ranking that is roughly 1 band in 3 wrong.
- **Gap.** No re-score, and no list-level banner on the live commit. Keyword rows and AI rows are ranked together on one scale.
- **Fix (M, freeze).** Build the `kind: rescore` run from degraded.md §105. Show the list banner. Count keyword rows per job on the job card.
- **Proving test.** Inject `ai_quota` on 3 CVs, clear the fault, run rescore. Expect `screened_by=ai` on all 3 and one `rescore.finished` event that counts the band changes.

## 2. Scanned and image-only PDFs at scale
- **Trigger.** 50% of Mekong and Central provincial CVs render blank (data room §2.3). Phone scans often carry a text watermark ("Scanned with CamScanner").
- **Today.** A PDF counts as needing OCR only if the whole document has fewer than 10 visible characters (core/ats_core/pipeline/parse.py:15, :124). Such a file goes to `needs_person`, Band D (score.py:65-66). The row text reads "No readable text. Needs OCR or a person to read the file." (web/src/core/screens/RankedList.tsx:190-199). Live: cb-ccm cv 14 is D with `needs_ocr`. There is no OCR.
- **Verified locally.** A 3-page image scan with the CamScanner watermark gives 3 lines, `needs_ocr=False`, ingest `complete`, and a score of **30 C "junior"**. It looks like a weak candidate instead of an unread one. The watermark lines sit in a header/footer zone, so no line is usable for scoring and the 30 floor applies (score.py:15, :124).
- **Persona.** Branch recruiter: half the batch drops to the bottom. Worse, a share of it shows up as "weak" and never gets opened. Candidate: rejected by default because of a phone camera.
- **Gap.** No per-page text density check. Zero usable body lines is not treated as unread. The API score of 0 sorts these rows last, and the A/B band filter hides them.
- **Fix.** S (freeze): mark `needs_ocr` when usable body characters per page are under about 150, or when no body line exists, and sort D-manual rows into their own "to read" group. L (after freeze): Vietnamese OCR (tesseract `vie`).
- **Proving test.** A fixture `scan-camscanner-3p.pdf` must come out as D / `manual_review` / `needs_ocr`, never C.

## 3. Unsupported, binary, encrypted or oversized files
- **Trigger.** Legacy `.doc`, Korean `.hwp`, the ITviec 48-hour ZIP export, a photo of a CV, `.rtf`, a password-protected PDF, or a renamed executable.
- **Today.** `parse_file` decodes any extension other than pdf/docx as UTF-8 with replacement characters (parse.py:43-49, :52-62). Verified locally: `.doc`, `.hwp`, `.zip`, `.jpg` and `.exe` each produce dozens of lines of binary noise, `needs_ocr=False`. Under the rules they score **30 C "junior"**, and under AI that noise is sent to the model and paid for. An encrypted PDF raises `ValueError` (verified). `process_item` marks the item failed (engine.py:249-252), so the candidate gets no row in the ranked list, only "Parse Error — Manual Review" in the upload drawer while it is open. A 0-byte file is handled correctly (Band D). The upload has no size or count cap (core/ats_core/app.py:202-209 reads every file into memory).
- **Persona.** Recruiter: a ZIP of 25 CVs becomes one "junior" row. A locked PDF disappears from the list. CISO: arbitrary bytes are sent to a third-party model.
- **Fix (S, freeze).** Allowlist by magic bytes (`%PDF`, a ZIP containing `word/document.xml`, valid UTF-8 text). Anything else becomes a D row with reason `unsupported_type` or `encrypted`, so a failed parse still leaves a visible row. Cap files at about 10 MB. Unpacking ZIPs is M, after freeze.
- **Proving test.** Upload `.doc`, `.jpg`, `.zip` and an encrypted PDF. Expect 4 rows, all D, each with a reason, and 0 `ai.call` events.

## 4. Duplicate candidates: agencies, namesakes, re-applications
- **Trigger.** 8 Silico agencies (the $15K fee disputes), Carbon cross-board duplicates, and the same person applying twice.
- **Today.** `dedupe_hash` keys on the first email anywhere in the text, header and footer included, then the phone, then the name (engine.py:59-68). Verified locally:
  - Two different people whose CVs open with the same agency header email get the same hash. The second CV is then stored under the first person's name (engine.py:157-158) and inherits that person's pod locks and agency ownership.
  - Two people called "Nguyen Van Anh" with no contact details get the same hash.
  - The lookup hashes `guess_name` (engine.py:155), but the insert re-hashes the later display name (engine.py:161, :168). A re-application with no contact details can therefore miss its own record.
  - The `duplicate` flag only fires across different sources or agencies (views.py:56-57; engine.py:174-177). Live si-java shows cv 22/26, 20/25 and 21/23 twice each with no flag, and cv 7/19/24 three times.
- **Persona.** Recruiter: the same person takes two shortlist slots. Silico ops: the wrong agency owns a placement. Candidate: their CV is shown under someone else's name.
- **Fix (S, freeze).** Hash only body lines, and skip tenant and agency domains (`silico.vn`, intake addresses). Use one hash for lookup and insert. Never merge on name alone; flag it `possible_duplicate` instead. Flag and collapse the same candidate in the same job (`re_applied`).
- **Proving test.** Two people behind one agency header become 2 candidates. Same email, same job, same source gives 1 visible row flagged `re_applied`.

## 5. Protected attributes reach the AI
- **Trigger.** Vietnamese CVs routinely state date of birth, gender, marital status, children, ethnicity and religion.
- **Today.** The masker covers name, email, phone, ID, URL, address (hometown included, mask.py:65-66), salary and employer (core/ats_core/pipeline/mask.py:11). Verified locally: the prompt document still contains `Ngày sinh: 12/03/1972 | Giới tính: Nữ | Tình trạng hôn nhân: Đã kết hôn, 2 con`, `Dân tộc / Tôn giáo` and `Age: 54 · Female · Married`.
- **Partial cover.** The assess prompt (prompts/assess_v1.md) does not tell the model to ignore these attributes. Photos are dropped at parse (parse.py:102). Rules-only scoring reads only the criteria keywords (assess.py:115-131), so it is neutral unless a criterion names an attribute, and nothing lints the criteria for that.
- **Bias testing.** Not done. Silver measures a Vietnamese slice, not gender or age.
- **Exposure.** Labour Code 2019 Art. 8 (discrimination by gender, age, marital status, ethnicity, religion). Decree 13/2023 (ethnicity, religion and health are sensitive data). EU AI Act Annex III §4: recruitment screening is high-risk, which matters for Silico's EU pods.
- **Persona.** CISO and legal: an unmasked sensitive field leaves the country. Candidate: an older woman's verdicts can shift without anyone being able to see it.
- **Fix (S, freeze).** Add a `protected` mask kind for date of birth, age, gender, marital status, children, ethnicity, religion and health lines. Add one prompt rule: "ignore personal attributes". Lint criteria text for those terms. M: run a counterfactual parity check in CI.
- **Proving test.** The same CV with Female/1972/married and Male/1995/single must produce identical masked text and an identical score.

## 6. Strong senior banker scored low under keyword fallback
- **Trigger.** AI unavailable (scenario 1) plus a real Vietnamese senior CV.
- **Today.** On AI the fixture is fine: live cb-ccm cv 18 scores 100 A. Under keyword rules, verified locally against the cb-ccm criteria, a 16-year credit career scores:
  - **29 D `wrong_placement`** when the top role is "Trưởng phòng Khách hàng Doanh nghiệp". `truong phong` maps to `management` (rules.py:102), the 12 management years outweigh 3.8 credit years even at half weight (rules.py:290-292), and the family cap applies (score.py:119-120).
  - **32 C `junior`** when the dates read `03-2012 - 05-2024` or `2008.06 – 2012.02`. These give 0 years (scenario 7).
- **How a recruiter catches it.** The reason line shows "0 years (8 asked)" or a must-have count, plus the Keyword pill and the D label "Manual Review Required". But the row sorts to the bottom, so with 120 CVs it is unlikely to be seen.
- **Persona.** Carbon recruiter: "it did the 38% thing again." That is the exact quote that cost trust.
- **Fix (S, freeze).** When the job family is not `management`, management roles at a bank or with credit words count toward the job family. Add the date formats. Flag "years 0 but dated roles present".
- **Proving test.** Two text fixtures (the Vietnamese head-of-department CV and the dash/dot dates CV) must score B or better under `fault=ai_timeout`.

## 7. Vietnamese date and role formats
- **Today.** Year-only dates are fixed: `norm_date` maps a start to January and an end to December (rules.py:234-243, :246-268). Verified locally:
  - Parsed: `03/2019 - nay`, `T3/2019 – Hiện tại`, `Từ 2019 đến 2021`, `Mar 2019 – Present`, `2010-2022`.
  - Not parsed: `03-2019 - 05-2021`, `2019.03 – 2021.06`, `Tháng 3 năm 2019 - Tháng 6 năm 2021` (`_TOK`/`RANGE` at rules.py:124-126). These silently give 0 years.
  - A reversed range is dropped with no flag (rules.py:150).
  - "present" uses `date.today()` (rules.py:131-133, :165), so the same CV gains years every month. A junior can cross into `good` with no event.
  - `2015 - 2023` counts as 9.0 years.
- **Fix (S, freeze).** Add the three formats. Store `as_of` (the ingest date) with the score and compute "present" from it. Flag rows with unparsed date-like lines.
- **Proving test.** A table-driven `parse_range` test over 15 real formats. The same CV must score the same under `today()` + 6 months.

## 8. Recruiter override: abuse and silent band changes
- **Today.** `POST /api/cvs/{id}/override` accepts any role (app.py:284-297, `need()` with no roles). The role comes from an unauthenticated cookie (app.py:80-83), and no user id is stored. The reason is optional at the API; only the UI asks for 20 characters, and only for C/D (EvidencePane.tsx:70-71). Overrides are append-only and emit `band.overridden`, which is good. But an override changes only the badge:
  - sort still uses the score (ranking.py:54);
  - the band filter uses the computed band (views.py:89-91; RankedList.tsx:69);
  - the guest page reads the stored band (guest.py:85-96).
  So a D-to-A override never reaches the Risk Committee, and an A-to-D override does not hide anyone from the guest.
- **Silent changes with no record.** The Codility cap is applied in memory only (ranking.py:41-44). A rule-version or `today()` drift moves live bands with no event.
- **Persona.** Khanh Bui (RecOps): "Pragmati silently overwrites", the same complaint that keeps `v14.xlsm` alive. Auditor: "who changed it?" The answer is "a role", not a person.
- **Fix.** S (freeze): require the reason server-side and store a session id. M: apply the latest override in ranked, filter and guest, and log every computed band change against the stored band.
- **Proving test.** An override with an empty reason returns 400. After an override to A, the band filter A and the guest profile both show A.

## 9. Automatic rejection path
- **Today.** No code sets a rejected status. Submittal status changes only through `POST /api/submittals/{id}/status` by permitted roles (app.py:430), and guest Decline/Pass are human answers. The server filters by band or min score only when the recruiter asks (views.py:89-93). D is labelled "Manual Review Required", not "rejected".
- **Grade: HANDLED.** This meets data room 2.1 #2 ("zero autonomous rejections").
- **Residual (soft screening).** Pre-tick selects only band A rows with no blocking flags (RankedList.tsx:18). A failed parse has no row at all (scenario 3). Rows scored 0 or 30 by mistake (scenarios 2, 3, 6) sit at the bottom.
- **Proving test.** An end-to-end walk confirms that no request without a human click changes any submittal or guest answer.

## 10. Criteria edited after scoring
- **Today.** There is no criteria edit API: criteria are pre-seeded and `GET /api/jobs/{id}` is read-only. But verdicts are stored by position (`m1..`, `n1..`, `s1..`; assess.py:61-66). The live re-score (views.py:58-64; score.py:74-77) applies them to whatever the criteria are now, and `criteria_hash` exists only inside the cache key (assess.py:69-76). It is not stored with the extraction.
- **Risk.** Insert one must-have through a seed edit or SQL, or a future edit screen, and every stored "met" shifts onto the wrong criterion with real-looking quotes.
- **Fix (S, freeze).** Store `criteria_hash` with the extraction. On a mismatch, score from `rules_data` on the stored lines, set `screened_by=rules_only, fallback_reason=criteria_changed`, and offer a re-score.
- **Proving test.** Reorder the must-haves of cb-ccm. Every row must show `criteria_changed`, with no AI verdict reused.

## 11. Two sources of truth: the guest page shows the stored band, the list shows the live band
- **Re-checked by synthesizer 14 Dec (docs/resilience/README.md §2): ** upgraded to HANDLED on main: f9aff54 builds guest and job counts from the live ranked band (`test_scoring_integrity.py`). Live 3c90049 still NONE.
- **Today.** `scores` is written once at ingest (engine.py:193-195).
  - The ranked list re-scores live with current code and tenant rules (views.py:64, :85).
  - The job list band counts (views.py:127) and the guest and Risk Committee page (guest.py:85-96) read the stored row.
  - The guest filter for `assessment_failed` (guest.py:97) can never match, because that flag is added only in memory (ranking.py:36-37) and never stored (engine.py:141-146).
- **Live proof.** si-java job counts show A 9 / B 1 / C 1 / D 3, but the ranked list shows A 7 / B 3 / C 1 / D 3. The difference is the 2 FAILED-Codility rows (cv 20 and 25), stored as **A** and shown live as B (score 100). If shortlisted, a Silico client VP sees a failed-Codility engineer as A/100 with no Codility badge. That is data room 3.1 #10 ("pitched as #1 / 91%"), the failure the rule exists to stop.
- **Related.** Rows stored before assess_v1 are scored by keyword rules but keep `screened_by=ai` (score.py:70-72), so they get no Keyword pill.
- **Fix (S, freeze).** The guest and job list must build from `views.ranked` rows, or the tenant rules' band, bucket and flags must be stored. Freeze a snapshot when the link is sent. Set `screened_by=rules_only` on the legacy path.
- **Proving test.** Shortlist the FAILED-Codility CV and GET the guest token. Expect band ≤ B and the flag `assessment_failed`. The job list counts must equal the ranked counts.

## 12. "Why was I ranked here?"
- **Today (good).** Each score part carries quotes with line ids copied by code (score.py:55-56, :113). There is a one-line reason, the "what the AI saw" view, the fallback reason, and the override reason with its role.
- **Gaps.**
  - Nothing is frozen at decision time. The live score can differ from what the Risk Committee approved (scenarios 7, 10, 11).
  - The list carries one `rule_version` for all rows (views.py:106).
  - A "not_found" verdict has no explanation.
  - Overrides have no named person.
  - There is no candidate-facing export or data-subject access request path.
- **Persona.** Candidate or labour inspector: staff can show today's quotes but cannot prove what was decided on the day the link was sent.
- **Fix.** M (freeze the snapshot part): `decision_snapshots` written on link send (score detail, rule, prompt, model, criteria hash, override) and a per-candidate JSON export.
- **Proving test.** Send a link, change the weights or rule, then GET the snapshot. It must still equal the guest view at send time.

## 13. Long bilingual CV truncated
- **Today.** The AI input cap is 60k characters or 12 pages (guard.py:126-150; extract.py:128), against the old `MAX_CHARS=4096`. Keyword rules read every line. Live: the 4-page bilingual Credit Director (cb-ccm cv 18) scores 100 A.
- **Gap.** `truncated` and `truncation_reason` are never stored or shown; nothing outside guard.py and mask.py reads them. A 20-page academic CV loses its later roles silently.
- **Fix (S).** Store the reason in `parsed_meta` and show "AI read 12 of 20 pages" in the evidence pane.
- **Proving test.** A 15-page fixture produces an evidence pane that shows the truncation.

## 14. Erasure and retention requests
- **Today.** Core has no delete or purge path: grep finds only the cache delete used by the reset. `cv_lines.raw_text`, the extraction and events are kept with no limit. There is no consent record. Carbon needs 72-hour erasure under Decree 13 Art. 16 next to a 7-year SBV audit trail. Silico needs 90-day (US) and 180-day (EU) retention per pod.
- **Fix (L, after freeze).** A purge job that keeps a tombstone hash and sets retention per tenant or pod. Before freeze: one line in DECISIONS.md and the pitch saying it is out of prototype scope.
- **Proving test.** Erase a candidate. Raw lines and the name are gone, and the audit hash chain still verifies.

## Not covered here
Prompt-injection catching, RLS between roles, and PII leaks on the guest page belong to the security review. This file touches them only where they change a score or a band.
