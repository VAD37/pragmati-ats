# Architecture (target design)

Owner: system architect. Every builder reads this with `docs/contract.md`. Where code and this file disagree, the code is drifting; say so in your report. Sources win over this file: data room v2.0 §4 (shared-core matrix), §5.1 (data model), FEAT-07 ports; brief §4 M1, B2, C; `handover/product.md` "Shape"; `handover/design-system.md` §2 and §6.

## 1. Shape

One core, two deployments. Each deployment runs the same API image and the same web build with its own database. `ATS_TENANT` picks `tenants/<name>.yaml` at boot; that file, the tenant theme and the tenant adapters are the only places a client exists.

```
             tenants/<name>.yaml  (identity, flags, terminology, rules, adapters list)
                      |
  web/src/tenant/* -->|  composition root (main.tsx / create_app)
  (tokens, wordmark)  |
   +------------------v-------------------------------------------+
   | CORE  ats_core + web/src/core                                |
   |  pipeline: parse > mask > guard > extract > score > redact   |
   |  domain: candidate master, submittals, locks, guest links    |
   |  workflows: runs, ranking + tenant rules, shortlist, outbox  |
   |  telemetry registry, metrics, inspector, RLS, API, base UI   |
   +--+-----------+-------------+-------------+-------------+-----+
      | AIPort    | Identity    | PositionBud | HireEvent   | BenchSupply   <- ports (Protocols in core)
   +--v--+     +--v--+       +--v------+   +--v--------+  +-v--------+
   |Anthr|     |mock |       |peoplecore|  |vn_paysync |  |bench_erp |   <- adapters (by name from config)
   |Mock |     |role |       |  (HCM)   |  |bench_erp  |  |  null    |
   +-----+     +-----+       +----------+  +-----------+  +----------+
      shared infra adapters    Carbon-only HCM module      Silico-only
   Postgres per deployment: FORCE RLS, SET LOCAL ROLE ats_app + app.role per transaction
```

## 2. Ports (FEAT-07)

Ports are Protocols in `core/ats_core/ports.py` (AIPort sits in `pipeline/`). Core calls a port; it never imports an adapter. `load_adapters()` imports `adapters.<name>` from the tenant `adapters:` list. A port no tenant fills gets a null adapter, never an `if` in core.

| Port | Core calls it when | Carbon | Silico |
|---|---|---|---|
| `AIPort.extract(masked, prompt_version)` | extraction on a cache miss | shared: Anthropic / Mock | same |
| `IdentityPort.resolve(request) -> role` | every request (today: mock role cookie in `app.py`) | mock sign-in | mock sign-in |
| `PositionBudgetPort.check(req_id, amount)` | before an offer or shortlist on a budgeted req | `peoplecore_budget` (15% cap, 30-day overlap slot) | null (0 HCM rows) |
| `HireEventPort.deliver(body, headers) -> DeliveryResult` | outbox sends `placement` / pre-hire events | `vn_paysync` (48h lock: hold and retry) | `bench_erp` (409 = duplicate, 01:00-01:30 ICT lock) |
| `BenchSupplyPort.list_rolloffs()` | intake and demo reset bring bench engineers in | null | `bench_erp` |
| approval route (`matrix_approval`) | later: a configurable DAG engine in core, route from config | Branch + Risk, salary-edit freeze | Pod Lead + Client Review |

Adapter rules: an adapter maps a vendor's quirks (status codes, lock windows, field names) to the port's result type. Core sees `ok | duplicate | retry | dead`, never a vendor code. Mock external systems (the fake ERP, fake PeopleCore) live beside the adapter under `/mock/*` and are simulators, not product code.

## 3. Tenant config is the only identity

`tenants/<name>.yaml` holds: `id` (theme id for `data-tenant`), `tenant_mode`, `ui` (TenantUIConfig: `shellLayout`, `density`, `showCoreHcmChrome`, `showRecruiterFinOpsPopups`, `terminology`, `brand`, `guestActions`, `hcmModules`), `guest` (`always_blind`, `reason_min`, `ref_prefix`, `default_hours`), `permissions` (role lists per capability), `candidate_master` (`agency_ownership_days`, `submittal_locks`), `rules`, `cost`, `ai`, `employer_aliases`, `rls` (tiers and readers), `vocab_packs`, `adapters`.

- Behaviour differences come from a named flag or value, never from the tenant id, theme id or `tenant_mode` used as a stand-in for "which client".
- Words differ through `ui.terminology` only. A core string that names a pod, branch, bench or a vendor is drift.
- Role names are data: core asks `can(role, "inspect")`, it never lists `"pod_lead"` or `"exec_hr"`.
- The browser gets the public part of the config from `/api/tenant`; the web app never keeps its own copy of a tenant value.

## 4. HCM module boundary

HCM (PeopleCore budget, VN-PaySync, matrix approval, HCM rail chrome) is a module: Carbon lists it in `adapters:` and `ui.hcmModules`; Silico never loads it. Core has no import, no module name and no HCM table. Test: booting with `tenants/silico.yaml` loads no HCM adapter and the UI shows no HCM chrome.

## 5. Data

- One Postgres per deployment; migrations in `db/migrations/` are core and identical for every tenant. Tenant data (tiers, units, seeds) comes from config or `fixtures/seed/<name>.json` at boot or reset, never from a migration.
- RLS: every request runs in one transaction with `SET LOCAL ROLE ats_app` and `set_config('app.role', role, true)`; `FORCE ROW LEVEL SECURITY` on jobs and job-linked tables; the tier-to-role map is filled from `rls:` in config and replaced, not appended, on boot.
- Data model per §5.1: `candidates` (tenant-wide master, `dedupe_hash`, `source_type`, `agency_ownership_expires_at`, `bench_rolloff_date`, `global_lock_status`) 1-to-many `submittals` (`candidate_id`, `job_id`, unit, status). One org-unit concept (`units`), labelled "Branch" or "Client Pod" by terminology; a unit's client name never leaves the server.

## 6. Events and outbox

- `core/ats_core/telemetry/registry.py` names every event and its metric; `emit()` rejects unknown names. New event = registry line + DECISIONS line.
- Outbox: one row per outbound message (`kind`, `port`, `payload` with `schema: <kind>.v1`, unique `idempotency_key`); HMAC-SHA256 `X-Signature`; exponential backoff; `dead` after max attempts; `outbox.sent` / `outbox.retry` events. Dispatch uses the row's `port`, so two tenants' adapters never compete for one slot.

## 7. Web: core and tenant theme

- `web/src/core/` holds every screen and component; `web/src/tenant/` holds token overrides (`:root[data-tenant='<id>']`) and brand assets. No component forks.
- Core never imports `web/src/tenant`. The composition root (`main.tsx`) loads tenant CSS and registers brand slots; core renders whatever the slot holds.
- Components read `--prg-*` tokens only. `--sil-*` tokens are read by `silico.css` and `SIL-*` parts only; a core rule that needs a tenant colour gets a semantic `--prg-*` token that the tenant file overrides.

## 8. What counts as core, adapter, config

Count capability units per axis (brief §4 M1: "not literal lines of code"); LOC is shown beside it as a second view. Exclude tests, dev mocks (`web/src/mock`), test setup, fixtures and external-system simulators.

| Axis | Core (built once) | Adapter (tenant code behind a port) | Config (tenant data, no code) |
|---|---|---|---|
| Functional modules | pipeline, candidate master, submittals and locks, guest links, telemetry, outbox, ports and loader, rules engine, RLS | `peoplecore_budget`, `vn_paysync`, `matrix_approval` (Carbon HCM module); `bench_erp` (Silico) | adapters list per tenant |
| Core workflows | upload to ranked list, $0 re-sort, evidence, override, shortlist, guest link and answer, submittal to placement, kill/fallback/fault, reset | none | cold-batch modal, guest actions and reason rules, restricted tiers (Carbon); always-blind, FAILED-assessment rule, pod-lock and agency-window policy (Silico) |
| Backend and AI services | parse, mask, guard, AIPort, cache, rules-only fallback, scorer, redaction engine, metrics, registry | AI vendor adapters are shared infra and count as core | vocabulary packs (banking, engineering), employer aliases, model and budget |
| API contracts | `/api/*` routes, port Protocols, outbox envelope `<kind>.v1` | `/mock/*` contract each adapter speaks | none |
| Base UI components | tokens.css (DS v2.0), base.css, Shell, kit, the five screens, i18n | none | `silico.css` token layer, wordmark, terminology and brand values, HCM module list |

Grey cases decided: the blind-redaction engine is core, Silico's always-on policy and alias map are config; the lock state machine is core (§5.1), its enablement and wording are config; a skills matcher is core, the word lists it matches are config packs.

## 9. Rules every change keeps

1. No client name, client system name (PeopleCore, VN-PaySync, Bench ERP), tier name or client role in `core/`, `web/src/core/` or `db/migrations/`.
2. Core never imports `adapters/` or `web/src/tenant/`; adapters may import core.
3. Behaviour from flags and values in config, never from tenant id, theme id or `tenant_mode` as a proxy.
4. No forked components or per-tenant copies of a screen, schema table or config.
5. Every port a tenant lists is called by core on a real path; an unused port is a stub and is reported as one.
6. Every event is in the registry; every outbound call goes through the outbox.
7. The shared-core manifest is honest first and in range second: never reclassify a unit to move the number.

Check before you push: `grep -rniE 'carbon|silico|peoplecore|paysync|bench.?erp|exec_band|pod_lead' core/ats_core web/src/core db/migrations` (expect only generic words such as `bench` flags), `grep -rnE "tenant_mode ===|theme ===|from '../../tenant'" web/src/core`, then `uv run --no-project python scripts/shared_core.py`.
