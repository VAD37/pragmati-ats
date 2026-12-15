# UX v2 kit

Import from `components/ui`. Live reference: `/kit` (dev only). CSS: `styles/base.css` (`legacy.css` = pre-v2 classes, do not use).
One layout for both tenants: never branch page-body DOM on tenant; tokens, density and `term()` words do the rest.

## Primitives
- `Button` `{variant: 'primary'|'ghost'|'icon'|'danger', icon?, size?: 'sm', busy?, title?}` + button props. One `primary` per surface; `icon` needs `title`.
- `Icon` `{name, size=16, label?}`. Names: plus upload download send link copy check x search filter sliders chevron-right chevron-down chevron-left flag shield eye user users briefcase clock refresh more help external home list layers activity trash lock file panel.
- `BandChip` `{band, score?, size?: 'sm', keyword?}`. Score chip: `96%` in the locked band colour; letter + DS label in `title`. `keyword` → muted `Keyword Match`.
- `Tag` `{children, icon?, title?}`. Quiet neutral chip, 1–2 words.
- `Flag` `{children, tone: 'warn'|'lock'|'info', title?}`. The one attention pill a row may carry.
- `Facts` `{title, label?, items?: ReactNode[], tone?: 'neutral'|'warn'|'lock'|'info'|'ok', icon?, action?}`. Title, `Found:`, bullets. No sentences.
- `Disclosure` `{label, count?, defaultOpen?, icon?}`. Hide weights, met criteria, extras.
- `Menu` `{label, icon?, items: {id,label,icon?,onSelect?,to?,checked?,danger?,disabled?}[], align?, iconOnly?}`. "Add CVs", "More".
- `FilterChip` `{active, onClick, count?, title?}`: DS 4.2 filter chip. Use it for the band tabs (`Band` label, then `A 2` …), `Flagged`, Bench.
- `Segmented` `{options: {id,label,count?}[], value, onChange, label, size?: 'sm', testId?}`. Exclusive views (not filters).
- `StatRow` > `StatTile` `{value, label, hint?, to?}`. Big tabular number + label.
- `Stepper` `{steps: string[], current}`.
- `PageHead` `{title, meta?, primary?, secondary?, crumb?: {label,to}[]}`. Title and crumb also feed the shell breadcrumb; do not render your own.
- `Card` `{title?, count?, action?, flush?}`. `flush` for lists and tables.
- `SlideOver` `{title, meta?, onClose, footer?, testId='evidence'}`. Right 40% pane; sits in `.split`, Esc closes. `footer` is the sticky slot for the pane's one primary.
- `Drawer` `{title, meta?, width?: 480|640|960, onClose, footer?, testId='drawer', surface?}`: over-the-page drawer (Add CVs, Inspector, Blind CV), sticky footer; root gets `data-surface={surface ?? testId}` (contract M), so never set it from an effect.
- `Modal` `{title, width?: 440|560, footer?, onClose?, blocking?}`. Footer: ghost(s) then one primary. `blocking` for FinOps and compliance gates (Esc does not close).
- `Toast` `{msg, kind?}`; screens call `useApp().toast(msg, 'ok'|'err')`.
- `EmptyState` `{title, icon?, action?}` · `ErrorState` `{title, onRetry?}` · `Skeleton` `{rows?}`. Title only.
- `MustMeter` `{met, total, partial?, label?}`. "9 of 15 must-haves" + thin meter. Evidence pane only.
- `CriteriaList` `{items: {id,text,verdict,quote?}[], metLabel?}`. Unmet first, one line each, quote on expand, met folded when total > 6.
- `EditableList` `{title, items: string[], onChange, placeholder?, max?}`. One-line editable rows, count in heading, scrolls inside.
- `BandBar` `{counts: {A,B,C,D}, legend?}`. Thin stacked bar for a job row.
- `WhyBox` `{value, onChange, label, min=20}`: the 20+ character justification with its n/20 counter. `ApprovalGraph` `{nodes: {label, state: Pending|Approved|Hold|Declined|SLA Escalated|Auto-Reminder Sent}[]}` (K3, DS 5.3.5): each state has its own icon and tone (escalated = band C amber + flag, reminder = info + send); the two SLA states render only when the data carries them (a chased reviewer's `sla`).
- `fmtTime(iso)` → `{text, title}` (`12 Dec 2026, 14:35 ICT`, ISO UTC in title; spread on `<time>`), `fmtVnd(n)` → `1.450.000.000 ₫`: both in `core/util`. Use them for every time and VND value.
- `TrustChip` `{children, icon?}` (`PII Redacted Pre-Inference`, `RLS Context Verified`) · `IngestBadge` `{ingest, pages?}` · `CachedDot` `{label}` (`DS.cachedFree` / `DS.cachedInstant`). DS literals live in `DS` (strings), stay English, carry `data-ds`.

## Shell hooks
- `guideDone(key)` from `components/Guide`: call when your step completes. Keys: `open` (list rendered), `evidence` (pane opened), `send` (link created), `answer` (guest answer saved), `newjob` (job created), `inspector` (shell does this).
- `setGuideGuestUrl(url)` / `getGuideGuestUrl()`: E stores the newest guest link; Guide step 4 opens it in a new tab.
- `useRailCollapse()(true|false)` from `components/Shell`: call while the slide-over is open.
- Guide placement is the shell's: on Home (≥ 1280px, no overlay) the open guide takes its own right column; everywhere else it is the top-bar pill `Guide · 2 of 6`, whose popover drops below any primary it would cover. Never pad a page to dodge it.
- Page body = `<main>` (the scroll area; `.page` grows, `.page-fill` fits). Shell parts carry `data-testid="shell-nav"`: rail, top bar, banners, guide column, toasts, the footer line at the end of `main`, and PageHead's back link (top-nav shell only).
- Inspector: `useApp().setInspectorOpen(true)`. Role: `useApp().setRole(role)` (no code). Unbuilt nav items route to `/soon/:key` (shell owns it).
- Inspector faults the shell shows: `health.fault === 'payroll_lock'` → Carbon banner `VN-PaySync 48h Payroll Lock Active`; `'erp_lock'` → Silico amber ERP pill. Constants in `components/Shell`.

## Languages (EN | VI)
- Your `strings/<group>.ts` exports `en` and `vi: typeof en` (same keys, type-checked). `vi` starts as a copy of `en`: translate your own.
- Read copy through `S` (or `GUIDE`) at render time, never at module top level: `S.key` answers in the current language.
- Tenant words: `useApp().term(key, fallback)`; Vietnamese values in `strings/terms.ts`. `useApp().lang` if you must branch.
- Vietnamese: full diacritics, sentence case, no uppercase words. DS literals, CV text, names and server labels stay as they are.
- Named tables (`DEG`, `INTEG`, `SECOND`, `INSPECTOR`) are English only today; wrap with `byLang(en, vi)` from `strings/lang` to translate.

## Classes
- Layout: `.page` (+ `.page-narrow` 720px, `.page-wide`, `.page-fill` for inner scroll), `.split` > `.split-list` + `<SlideOver>`, `.toolbar`, `.form-foot`.
- List: `ul.list` > `li` > `.list-row` (`.sel` selected, `.list-row-tall` two-line) with `.row-title`, `.row-name` (fixed 196px), `.row-sub`, `.row-tags`, `.row-bar`.
- Form: `.field` > `.field-label` + `.input` | `.select` | `.textarea`, `.field-err`, `.check`, `.search` (icon + `.input`).
- AI framing outside the pane: `.ai-tag` (`AI draft`), `.ai-box` (AI tint + border). Banner: `Banner` `{kind: warn|lock|info}` (shell slot only).
- Text: `.num` (every number), `.mono`, `.muted`, `.sec`, `.sr`. Flex: `.row`, `.wrap`, `.grow`, `.stack`.

## Recipes
Page:
```tsx
<div className="page">
  <PageHead title={job.title} meta={`${unit} · ${n} CVs`} crumb={[{ label: term('job_plural', 'Jobs'), to: '/' }]}
    secondary={<Menu label="Add CVs" icon="upload" items={…} />} primary={<Button variant="primary" icon="send">…</Button>} />
  …
</div>
```
List + slide-over (job page):
```tsx
<div className="page page-wide page-fill">
  <PageHead … />
  <div className="split">
    <div className="split-list">
      <div className="toolbar" data-testid="filters"><Segmented … /><label className="search"><Icon name="search" /><input className="input" /></label></div>
      <Card flush><ul className="list">{rows.map(row)}</ul></Card>
    </div>
    {open && <SlideOver title={name} onClose={close} footer={…}>…</SlideOver>}
  </div>
</div>
```
Row (one line, ≤ 10 words, no must-have dots, no reason text):
```tsx
<div className={`list-row ${sel ? 'sel' : ''}`} data-testid="row" role="button" tabIndex={0}>
  <input type="checkbox" className="check" /> <strong className="row-title row-name">{name}</strong>
  <BandChip band={band} score={score} /> <span className="row-tags grow">{tags.slice(0, 3).map((t) => <Tag key={t}>{t}</Tag>)}</span>
  {flag && <Flag>{flag}</Flag>}
</div>
```
Two columns (Carbon guest packet, DS 3.2): `<div className="two-col">` CV card left (with `IngestBadge`), evidence card right (with `TrustChip`s); centred, max 1200px, one column under 760px.
Form step (new job): `.page.page-narrow` > `PageHead` > `Stepper` > `Card` with `.field`s or `EditableList` > `.form-foot` (ghost, then primary).

## data-testid (required)
`page-title` (PageHead sets it) · `primary-action` (Button primary sets it; add it yourself on a primary `<Link className="btn btn-primary">`) · `row` · `band-chip` (BandChip) · `tag` (Tag) · `flag` (Flag) · `evidence` (SlideOver) · `guide` · `role-switch` · `filters`.
Also mark the one primary per surface with `data-primary` (contract 0.2).

## Rules
One primary per surface. Icons on actions. Title plus facts; no sentence that explains, reassures or instructs. A fact shows once per screen.
Tokens only in CSS (no hex). No uppercase, line-height ≥ 1.45 on body text (Vietnamese). Add strings to your own `strings/<group>.ts`.
