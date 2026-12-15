# End-to-end (stack only)

The Playwright walks (`walk.spec.ts`, `degraded.spec.ts`) were deleted on 15 Dec 2026: they asserted the pre-v2 UI (table rows, the batch drawer text, the allowance modal, "Instruction in CV ignored") and could not pass, and no gate ran them.

What replaced them:
- **UI gate:** `tests/ux/` (see its README). Measures every screen state on both tenants against `docs/ux/v2-contract.md`, in the mock UI.
- **Screens and flows:** the vitest suites under `web/src` (`web/src/mock/*.test.tsx`, `web/src/core/screens/*.test.tsx`), run with `npx vitest run` in `web/`.
- **Backend:** pytest under `core/tests` (guest links, locks, degraded mode, telemetry).
- **Live smoke:** `scripts/e2e.sh live <carbon|silico|all>` still works. It runs `scripts/live_smoke.py`: GET requests only, zero AI cost.

What is left here is the throwaway stack: `compose.e2e.yml`, `Caddyfile.e2e` and `playwright.config.ts`. `scripts/e2e.sh local` brings the stack up, but there are no specs to run on it. A new spec belongs under `tests/e2e/tests/`, written against `data-testid` ids (`docs/ux/v2-contract.md` section M), not against text.
