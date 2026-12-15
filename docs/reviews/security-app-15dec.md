# Security review 3: the whole app (15 Dec 2026)

Input: the read-only review of `ux-v2` at 9657bfa (1 high, 5 medium, 20 low) and the "listed, not fixed" items of
[security-links-15dec.md](security-links-15dec.md). Each finding was checked again on `ux4-sec2` (cut from `ux3-int` at 04a98d6)
before it was fixed. Line numbers are on `ux4-sec2`. Tests: `core/tests/test_app_security.py` unless named.

## Accepted by the owner for the open demo (recorded once)

- **No login.** The role is a plain control (`POST /api/session`), kept in a signed cookie; every ops role (`fde`, `admin`) is one click
  away. The pod cookie (`ats_pod`) is a free choice too. Bounded by RLS, per-IP limits on every state-changing route, the tenant AI cap
  and `ATS_AUTOMATED_AI=off` on live.
- **In-app reset for `fde`** (10 per 10 min per IP, 120 per hour site-wide). It truncates `events`, so a visitor can clear the audit trail.
- Production replaces both with SSO and removes the reset (see the links review).

## High

| # | Finding | Status | Where | Test |
|---|---|---|---|---|
| H1 | No request body cap: one anonymous 100 MB JSON body or a few large uploads could kill the 300 MB API container | **Fixed** | Proxy: `deploy/Caddyfile` and `deploy/local/Caddyfile` `handle /api/*`: 64 KB, 256 KB for `POST /api/jobs` and `/api/jobs/draft` (20,000-character job text), 56 MB for `POST /api/jobs/{id}/cvs` (the tenant's `intake.max_total_mb` 50 MB + multipart); `/mock/*` 64 KB. In app: `security.py:100` `BodyLimit` (pure ASGI, outermost, `app.py:184`) with the same caps (`security.py:88` `body_caps`, upload cap read from the tenant): a declared length over the cap is a 413 at once; a chunked body is read up to a small cap before the route runs (so a route that swallows read errors never runs on a cut body), and counted during the form read on the upload cap; `request.form(max_files=26, max_fields=20)` (`app.py:581`). Bad JSON is a 400, not a 500 (`app.py:186`). | `test_api_refuses_large_json_bodies_before_reading_them`, `test_body_limit_counts_chunked_bodies_and_large_caps`, `test_bad_json_is_a_400_not_a_500`. Caddy: both files pass `caddy validate`, and a throwaway proxy with a stub upstream answered 200 at 60 KB and 413 at 70 KB on `/api/session`, 200/413 at 200/300 KB on `/api/jobs/draft`, 200 at 10 MB and 413 at 57 MB on the upload, 413 at 70 KB on `/mock/*`. |

## Medium

| # | Finding | Status | Where | Test |
|---|---|---|---|---|
| M1 | Typed text (band-change reason, AI-off reason, allowance reason and note, support note, reviewer audience) went into event summaries: public export, Grafana `tv_events`, viewer Inspector, stdout; kept after erasure | **Fixed** | `telemetry/events.py:39` `FREE_TEXT`: summaries say "with a reason" / "with a note"; an audience is named only when it is one of the tenant's reviewer labels (`:45`), else "the reviewer"; job titles lose control characters (`:129`). The words stay in event props for the ops Inspector and in their own tables. Export drops `note`, `audience`, `audiences` too (`export.py:22`) and rebuilds any old summary that still holds the words. Viewer Inspector gets `public_props` (`app.py:1332`). Migration `126_security_hardening.sql` rewrites stored summaries. Erasure removes the words (`erasure.py:85`). | `test_typed_text_never_in_summaries_export_or_viewer_inspector`, `test_summaries_name_only_configured_audiences`, `test_erase_takes_typed_words_about_the_person`, `test_open_demo_limits.py::test_long_reasons_stay_in_props_not_in_summaries` (replaces the test that asked for the reason in the summary) |
| M2 | `viewer` (no role) read raw CV lines, names and file names, on Silico across pods | **Fixed** (masking, the smaller change: the first page is untouched because a fresh browser gets the tenant's demo role) | `app.py:678` CV evidence: masked lines, the job alias (`Candidate #03`), no override reason; `app.py:241` `for_viewer` on the ranked list and a shortlist: alias, no file name, no typed reason or duplicate note; search (`q`) ignored for viewer so it cannot probe names; reviewer addresses masked on a shortlist (`app.py:972`, Low 12 of the links review). Pod scoping for viewer not added: the pod cookie is a free choice, so it would not bound anything. | `test_viewer_reads_masked_lines_and_aliases_only`, `test_viewer_sees_reviewer_addresses_masked` |
| M3 | Writing routes with no limit; GETs that insert an event per hit; uncapped override reason; unthrottled export views | **Fixed** | One limiter, 60 a minute per IP (`app.py:229`), on shortlist create, second check, band change, integrity review, submittal move, shortlist item delete, revoke. Ranked list and CV evidence keep answering past 60 a minute per IP but stop writing `list.filtered` / `cv.opened` rows (`emit_event`); the original file the same (`files.py:92`). Override reason 10 to 1,000 characters (`app.py:54`). Export views other than `all`: 60 a minute per IP (`export.py:297`). | `test_writes_share_one_limit_and_reads_stop_logging`, `test_export_views_are_limited` |
| M4 | Parsers had no inflation, page or time cap; any text file became a candidate | **Fixed** | `pipeline/parse.py`: `.docx` members read with a bound and refused past 40 MB declared, 8 MB for `document.xml` or 100:1 inflation over 1 MB, DTDs refused (`:267`, `:276`); PDF read to 40 pages (`pages_read` in meta), each page's drawing stream inflated with a bound and refused past 8 MB (`:356`), images never decoded, 200 annotations per page, embedded files read only when small; a 30 s wall clock checked between pages, paragraphs and text spans (`:75`). A refused file in the pipeline is a Band D row with a plain reason (`too_complex`, `too_slow`), never a 500. Upload gate `screen()` (`:128`, called from `imports.py:292`) puts a file on the upload's skipped list instead of a run. **Rule used:** a `.txt`/`.md` must decode as text; any file whose readable text we get (txt, md, docx, a PDF's first pages) must show two of three kinds of CV evidence: a contact (email, phone, LinkedIn/GitHub link), a year 1950-2049, a CV word (section heading or job word, English or Vietnamese). Fails: `not a CV: no work history, dates or contact found`. Photos, `.doc`, scans with no text, encrypted or broken files go on as Band D rows as before. All 462 fixture CVs pass the rule. The time limit is cooperative: one PyMuPDF call cannot be interrupted, which the per-page stream cap bounds. | `test_docx_bomb_is_refused_not_read`, `test_docx_member_is_read_with_a_bound`, `test_pdf_page_cap_content_cap_and_time_limit`, `test_cv_gate_rule`, `test_upload_skips_files_that_are_not_cvs` |
| M5 | Grafana: definer functions executable by PUBLIC, no timeout or connection limit for `grafana_ro`, Grafana 11.3.0 | **Fixed** (SQL); **open** (version) | Migration 126: `REVOKE EXECUTE ... FROM PUBLIC` and `GRANT ... TO ats_app` on `candidate_submittals(bigint)` and `cancel_other_submittals(bigint, bigint)`; `grafana_ro`: `statement_timeout 5s`, `idle_in_transaction_session_timeout 10s`, `CONNECTION LIMIT 6`. Grafana pin not changed: nothing in the compose or lock files names an advisory for 11.3.0, and no advisory feed was available offline. Open: bump to the current patch release with network, and consider a static snapshot instead of anonymous Viewer. | `test_definer_functions_and_grafana_role` |

## Low

| # | Finding | Status | Where | Test |
|---|---|---|---|---|
| L1 | `cv_ids` not checked against the job; missing `job_id` was a 500 | **Fixed** | `app.py:866` (only this job's CVs), 400 on a bad body | `test_shortlist_takes_only_cvs_of_its_job` |
| L2 | Mail link host from `Origin` | Fixed earlier | links review #3 | `test_link_security.py` |
| L3 | Cookie compare could throw on non-ASCII | **Fixed** | `security.py:40` (ASCII bytes inside `try`) | `test_non_ascii_cookie_is_just_invalid` |
| L4 | `Secure` missing behind the tunnel; `ats_pod` never Secure | **Fixed** | `security.py:57` also trusts Cloudflare's `CF-Visitor` (Caddy rewrites `X-Forwarded-Proto` to `http`) and an https `PUBLIC_URL`; every cookie through `set_cookie` (`security.py:66`). `__Host-` prefix not added (renames every visitor's session; accepted). | `test_cookies_are_secure_behind_the_tunnel`, `test_pod_cookie_is_secure_too` |
| L5 | Webhook HMAC fell back to the constant `dev-only-secret`; one key for cookies and webhooks | **Fixed** | `outbox.py:19` derives `HMAC(APP_SECRET_KEY, "ats:webhook:v1")` (`security.py:30`); no `APP_SECRET_KEY`: derived from the per-process random key. An external `BENCH_ERP_URL` receiver would need the derived key. | `test_webhook_key_is_derived_never_a_constant` |
| L6 | Mock state unbounded, not cleared by reset | **Fixed** | `matrix_approval`: newest 500, a GET stores nothing, unknown approver 400; `bench_erp`: 1,000 ids and placements; `support_mock`: 500 tickets, 50 notes; `mail_mock`: idempotency set bounded; each has `clear()`, called by the demo reset for every loaded adapter (`reset.py:104`, outside my listed files: 4 lines) | `test_mock_state_is_bounded_and_reset_clears_it` |
| L7 | `GET /mock/mail/messages` shows subjects (restricted job titles) and address domains | Open | `adapters/mail_mock` `public()`; the View email screen reads it. Fix with that screen's owner. | |
| L8 | Inspector AI calls not filtered by visibility | **Fixed** | `app.py:1350` (`job_id IN (SELECT id FROM jobs)`) | no dedicated test |
| L9 | Erase without `confirm_name`; typed leftovers | **Partly fixed** | Leftovers: band reasons, integrity notes, reviewers' reasons on the person's ref, the feed's file name, event reason props (`erasure.py:85`). `confirm_name` stays optional: the web button sends none (accepted for the demo; make it required with a typed-name dialog). `extraction_cache` keys unchanged. | `test_erase_takes_typed_words_about_the_person` |
| L10 | No CSRF/Origin check | Accepted | Moot without a login (`SameSite=Lax`); add with the login. | |
| L11 | No CSP, frame-ancestors, HSTS | Open | A blob iframe shows the original file and the mail preview; an inherited `frame-ancestors 'none'` could block them. Needs a browser check before it ships. | |
| L12 | Config defaults (`change-me`, dev Postgres port, no `cap_drop`) | Open | `deploy/compose.node.yml` is not this builder's file. | |
| L13 | Telemetry CSV had no formula guard | **Fixed** | `export.py:186` | no dedicated test (suite CSV tests still pass) |
| L14 | Limits per raw IP, in memory | Accepted | Same as links review #10 (`client_ip` trusts `CF-Connecting-IP`). | |
| L15 | CI trigger branch, tag pins, `live` branch | Open | not app code | |
| L16 | Grafana `/metrics`, public admin login | Open | see M5 | |
| L17 | Model-facing text, regex masking | Accepted | output is verdict-only and validated | |
| L18 | Bad JSON and list bodies gave 500 | **Fixed** where touched | `app.py:186` (JSON decode 400); dict checks on session, override, shortlist, submittal | `test_bad_json_is_a_400_not_a_500` |
| L19 | MCP DNS-rebinding off | Accepted | public, read-only | |
| L20 | Dependencies unchecked | Open | run `pip-audit` and `npm audit --omit=dev` with network | |

### From the links review ("listed, not fixed")

| # | Finding | Status | Where | Test |
|---|---|---|---|---|
| 10 | `client_ip` trusts forwarded headers on `deploy/local` | Open | changes every limiter | |
| 11 | Webhook secret fallback | **Fixed** | L5 above | |
| 12 | Reviewer addresses readable by `viewer` | **Fixed** | `app.py:972` masks them for viewer (`r***@d***.example`); recruiter roles still read them | `test_viewer_sees_reviewer_addresses_masked` |
| 13 | Dead review-link mail keeps its key | **Fixed** | Migration 126 trigger `outbox_dead_mail_keyless`: a `review_link` row that goes `dead` loses `url`, `body` and `html` (the revoke path's `scrub_mail` left `html`, which also holds the key); the masked `view` stays; such a row cannot be put back in the queue (it stays dead with "reissue the link"). | `test_dead_review_mail_keeps_no_key` |
| 14 | Mock keeps the full URL in memory | Accepted | tests only; the list hides it | |
| 15, 16 | Key in the URL path; mail scanners | Accepted | see links review | |

## What a presenter may notice

- A text or document upload with no CV evidence is skipped with "not a CV: ...", not scored as a Band D row.
- Event sentences say "moved cv-12 from Band B to A, with a reason" instead of quoting the reason (the Inspector's props still show it to ops roles).
- A band reason over 1,000 characters is refused.
- `viewer` (no role) sees aliases and masked text; a browser that opens the app gets the demo role as before.
