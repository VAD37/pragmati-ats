# CLAUDE.md

Pragmati ATS prototype, rebuilt from the handover pack. One shared core, two deployments (Carbon Bank with the HCM module, Silico white label). Deadline: URLs live Tue 15 Dec 2026 20:00 GMT+7, then freeze.

Index only.
- [Screening brief](handover/screening-brief.md) covers the Anthropic provider, per-run ceiling, manipulation tests and spending history.
- [handover/](handover/): the owner's pack (HANDOVER.md, product, requirements, scoring, design-system, lessons). Product truth.
- [sources/](sources/): brief and 12 Dec clinic documents (data room v2.0, DS specs, previews). They win over everything.
- [docs/contract.md](docs/contract.md): layout, ownership, interfaces, API, events. Read before any change.
- [docs/case-study-intake.md](docs/case-study-intake.md): automated intake demo (job-board pull, six gaming CVs, integrity report, a person decides).
- [docs/ux/gate.md](docs/ux/gate.md): the UI gate. **Read before any change under `web/src`.** Persona and budgets before build; metrics, cold persona walks and design critique before merge. Cut features, never gates.
- [DECISIONS.md](DECISIONS.md): every decision, one line of why, how to undo.
- [STATUS.md](STATUS.md): URLs, commits, demo path, metrics, what is mocked or broken.
- `silver/`: benchmark scripts and JD front matter. CV text and labels stay in `.agents/local/silver/` (gitignored, never commit).
