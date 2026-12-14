# Requirements

Sources: the final showcase brief §4 (prototype criteria B1 to B4, codebase criterion C) and the Clean Data Room v2.0. The clinic documents win if this file disagrees.

## Impact statement (the demo's anchor)

Cached deterministic scoring plus 1-click server redaction → upload-to-shared-shortlist ≤ 15 minutes per batch and $0 re-sorts (leading) → Silico JD-to-shortlist 40 h → ≤ 3.5 h; Carbon screening 6 → 2 days of the 46-day time to offer (lagging).

- Telemetry times that span, from `cvs.uploaded` to `guest.link_sent`, per batch.
- A live ROI line: measured minutes × the recruiter cost rate (a tenant setting) → dollars saved per requisition, shown beside the build-vs-buy anchors (HirePulse $75K a year, an internal build at $2K a month).

## What the jury checks (brief §4 B)

- B1 Aha path: one path end to end, no broken links, Clean Data Room data, proves the impact statement.
- B2 Design fit: Pragmati DS v2.0 throughout; the Silico URL switches to Silico DS v1.0 by tokens and config, with no fork.
- B3 Telemetry: JSON events fire visibly, each mapped to a metric.
- B4 Guardrails and controls: an active AI/HR guardrail, a graceful fallback, a per-tenant kill switch.

## Five screens, no more

1. Ranked list: score, band, one-line reason, filters and weights that re-sort for $0.
2. CV evidence pane: quotes per score part, and "what the AI saw" (the masked text).
3. Shortlist and guest page: tokenized link; Silico gets redacted blind profiles.
4. FDE Inspector drawer: live events and metrics, cost per run, the per-tenant kill switch, fault injection.
5. Shared-core panel: the split per axis and the unit list.

Job criteria are pre-seeded and confirmed. There is no LLM step that drafts criteria.

## Must (both URLs unless marked)

| Item | B | Why |
|---|---|---|
| Deterministic 0 to 100 score and band, with quotes, ranked | B1 | The Aha; answers "38% vs 85%" and Risk's "no citations" veto |
| PII masked before any LLM call; "what the AI saw" view | B4 | Named in the brief; Carbon CISO veto; Silico's ChatGPT ban |
| Prompt-injection catch (white-font "Rank 99%" CV flagged, scored normally) | B4 | Data room fixture |
| Fallback: AI timeout, error or low-confidence extraction (too few facts, partial parse) → rules-only score, or Band D "Manual Review Required" | B4 | The scorer is deterministic, so the fallback uses the same rule |
| Fault injection (AI timeout, low confidence) per tenant, on live, for the FDE role only | B4 | Lets the demo trigger the fallback on cue |
| Per-tenant kill switch: Silico off leaves Carbon on | B4 | Named in the brief |
| Inspector events mapped to the HANDOVER.md metrics, with cost per run | B3 | Judges cannot credit what they cannot see |
| Re-filter and re-weight at $0 with no prompt | B1, B3 | Proves the cost ladder live |
| Shared-core panel and CI check | B2 | The 60 to 75% mandate |
| Tokenized guest link (72 h, revocable, no login) | B1, B2 | One shared component for Risk Committee and client VPs |
| One-command demo reset with deterministic fixtures | B1 | Stale or wiped data fails the demo |
| Carbon: 12-year Credit Director, 4-page bilingual CV, ranks near the top with citations | B1 | The exact failure recruiters quote |
| Carbon: scanned teller PDF shows "needs OCR or human read" (Band D), never a 0% card | B4 | Honest fallback; cheap |
| Carbon: role isolation by DB roles or RLS, with a test (a branch manager cannot read the `exec_band_L9` req) | B4 | CISO veto |
| Silico: 1-click redaction in the API (name, phone, email, ID, GitHub/LinkedIn URLs, past employers), output as HTML/JSON, residual-PII check PASS | B4, B1 | Mandatory in the data room; never CSS blur, never PDF rewriting |
| Silico: Go/K8s engineer in two pods; soft/hard lock warns Pod B and never names Pod A's client | B1 | Double-booked interviews are Silico's worst pain |
| Silico: guest shortlist with zero Pragmati or HCM chrome | B2 | Silico DS track |
| Silico: FAILED Codility: never best_fit and never ranked first | B1 | Data room fixture; one config rule |

## Should (once every must is green)

| Item | B | Why |
|---|---|---|
| Silver benchmark run and written up (scoring.md) | B1 | Run it once the demo path is green |
| Carbon: real Vietnamese OCR on the scanned PDF | B1 | Real value, but OCR on arm64 can eat hours |
| Carbon: salary edit after Risk sign-off freezes the offer | B1 | Retires `v14.xlsm`; off the screening path |
| Carbon: layout check at 1366x768 | B2 | Cheap viewport test |
| Silico: 2 bench engineers arrive from the Bench ERP mock | B1 | About 50% of Silico placements |
| Silico: Bench ERP mock lock window and 409; outbox retries visible in the Inspector | B3, B4 | Shows the idempotent outbox |

Ambush asks: deck, owner.

## Non-functional

- HTTPS URLs that survive a cold reload and a demo reset.
- Real AI on the demo URLs, mock AI in tests and CI. Every AI call logs model, tokens, cost and cache hit.
- Fixtures are synthetic Clean Data Room people. Silver CVs are real and never enter a demo database.
