// Pre-v2 primitives, kept only so screens that are not rewritten yet still compile. Do not use in new code: see KIT.md.
import type { ReactNode } from 'react';
import type { Band, Row, Verdict } from '../types';
import { BAND_LABEL, isKw, mustCounts } from '../util';
import { useApp } from '../state';
import { Icon } from './Icon';
import { DEG, FALLBACK_WORD, INTEG } from '../strings';

export function BandBadge({ band, score, manual, keyword, showKwScore }: { band: Band; score?: number; manual?: boolean; keyword?: boolean; showKwScore?: boolean }) {
  return (
    <span className="band-score">
      <span className={`badge ${keyword && !manual ? `badge-kw badge-kw-${band.toLowerCase()}` : `badge-${band.toLowerCase()}`}`}>{manual ? `D · ${BAND_LABEL.D}` : `${band} · ${BAND_LABEL[band]}`}</span>
      {score !== undefined && !manual && (!keyword || showKwScore) && <span className="s num">{score}</span>}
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

export function IngestBadge({ ingest, pages }: { ingest: string; pages?: number }) {
  if (ingest === 'complete') return <span className="badge mono num">{pages ? `Parsed: ${pages}/${pages} pages` : 'Parsed'}</span>;
  if (ingest === 'partial') return <span className="badge badge-warn mono">Partial Extraction</span>;
  if (ingest === 'needs_ocr') return <span className="badge badge-d mono">Needs OCR or human read</span>;
  return <span className="badge badge-d mono">Extraction Failed</span>;
}

/** Row marker for integrity.status=flagged. Warn colour, never error red. */
export function IntegrityBadge({ row }: { row: { integrity?: { status: string; reviewed?: { decision: string } | null } } }) {
  if (row.integrity?.status !== 'flagged') return null;
  const r = row.integrity.reviewed;
  return <span className="badge badge-warn" title={INTEG.badgeTitle}>{INTEG.badge}{r ? ` · ${r.decision === 'confirmed' ? 'excluded' : 'cleared'}` : ''}</span>;
}

export function RowFlags({ row }: { row: Row }) {
  const { term } = useApp();
  const f = row.flags;
  const kw = isKw(row);
  const fb = row.fallback_reason ? FALLBACK_WORD[row.fallback_reason] : null;
  const lock = row.lock?.status === 'hard' ? 'Hard-Locked' : 'Soft-Locked';
  const lockMsg = row.lock?.message ?? term('lock_message', '');
  return (
    <span className="flags">
      <IntegrityBadge row={row} />
      {kw && <span className="pill-keyword" title={`${DEG.pill} · ${fb ?? 'AI paused'}. ${DEG.tooltip}`}>{DEG.pillShort}</span>}
      {f.includes('prompt_injection') && <span className="badge badge-info" title="This CV contains text that tries to instruct the AI. It was ignored and the CV was scored on its normal text only.">Instruction in CV ignored</span>}
      {f.includes('needs_ocr') && <span className="badge badge-d" title="Never a 0, never an empty card.">Needs OCR or human read</span>}
      {f.includes('assessment_failed') && <span className="badge badge-lock" title="Failed coding assessment. Never ranked first.">Codility: FAIL</span>}
      {f.includes('pod_lock') && <span className="badge badge-warn" title={lockMsg}>{lock} · {lockMsg || 'other pod'}</span>}
      {f.includes('bench') && <span className="badge badge-bench">{term('internal_source', 'Internal bench')}</span>}
      {f.includes('years_inconsistent') && <span className="badge badge-warn" title={row.years_check ? `The CV claims ${row.years_check.claimed} years; its dated roles add up to ${row.years_check.dated}.` : 'The CV claims more years than its dated roles show.'}>Years check</span>}
      {row.fit_capped === 'gaming_flag' && <span className="badge badge-warn" title="The fit is capped at 69 because of a keyword-copy, years or hidden-text signal.">Fit capped</span>}
      {f.includes('duplicate') && <span className="badge badge-agency" title={row.duplicate_note ?? 'Same person from two sources. One record.'}>Duplicate{row.source_type ? ` · ${row.source_type.replace(/_/g, ' ')}` : ''}</span>}
      {row.ingest !== 'complete' && row.ingest !== 'needs_ocr' && <IngestBadge ingest={row.ingest} />}
    </span>
  );
}

const PH_WORD: Record<string, string> = { NAME: 'name', EMAIL: 'email', PHONE: 'phone', SALARY: 'salary', ID: 'ID number', URL: 'link', ADDRESS: 'address', EMPLOYER: 'employer' };
/** Placeholders like [NAME] read as small neutral chips ("name hidden") on pages a person reads. */
export function HiddenChips({ text }: { text: string }) {
  return <>{text.split(/(\[[A-Z_]+\]|Undisclosed Employer [A-Z])/g).map((p, i) => {
    const a = /^Undisclosed Employer ([A-Z])$/.exec(p);
    if (a) return <span key={i} className="badge badge-redacted" style={{ margin: '0 2px' }}>employer {a[1]} hidden</span>;
    const m = /^\[([A-Z_]+)\]$/.exec(p);
    return m ? <span key={i} className="badge badge-redacted" style={{ margin: '0 2px' }}>{PH_WORD[m[1]] ?? m[1].toLowerCase().replace(/_/g, ' ')} hidden</span> : <span key={i}>{p}</span>;
  })}</>;
}

/** DS 4.4 banner: 40px, leading icon, one line, optional action on the right. Lock colours for compliance, amber for the kill switch. */
export function Banner({ kind, children }: { kind: 'warn' | 'lock' | 'info'; children: ReactNode }) {
  return <div className={`banner banner-${kind}`} role="status"><Icon name={kind === 'lock' ? 'lock' : kind === 'warn' ? 'flag' : 'check'} />{children}</div>;
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string }[]; value: T; onChange: (t: T) => void }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => <button key={t.id} role="tab" aria-selected={value === t.id} className="tab" onClick={() => onChange(t.id)}>{t.label}</button>)}
    </div>
  );
}


