# Lessons from the old repo

Paths point into the old repo (https://github.com/VAD37/pragmati-ats-prototype). Read them for ideas; do not copy code.

## Keep

- Quotes come from code. The model returns line ids and code copies the text, so a quote is always real CV text. See `app/ai/evidence.py` and the `cv_masked_lines` table in `db/schema.sql`.
- Masking before any LLM call, plus a guard corpus. `scripts/guard_eval.py` runs adversarial CVs through the real mask, injection scan and budget code with mock AI, and exits 1 on any leak. Keep a held-out set of adversarial CVs that builders never see. Only reviewers run it.
- A shared-core manifest checked in CI. `docs/shared-core.json` lists every unit by axis and class. `scripts/shared-core.ts` checks it against the code, prints the split, and fails if a client name appears in core code.
- A telemetry event registry. One file names every event, its fields and the metric it feeds (`app/core/telemetry_registry.py`, `.agents/docs/telemetry/metric-map.md`). An event not in the registry is rejected.
- HCM behind a module boundary. Core code never imports HCM. Carbon turns the module on and Silico never loads it.
- Deploy from a branch CI controls. A Cloudflare tunnel fronts the server. A deployer on the node pulls a `live` branch; CI moves `live` only after main passes (`deploy/`, `docs/deploy.md`).
- Deterministic seed and one reset command. `scripts/demo-reset.mjs` rebuilds demo data to a known state per tenant.
- UX gates that block a merge (added 15 Dec 2026, after the rebuild shipped without them). The old repo's UI quality came from `.agents/GATES.md` U1 to U11: a cold persona read of each screenshot by a fresh small model (`.claude/agents/persona-tester.md`, `.agents/ux/persona-quiz.md`), a screen-check script (`tests/ux/screen-check.mjs`: few items above the fold, one primary button, banned words), word limits (`.agents/ux/design.md` T1 to T7) and contract before code. This repo's version is `docs/ux/gate.md`.
- Health checks in CI. A post-deploy check (`scripts/deploy-check.ts`) polls the live URL until `/deploy-version` shows the pushed commit, then checks that named paths such as `/api/health` answer 200.

## Avoid

- CI gate drift. A lint ceiling (`as` casts 55 > 54) kept main red for days while live stayed frozen on an old commit. Do instead: a red main is the top task. Remove ratchet gates that block a deploy for a style count.
- Docs-only commits that skip code checks. Path filters skipped the code checks on commits that looked docs-only, so CI passed without running them. Do instead: run the full check on every push to main; it is cheap at this size.
- Seed or schema edits that silently wipe the live database. Do instead: a schema change runs a migration, and any reseed is announced in the commit message and followed by a demo reset and a deploy check.
- Worktree and stack bloat on the dev machine. Many worktrees, copied checkouts and old Docker stacks filled the shared PC. Do instead: work on main, at most a few short-lived worktrees inside the repo, and remove Docker things by project name only. Other projects run on that machine, so never `docker prune`.
- Client names hard-coded in seeds and checks. Core code and generic checks named `carbon` and `silico`. Do instead: one deployment per client, the tenant read from deploy config at boot, and the client name only in deploy config and theme tokens.
- Flaky browser walks under Docker load. Headless walks timed out when the stack was busy, mostly on the Pi. Do instead: run walks against an idle stack off the Pi, wait on app state instead of sleeps, and rerun a failure once before calling it real.
- Too many process docs. The old setup grew 14 roles, 17 check files and several status files, and agents spent their time reading them. Do instead: one status file, one decisions log, one gates list, and indexes. Correction, 15 Dec: this meant the old repo's early setup, already pruned there. The lean gates list that remained is under Keep; "fewer docs" never meant "no UX gates".

## Server notes

- The old demo ran on a Raspberry Pi 5 reached through the PC the jump host over VPN. The hardware may be reused; reinstall fresh. The owner provides access. Secrets live in `.env` files on the server, never in git.
- Images must build for arm64. Cold starts are slow on the Pi: Grafana needed a longer start window to finish its migrations (old commit `6834e35`).
- Real AI on the live demo needs a per-tenant budget cap and a cost endpoint, so a runaway loop cannot drain the key.
