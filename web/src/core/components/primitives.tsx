// UX v2 kit: small, typed, no copy of their own. Props and recipes: KIT.md. Live reference: /kit.
import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type { Band } from '../types';
import { BAND_TEXT, DEG, DS, S } from '../strings';
import { Icon, type IconName } from './Icon';
import { useShellHead, type Crumb } from './shellCtx';

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ');

/* ---------- Button ---------- */
export interface ButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'title'> {
  /** primary: one per screen. ghost: every other labelled action. icon: icon only, `title` required. */
  variant?: 'primary' | 'ghost' | 'icon' | 'danger';
  icon?: IconName;
  size?: 'sm' | 'md';
  title?: string;
  busy?: boolean;
}
export function Button({ variant = 'ghost', icon, size = 'md', busy, children, className, title, disabled, ...rest }: ButtonProps) {
  const isIcon = variant === 'icon';
  return (
    <button type="button" {...rest} disabled={disabled || busy} title={title} aria-label={isIcon ? title : rest['aria-label']}
      data-testid={variant === 'primary' ? 'primary-action' : (rest as { 'data-testid'?: string })['data-testid']}
      className={cx('btn', `btn-${variant}`, size === 'sm' && 'btn-sm', className)}>
      {busy ? <i className="spin" /> : icon && <Icon name={icon} />}
      {!isIcon && children}
    </button>
  );
}

/* ---------- Score chip, tag, flag ---------- */
/** The one place a band shows in a row: the percentage in the locked band colour. Letter and DS label sit in the title.
 *  `keyword` (scored by rules while AI is paused): a muted slate 'Keyword Match' chip, the keyword score in the title only. */
export function BandChip({ band, score, size = 'md', keyword, why }: { band: Band; score?: number | null; size?: 'sm' | 'md'; keyword?: boolean; why?: string }) {
  const text = keyword ? DEG.chip : score == null ? band : `${Math.round(score)}%`;
  const label = `Band ${band} · ${BAND_TEXT[band]}${score == null ? '' : ` · ${Math.round(score)}%`}${keyword ? ' · keyword match' : ''}`;
  return <span className={cx('score', `score-${band.toLowerCase()}`, size === 'sm' && 'score-sm', keyword && 'score-kw')} data-testid="band-chip" data-band={band} title={why ? `${label} · ${why}` : label} aria-label={label}>{text}</span>;
}

/** Quiet neutral chip: one or two words. At most three per row. */
export function Tag({ children, icon, title }: { children: ReactNode; icon?: IconName; title?: string }) {
  return <span className="tag" data-testid="tag" title={title}>{icon && <Icon name={icon} size={12} />}{children}</span>;
}

/** The single attention pill a row may carry. warn = needs a look, lock = blocked, info = neutral notice. */
export function Flag({ children, tone = 'warn', title }: { children: ReactNode; tone?: 'warn' | 'lock' | 'info'; title?: string }) {
  return <span className={cx('flag', `flag-${tone}`)} data-testid="flag" title={title}><Icon name={tone === 'lock' ? 'lock' : 'flag'} size={12} />{children}</span>;
}

/* ---------- Facts: a title plus a bare list ---------- */
export function Facts({ title, label, items, tone = 'neutral', icon, action, children }: {
  title: string; label?: string; items?: ReactNode[]; tone?: 'neutral' | 'warn' | 'lock' | 'info' | 'ok'; icon?: IconName; action?: ReactNode; children?: ReactNode;
}) {
  return (
    <section className={cx('facts', `facts-${tone}`)}>
      <header className="facts-head">
        {icon && <Icon name={icon} />}
        <h3>{title}</h3>
        {action && <span className="facts-action">{action}</span>}
      </header>
      {label && <div className="facts-label">{label}:</div>}
      {items && items.length > 0 && <ul className="facts-list">{items.map((it, i) => <li key={i}>{it}</li>)}</ul>}
      {children}
    </section>
  );
}

/* ---------- Disclosure, Menu, Segmented ---------- */
export function Disclosure({ label, count, defaultOpen = false, children, icon }: { label: string; count?: number; defaultOpen?: boolean; children: ReactNode; icon?: IconName }) {
  const [open, setOpen] = useState(defaultOpen);
  const id = useId();
  return (
    <div className={cx('disc', open && 'open')}>
      <button type="button" className="disc-btn" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <Icon name={open ? 'chevron-down' : 'chevron-right'} size={14} />
        {icon && <Icon name={icon} />}
        <span>{label}</span>
        {count !== undefined && <span className="count num">{count}</span>}
      </button>
      {open && <div className="disc-body" id={id}>{children}</div>}
    </div>
  );
}

export interface MenuItem { id: string; label: string; icon?: IconName; onSelect?: () => void; to?: string; disabled?: boolean; checked?: boolean; danger?: boolean }
/** Button + popover list. `icon` alone gives an icon-only trigger (label becomes its title). */
export function Menu({ label, icon, items, align = 'right', variant = 'ghost', iconOnly }: {
  label: string; icon?: IconName; items: MenuItem[]; align?: 'left' | 'right'; variant?: 'ghost' | 'primary'; iconOnly?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', away);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('mousedown', away); document.removeEventListener('keydown', esc); };
  }, [open]);
  return (
    <div className="menu-wrap" ref={ref}>
      <button type="button" className={cx('btn', iconOnly ? 'btn-icon' : `btn-${variant}`)} aria-haspopup="menu" aria-expanded={open} title={iconOnly ? label : undefined} aria-label={iconOnly ? label : undefined} onClick={() => setOpen(!open)}>
        {icon && <Icon name={icon} />}
        {!iconOnly && <span>{label}</span>}
        {!iconOnly && <Icon name="chevron-down" size={14} />}
      </button>
      {open && (
        <div className={cx('menu', align === 'left' && 'menu-left')} role="menu">
          {items.map((it) => {
            const inner = <>{it.icon && <Icon name={it.icon} />}<span className="grow">{it.label}</span>{it.checked && <Icon name="check" />}</>;
            const cls = cx('menu-item', it.danger && 'danger');
            return it.to
              ? <Link key={it.id} to={it.to} role="menuitem" className={cls} onClick={() => setOpen(false)}>{inner}</Link>
              : <button key={it.id} type="button" role={it.checked === undefined ? 'menuitem' : 'menuitemradio'} aria-checked={it.checked} className={cls} disabled={it.disabled} onClick={() => { setOpen(false); it.onSelect?.(); }}>{inner}</button>;
          })}
        </div>
      )}
    </div>
  );
}

export function Segmented<T extends string>({ options, value, onChange, label, size = 'md', testId }: {
  options: { id: T; label: string; count?: number }[]; value: T; onChange: (v: T) => void; label: string; size?: 'sm' | 'md'; testId?: string;
}) {
  return (
    <div className={cx('seg', size === 'sm' && 'seg-sm')} role="radiogroup" aria-label={label} data-testid={testId}>
      {options.map((o) => (
        <button key={o.id} type="button" role="radio" aria-checked={o.id === value} className="seg-item" onClick={() => o.id !== value && onChange(o.id)}>
          {o.label}{o.count !== undefined && <span className="num seg-count">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

/* ---------- StatTile, Stepper, PageHead, Card ---------- */
export function StatTile({ value, label, hint, to }: { value: ReactNode; label: string; hint?: string; to?: string }) {
  const body = <><span className="stat-v num">{value}</span><span className="stat-k">{label}</span>{hint && <span className="stat-h">{hint}</span>}</>;
  return to ? <Link to={to} className="stat">{body}</Link> : <div className="stat">{body}</div>;
}
/** Wrap tiles so they share one bordered strip: <StatRow><StatTile/>…</StatRow>. */
export function StatRow({ children }: { children: ReactNode }) { return <div className="stats">{children}</div>; }

export function Stepper({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="stepper" aria-label={S.stepsLabel}>
      {steps.map((s, i) => (
        <li key={s} className={cx('step', i < current && 'done', i === current && 'now')} aria-current={i === current ? 'step' : undefined}>
          <span className="step-n num">{i < current ? <Icon name="check" size={12} /> : i + 1}</span><span>{s}</span>
        </li>
      ))}
    </ol>
  );
}

export type { Crumb };
/** Page head: title, one meta line, one primary action, one secondary (a Button or a Menu). The crumb goes to the shell. */
export function PageHead({ title, meta, primary, secondary, crumb, children }: {
  title: string; meta?: ReactNode; primary?: ReactNode; secondary?: ReactNode; crumb?: Crumb[]; children?: ReactNode;
}) {
  useShellHead(title, crumb);
  const back = crumb?.length ? crumb[crumb.length - 1] : null;
  return (
    <header className="page-head">
      {/* Back link for the top-nav shell (the rail shell shows the crumb in its top bar and hides this). Shell for the gate: same left edge as the h1. */}
      {back && <nav className="crumb page-back" aria-label={S.crumbLabel} data-testid="shell-nav"><Link to={back.to}><Icon name="chevron-left" size={12} />{back.label}</Link></nav>}
      <div className="page-head-row">
        <div className="grow">
          <h1 className="prg-display-title" data-testid="page-title">{title}</h1>
          {meta && <div className="page-meta num">{meta}</div>}
        </div>
        {(secondary || primary) && <div className="page-actions">{secondary}{primary}</div>}
      </div>
      {children}
    </header>
  );
}

export function Card({ title, count, action, flush, children, className }: { title?: string; count?: number; action?: ReactNode; flush?: boolean; children: ReactNode; className?: string }) {
  return (
    <section className={cx('card', flush && 'card-flush', className)}>
      {title && <header className="card-head"><h2>{title}{count !== undefined && <span className="count num">{count}</span>}</h2>{action}</header>}
      {children}
    </section>
  );
}

/* ---------- Empty, error, skeleton ---------- */
export function EmptyState({ title, icon = 'file', action }: { title: string; icon?: IconName; action?: ReactNode }) {
  return <div className="empty"><span className="empty-ico"><Icon name={icon} size={20} /></span><strong>{title}</strong>{action}</div>;
}
/** A title and a retry. No apology, no explanation. (`what` kept for pre-v2 callers.) */
export function ErrorState({ title, what, onRetry }: { title?: string; what?: string; onRetry?: () => void }) {
  return (
    <div className="empty" role="alert">
      <span className="empty-ico err"><Icon name="x" size={20} /></span>
      <strong>{title ?? what}</strong>
      {onRetry && <Button icon="refresh" onClick={onRetry}>{S.retry}</Button>}
    </div>
  );
}
export function Skeleton({ rows = 5 }: { rows?: number }) {
  return <div className="skel-list" aria-busy="true" aria-label={S.loading}>{Array.from({ length: rows }, (_, i) => <div key={i} className="skel" style={{ width: `${88 - ((i * 17) % 40)}%` }} />)}</div>;
}

/* ---------- Must-have meter, band bar ---------- */
/** "9 of 15 must-haves" + one thin meter. Same width for 3 or 30 criteria. For the evidence pane, not for rows. */
export function MustMeter({ met, total, partial = 0, label = 'must-haves' }: { met: number; total: number; partial?: number; label?: string }) {
  const p = (n: number) => `${total ? (n / total) * 100 : 0}%`;
  return (
    <div className="meter-wrap" role="img" aria-label={`${met} ${S.ofWord} ${total} ${label}`}>
      <div className="meter-text"><strong className="num">{met}</strong><span className="num"> {S.ofWord} {total} {label}</span></div>
      <div className="meter"><i className="met" style={{ width: p(met) }} /><i className="part" style={{ width: p(partial) }} /></div>
    </div>
  );
}

/** Thin stacked A/B/C/D bar for a job row. Counts in the title; pass `legend` to print them. */
export function BandBar({ counts, legend }: { counts: Partial<Record<Band, number>>; legend?: boolean }) {
  const bands: Band[] = ['A', 'B', 'C', 'D'];
  const total = bands.reduce((n, b) => n + (counts[b] ?? 0), 0);
  const title = bands.map((b) => `${b} ${counts[b] ?? 0}`).join(' · ');
  return (
    <div className="bandbar-wrap" title={title} role="img" aria-label={`${S.bandsLabel}: ${title}`}>
      <div className="bandbar">{total > 0 && bands.map((b) => (counts[b] ?? 0) > 0 && <i key={b} className={`bb-${b.toLowerCase()}`} style={{ flexGrow: counts[b] }} />)}</div>
      {legend && <div className="bandbar-legend num">{bands.map((b) => <span key={b}><i className={`bb-${b.toLowerCase()}`} />{b} {counts[b] ?? 0}</span>)}</div>}
    </div>
  );
}

/* ---------- DS trust and context marks ---------- */
/** Verified-state chip (DS 5.3.3): 'PII Redacted Pre-Inference', 'RLS Context Verified'. Pass the DS literal; it stays English. */
export function TrustChip({ children, icon = 'shield', title }: { children: ReactNode; icon?: IconName; title?: string }) {
  return <span className="trust" data-ds="trust" title={title}><Icon name={icon} size={12} />{children}</span>;
}
/** Parse state of one CV (DS 5.3.2). Mono, never a score. With onOpenRaw, the failed states become the crimson 'Extraction Failed — Open Raw PDF' button. */
export function IngestBadge({ ingest, pages, onOpenRaw }: { ingest: 'complete' | 'partial' | 'needs_ocr' | 'failed' | string; pages?: number; onOpenRaw?: () => void }) {
  if (onOpenRaw && (ingest === 'failed' || ingest === 'needs_ocr')) return <button type="button" className="ingest ingest-lock mono" data-ds="ingest" onClick={onOpenRaw}>{DS.extractionFailed}</button>;
  const [tone, text] = ingest === 'complete' ? ['ok', pages ? `Parsed: ${pages}/${pages} pages` : 'Parsed'] : ingest === 'partial' ? ['warn', 'Partial Extraction'] : ingest === 'needs_ocr' ? ['lock', 'Needs OCR or human read'] : ['lock', 'Extraction Failed'];
  return <span className={`ingest ingest-${tone} mono num`} data-ds="ingest">{text}</span>;
}
/** Quiet cache indicator for the filter row: a dot and its DS label ('Cached ($0.00)' or 'Instant Cached'). */
export function CachedDot({ label }: { label: string }) {
  return <span className="cached num" data-ds="cached" role="status"><i className="dot" />{label}</span>;
}

/* ---------- Human justification, approval graph ---------- */
/** The DS justification box: a reason of at least `min` characters before a person overrides the AI. Shows n/min until it is met. */
export function WhyBox({ value, onChange, label, min = 20, placeholder, rows = 3 }: { value: string; onChange: (v: string) => void; label: string; min?: number; placeholder?: string; rows?: number }) {
  const n = value.trim().length;
  return (
    <label className="field why">
      <span className="field-label">{label}</span>
      <textarea className="textarea" rows={rows} value={value} placeholder={placeholder} aria-invalid={n > 0 && n < min} onChange={(e) => onChange(e.target.value)} />
      <span className={`why-count num ${n >= min ? 'ok' : ''}`}>{n >= min ? <Icon name="check" size={12} /> : null}{Math.min(n, min)}/{min}</span>
    </label>
  );
}
export type ApprovalState = 'Pending' | 'Approved' | 'Hold' | 'Declined' | 'SLA Escalated' | 'Auto-Reminder Sent';
/** Icon per state; the tone is the `approval-{slug}` class (DS 5.3.5: a chased reviewer is amber when escalated, info when reminded). */
const APPROVAL_ICON: Record<ApprovalState, IconName> = { Pending: 'clock', Approved: 'check', Hold: 'clock', Declined: 'x', 'SLA Escalated': 'flag', 'Auto-Reminder Sent': 'send' };
export const approvalSlug = (s: ApprovalState) => s.toLowerCase().replace(/[^a-z]+/g, '-');
/** DS Matrix-ApprovalGraph, two nodes (contract K3): e.g. Branch Manager → Risk Committee, each with its state. */
export function ApprovalGraph({ nodes }: { nodes: { label: string; state: ApprovalState; text?: string; by?: string }[] }) {
  return (
    <ol className="approval" data-ds="approval-graph">
      {nodes.map((n) => (
        <li key={n.label} className={`approval-node approval-${approvalSlug(n.state)}`} title={n.by}>
          <span className="approval-mark"><Icon name={APPROVAL_ICON[n.state]} size={12} /></span>
          <span className="approval-text"><strong>{n.label}</strong><span>{n.text ?? n.state}</span></span>
        </li>
      ))}
    </ol>
  );
}

/* ---------- Filter chip (DS 4.2) ---------- */
/** 26px toggle chip: muted fill, active = brand-subtle fill + brand border + brand text. Band tabs, Flagged, Bench. */
export function FilterChip({ active, onClick, count, title, children }: { active: boolean; onClick: () => void; count?: number; title?: string; children: ReactNode }) {
  return <button type="button" className="fchip" aria-pressed={active} title={title} onClick={onClick}>{children}{count !== undefined && <span className="num fchip-n">{count}</span>}</button>;
}
