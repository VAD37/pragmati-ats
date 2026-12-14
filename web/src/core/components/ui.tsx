import { useEffect, useRef, type ReactNode } from 'react';
import type { Band, Row, Verdict } from '../types';
import { BAND_LABEL, mustCounts } from '../util';
import { useApp } from '../state';

export function BandBadge({ band, score, manual }: { band: Band; score?: number; manual?: boolean }) {
  return (
    <span className="band-score">
      <span className={`badge badge-${band.toLowerCase()}`}>{manual ? 'D · Manual Review Required' : `${band} · ${BAND_LABEL[band]}`}</span>
      {score !== undefined && !manual && <span className="s num">{score}</span>}
    </span>
  );
}

export function MustStrip({ verdicts }: { verdicts: Verdict[] }) {
  const { met, total } = mustCounts(verdicts);
  if (!total) return <span className="muted">--</span>;
  return (
    <span className="must-strip" aria-label={`${met} of ${total} must-haves met`}>
      {verdicts.map((v, i) => (
        <i key={i} className={`mc ${v === 'met' ? 'met' : v === 'partial' ? 'partial' : v === 'not_found' ? '' : 'unchecked'}`} title={v} />
      ))}
      <span className="num sec" style={{ marginLeft: 4 }}>{met}/{total}</span>
    </span>
  );
}

export function IngestBadge({ ingest }: { ingest: string }) {
  if (ingest === 'complete') return <span className="badge mono">Parsed: complete</span>;
  if (ingest === 'partial') return <span className="badge badge-warn mono">Partial Extraction</span>;
  if (ingest === 'needs_ocr') return <span className="badge badge-d mono">Needs OCR</span>;
  return <span className="badge badge-d mono">Extraction Failed</span>;
}

export function RowFlags({ row }: { row: Row }) {
  const { term, aiOff } = useApp();
  const f = row.flags;
  return (
    <span className="flags">
      {(row.screened_by === 'rules_only' || (aiOff && row.screened_by === 'ai')) && <span className="pill-keyword">Keyword Match</span>}
      {f.includes('prompt_injection') && <span className="badge badge-d" title="Instruction text found in the CV. Scored normally.">Instruction flagged</span>}
      {f.includes('needs_ocr') && <span className="badge badge-d">Needs OCR</span>}
      {f.includes('assessment_failed') && <span className="badge badge-lock">Assessment failed</span>}
      {f.includes('pod_lock') && <span className="badge badge-warn" title={row.lock?.message}>{row.lock?.message ? 'Locked: ' + row.lock.message.slice(0, 34) : 'Pod lock'}</span>}
      {f.includes('bench') && <span className="badge badge-bench">{term('internal_source', 'Internal bench')}</span>}
      {f.includes('duplicate') && <span className="badge badge-agency">Duplicate</span>}
      {row.ingest !== 'complete' && row.ingest !== 'needs_ocr' && <IngestBadge ingest={row.ingest} />}
    </span>
  );
}

export function Banner({ kind, children }: { kind: 'warn' | 'lock' | 'info'; children: ReactNode }) {
  return <div className={`banner banner-${kind}`} role="status">{children}</div>;
}

export function Modal({ width = 440, title, children, footer, onClose, blocking }: { width?: 440 | 560; title: string; children: ReactNode; footer?: ReactNode; onClose?: () => void; blocking?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current?.focus();
    if (blocking || !onClose) return;
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [blocking, onClose]);
  return (
    <div className="scrim">
      <div className={`modal w${width}`} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={ref}>
        <header><h2>{title}</h2></header>
        <div className="body">{children}</div>
        {footer && <footer>{footer}</footer>}
      </div>
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string }[]; value: T; onChange: (t: T) => void }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => <button key={t.id} role="tab" aria-selected={value === t.id} className="tab" onClick={() => onChange(t.id)}>{t.label}</button>)}
    </div>
  );
}

export function ErrorState({ what, onRetry }: { what: string; onRetry?: () => void }) {
  return (
    <div className="empty" role="alert">
      <div><strong>{what}</strong></div>
      <div className="muted">Nothing was lost.</div>
      {onRetry && <button className="btn btn-secondary" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export function Toasts() {
  const { toasts, dismissToast } = useApp();
  return (
    <div className="toasts" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`toast ${t.kind === 'err' ? 'err' : ''}`}>
          <span className="grow">{t.msg}</span>
          <button className="btn btn-ghost btn-sm" onClick={() => dismissToast(t.id)} aria-label="Dismiss">x</button>
        </div>
      ))}
    </div>
  );
}
