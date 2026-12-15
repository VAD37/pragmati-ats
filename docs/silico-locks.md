# One person locked in one pod: what the backend does

One shared pool of engineers; each client pod has its own jobs, shortlists and guest links. A person's lock comes from their
submittals: final interview (the client approved the interview: a finalist) = SOFT_LOCKED, offer accepted = HARD_LOCKED,
placed = PLACED (`LOCKERS`, `core/ats_core/views.py:15`).

Which locks hold a person for one pod alone is tenant config, `submittal_locks.exclusive_from` (`core/ats_core/config.py:40`,
`views.blocking` at `core/ats_core/views.py:33`):
- Default `OFFER_ACCEPTED`: HARD_LOCKED and PLACED block other pods; finalists in two pods coexist (the send reply lists them in `notices`).
- Silico `INTERVIEW_FINAL` (`tenants/silico.yaml`): a finalist blocks too. First finalist wins.
- Carbon has no pods and sets nothing: it behaves as before (the cross-pod rules only fire on another pod's submittal).

Tests: `core/tests/test_locks.py` (real concurrency: two HTTP clients in threads, a barrier, and a third connection holding the
person's row so both requests queue at once).

| Case | What happens now | Where |
|---|---|---|
| 1. Two moves on one person at once | Every status move first takes the person's row (`SELECT … FROM candidates … FOR UPDATE`), then the submittal row. Moves on one person run one after the other; the lock is recomputed inside that hold, so no last-writer-wins. | `core/ats_core/app.py:1055`, `core/ats_core/locks.py:21` |
| 2. Two pods move the same person to finalist at once (Silico) | One 200, one 409 `{detail, reason: "locked_elsewhere", lock: {status: "SOFT_LOCKED"}}`; never a 500, never a deadlock. The loser cannot move its submittal to finalist, offer or placed while the hold lasts. Test `test_two_pods_race_to_finalist_first_wins`. | `core/ats_core/locks.py:52` |
| 3. Two pods place (or accept an offer for) the same person at once | One 200. The other 409 `locked_elsewhere`, or, for placement, its own submittal was already cancelled by the winner. | `core/ats_core/app.py:1063`, `core/ats_core/locks.py:52` |
| 4. Two finalists or two offers held from before the rule (old data) | Neither is stuck: a submittal already holding a lock as strong as the other pod's may move on; the first to move on wins and the other is then blocked. | `core/ats_core/locks.py:60` |
| 5. A pod sends a shortlist holding a person another job holds | Refused, nothing created: 409 `{detail, reason: "locked", cv_ids}`. Held = HARD_LOCKED or PLACED anywhere else, or (Silico) a finalist in another pod; a finalist in another job of the same pod does not block. Default tenants: a finalist elsewhere does not block, and the reply's `notices` carry `{kind: "soft_locked", cv_ids}`. | `core/ats_core/locks.py:72`, `core/ats_core/locks.py:91`, `core/ats_core/app.py:977` |
| 6. A live guest link in another pod, after the person is held elsewhere | The link shows that person as `{ref, withdrawn: true}`: no score, no profile, no other pod, job or client. Derived from the submittals (no new column, no migration). One `candidate.withdrawn` event per (link, person). Placement also cancels every other open submittal (`cancel_other_submittals`). | `core/ats_core/locks.py:108`, `core/ats_core/locks.py:130`, `db/migrations/110_pod_isolation.sql:27` |
| 7. A reviewer answers for a withdrawn person | Refused: 409 `{detail, reason: "withdrawn"}`, nothing stored. The answer takes the person's row first, so an answer racing a lock is stored before it or refused, never after. | `core/ats_core/app.py:1029`, `core/ats_core/locks.py:148` |
| 8. Release | Pod A moves its finalist or offer to `REJECTED` or `WITHDRAWN` and nothing else holds the person: free in every pod again. Lists drop the chip, sends go, live links show the profile and take answers again. One `lock.released` event ("cand-7 is free again for every pod: Finalist hold released"). | `core/ats_core/locks.py:164`, `core/ats_core/app.py:1084` |
| 9. Ranked list, evidence pane, lock route | `lock: {status, message, blocks}` for another pod's hold only, one query for the whole list (`locks_for`). `blocks: true`: no tick, no send, the pane's primary is off. Never names a pod, job or client. | `core/ats_core/views.py:40`, `core/ats_core/views.py:95`, `core/ats_core/app.py:636` |
| 10. Talent pool | `lock: {status, pod, since, blocks}` (`pod` null for a pod the caller may not see) and `stages`: the submittals the caller may see, each step with its time. The row chip shows no pod. | `core/ats_core/pool.py:51`, `core/ats_core/pool.py:135` |
| 11. Shortlist counts ("k of n answered") | A withdrawn person is left out of `n_items`, `answered` and `decided` on `GET /api/shortlists`, out of `decided_count` on one shortlist, and out of `awaiting` and `decided` on the jobs list. | `core/ats_core/flow.py:248` |
| 12. Pod isolation | Unchanged: a `pod_lead` reads only its own pod's jobs, submittals and links (RLS). Cross-pod facts come from definer functions that return status and pod id only. | `db/migrations/110_pod_isolation.sql:4`, `db/migrations/110_pod_isolation.sql:17` |
| 13. A new job's pod | A pod lead's job is in its pod. Another role may send `pod_id` (the web's pod control); an import from the ERP lands in the pod its unit names; else no pod. | `core/ats_core/app.py:381` |

The web (contract Q, `docs/ux/v2-contract.md`): one lock chip `Locked · finalist`, `Locked · offer` or `Placed`; the pod control
(a recruiter's filter, a pod lead's scope); the stage line in the Pool slide-over; `Mark finalist` on Shortlists, and the toast
`Locked elsewhere` when another pod got there first.
