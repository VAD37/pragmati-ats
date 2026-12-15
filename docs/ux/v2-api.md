# UX v2 API: jobs restore + no login (J-api, 15 Dec)

Backend branch `ux2-api`. JSON everywhere; cookie session `ats_role` (signed). Errors are FastAPI `{detail}` unless shown otherwise.
Writer roles = every role except `viewer`. Mock these shapes exactly.

## Session (no login, no ops code)

`GET /api/session` -> `200`
```json
{"role": "recruiter", "roles": ["fde", "recruiter", "branch_manager", "risk_committee", "exec_hr", "admin"], "ops_roles": []}
```
- A browser with **no valid `ats_role` cookie** gets the tenant's demo role (`recruiter` on both tenants) on this call: the reply says `recruiter` and sets the cookie. So call `GET /api/session` once at boot before any write.
- `ops_roles` is always `[]` (kept for old clients). `ops_configured` is **gone**. There is no `ops_code` field anywhere; a sent `ops_code` is ignored.
- Pod tenants (Silico) also return `pod`, `pod_roles`, `pods` as before.

`POST /api/session {role, pod?}` -> `200` same shape as GET. Any role in `roles` (or `viewer`) works with no code. `400 {detail:"unknown role"}`; `429` after 10 switches a minute from one IP.

## Jobs list

`GET /api/jobs` -> `200` (RLS filtered: a role sees only its pod / tier)
```json
[{"id": "cb-ccm", "title": "Corporate Credit Manager", "unit": "Corporate Banking", "confidentiality": "standard",
  "demo_batch_size": 6, "cv_count": 12, "band_counts": {"A": 2, "B": 4, "C": 5, "D": 1},
  "created_at": "2026-12-15T08:00:00+00:00", "created_by": null,
  "flagged_open": 1, "sent": 2, "answered": 1, "pool_ranked": true}]
```
- `created_by`: `null` for seeded jobs; the creating role (for example `"recruiter"`) for a job made in the demo.
- `flagged_open`: CVs with an integrity finding and no review yet.
- `sent`: distinct candidates on a review link that is not revoked and not expired.
- `answered`: guest answers received (latest per candidate ref and link).
- `pool_ranked`: the job has at least one score.
- Order: seeded jobs by id, then created jobs newest first.

## Draft criteria from a pasted JD

`POST /api/jobs/draft {"text": "<job description>"}` (writer roles) -> `200`
```json
{"title": "Senior Java Engineer", "unit": null,
 "criteria": {"title": "Senior Java Engineer", "role_family": "backend", "required_years": 5,
              "must_haves": [{"id": "m1", "text": "Java and Spring Boot services", "keywords": ["java", "spring boot|spring"]}],
              "skills": ["java", "kafka", "postgresql"],
              "nice_to_haves": [{"id": "n1", "text": "Kubernetes", "keywords": ["kubernetes|k8s"]}]},
 "source": "ai", "similar_job_id": null, "cost_usd": 0.0021, "masked": 2, "fallback_reason": null}
```
- `criteria` is the exact `Criteria` shape the scorer reads (`core/ats_core/pipeline/score.py`); it also carries `title` and `role_family` (required by the scorer). `role_family` is one of backend, frontend, fullstack, data, devops, security, credit, teller, management, mobile, qa, other.
- `keywords`: every entry is required; `"a|b"` inside one entry means either word.
- `source`: `ai` (one Haiku call on the masked text), `keywords` (no AI: deterministic extraction from the text), `similar` (too little in the text: criteria cloned from `similar_job_id`, a job the caller can see).
- `fallback_reason` when not `ai`: `ai_off` | `budget` | `ai_quota` | `ai_error` | `ai_timeout` | `fault` | `no_ai`. Never an error to the user.
- `masked`: lines dropped or masked before the AI saw the text (pay, email, phone, link, contact lines).
- `400` text missing or shorter than 30 characters; `413` text longer than 20,000 characters; `403` viewer; `429` more than 10 drafts in 10 minutes from one IP.

## Create a job

`POST /api/jobs {"title", "unit"?, "criteria", "jd_text"?}` (writer roles) -> `201`
```json
{"id": "senior-java-engineer", "title": "Senior Java Engineer", "unit": null}
```
- `id` is a slug of the title (max 40 chars); a clash gets `-2`, `-3`, ...
- The job goes into the caller's pod (pod roles) or no pod; confidentiality is always `standard`.
- `422` when the criteria are refused:
```json
{"detail": "criteria refused", "reasons": ["criterion must_haves[1].text: \"Male, under 30\" refers to gender (\"male\"). ..."]}
```
  Reasons come from `criteria_lint.assert_criteria` (protected attributes) and shape checks (title missing, no must-have, a must-have with no text, more than 12 must-haves, `required_years` not 0–40).
- `413` `jd_text` longer than 20,000 characters; `403` viewer; `429` more than 5 jobs in 10 minutes from one IP.
- A created job is removed by the next demo reset.

## Rank the existing pool for a job

`POST /api/jobs/{id}/score-pool` (writer roles, no body) -> `202`
```json
{"run_id": 42, "n": 18, "already": 0, "est_cost_usd": 0.0089}
```
- Copies the latest CV of every candidate the caller can see (other jobs) into this job and scores it against this job's criteria.
- Progress: the existing `GET /api/runs/{run_id}` (`items[].filename` is `cv-<source cv id>`). When it is done, `GET /api/jobs/{id}/ranked` lists the pool.
- Idempotent: a second call copies nobody twice. With nothing left to do it answers `200 {"run_id": null, "n": 0, "already": 18, "est_cost_usd": 0}`.
- Cost goes through the per-run reservation and the tenant AI allowance; with AI off or over budget, keyword rules score it ($0).
- `404` job not found (or not visible); `403` viewer; `429` more than 5 pool runs in 10 minutes from one IP.
