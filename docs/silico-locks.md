# One person locked in one pod: what the backend does

One shared pool of engineers; each client pod has its own jobs, shortlists and guest links. A person's lock comes from their
submittals: final interview = SOFT_LOCKED, offer accepted = HARD_LOCKED, placed = PLACED (`LOCKERS`, `core/ats_core/views.py:15`).
Code paths below are on branch `ux2-locks`. Tests: `core/tests/test_locks.py` (real concurrency: two HTTP clients in threads, a barrier,
and a third connection holding the person's row so both requests queue at once).

| Case | What happens now | Where |
|---|---|---|
| 1. Two moves on one person at once | Every status move first takes the person's row (`SELECT … FROM candidates … FOR UPDATE`), then the submittal row. Moves on one person run one after the other; the lock is recomputed inside that hold, so no last-writer-wins. | `core/ats_core/app.py:1037`, `core/ats_core/locks.py:21` |
| 2. Two pods place (or accept an offer for) the same person at once | One gets 200. The other gets 409, never a 500 and never a deadlock: `{detail, reason: "locked_elsewhere", lock: {status}}`, or, for placement, its own submittal was already cancelled by the winner (`{detail: "CANCELLED is final; …"}`). Soft locks (final interviews) in two pods still coexist. | `core/ats_core/app.py:1045`, `core/ats_core/locks.py:47` |
| 3. A pod sends a shortlist that holds a person hard-locked or placed by another job | Send refused, nothing created: 409 `{detail, reason: "locked", cv_ids: [...]}`. The web shows it as the generic "link not created" toast today. | `core/ats_core/app.py:924`, `core/ats_core/locks.py:60` |
| 4. A live guest link in another pod, after the person is hard-locked or placed elsewhere | The link shows that person as `{ref, withdrawn: true}`: no score, no profile, no other pod, job or client. Derived from the submittals (no new column, no migration): a released lock un-withdraws them. One `candidate.withdrawn` event per (link, person). Placement also still cancels every other open submittal (`cancel_other_submittals`). | `core/ats_core/app.py:999`, `core/ats_core/locks.py:80`, `core/ats_core/locks.py:100`, `db/migrations/110_pod_isolation.sql:27` |
| 5. A reviewer answers for a withdrawn person | Refused: 409 `{detail, reason: "withdrawn"}`, nothing stored. The answer takes the person's row first, so an answer racing a placement is either stored before it (and stays in the log) or refused, never stored after. | `core/ats_core/app.py:1011`, `core/ats_core/locks.py:118` |
| 6. The recruiter's shortlist view | Each item carries `withdrawn: {at, reason: "no longer available"}` or null. `at` is the time of the locking move. | `core/ats_core/app.py:769` |
| 7. Pod isolation | Unchanged: a `pod_lead` reads only its own pod's jobs, submittals and links (RLS). Cross-pod facts come from definer functions that return status and pod id only; no refusal or placeholder names another pod, job or client. | `db/migrations/110_pod_isolation.sql:4`, `db/migrations/110_pod_isolation.sql:17` |
| 8. Carbon (no pods) | Behaves as before: the cross-pod rules only fire on another pod's submittal, and Carbon has one. The person-row hold is the only new step. | `core/ats_core/locks.py:34` |

Not done in this change: soft-locked people are not yet listed in the send reply's `notices`; the guest "k of n answered" count
and the web guest page do not yet treat a withdrawn person specially (the web reads it as an unanswered profile with no data).
