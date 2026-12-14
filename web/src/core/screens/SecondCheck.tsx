import { useState } from 'react';
import { api } from '../api';
import type { CheckReason, Integrity, Row, IntegrityReview, SecondPass, SecondPassEstimate, ShortlistCheck } from '../types';
import { useApp } from '../state';
import { Modal } from '../components/ui';
import { INTEG, S, SECOND } from '../strings';
import { money, refToLineId, shortModel, spanLabel } from '../util';
import { IntegrityReport } from './IntegrityReport';

/** Roles that may start a second check (viewer gets 403). */
export const SECOND_ROLES = ['recruiter', 'fde', 'admin'];

/** Compact per-row result: "Sonnet 78 · B", plus a "Disagrees" marker. The sort order never uses it. */
export function SecondPassChip({ sp }: { sp?: SecondPass }) {
  if (!sp || sp.status === 'none') return null;
  if (sp.status === 'pending') return <span className="badge" style={{ marginLeft: 4 }} data-testid="second-chip-pending">{SECOND.rowPending}</span>;
  if (sp.status === 'unavailable') return <span className="badge" style={{ marginLeft: 4 }} title={SECOND.unavailable[sp.unavailable_reason ?? ''] ?? SECOND.unavailableOther} data-testid="second-chip-unavailable">{SECOND.rowUnavailable}</span>;
  return (
    <>
      <span className="badge badge-ai num" style={{ marginLeft: 4 }} title={SECOND.chipTitle(sp.label ?? SECOND.sectionTitle)} data-testid="second-chip">{SECOND.chip(shortModel(sp.model), sp.score ?? 0, sp.band ?? '')}</span>
      {sp.disagrees && <span className="badge badge-warn" style={{ marginLeft: 4 }} title={SECOND.disagreesTitle} data-testid="second-disagrees">{SECOND.disagrees}</span>}
    </>
  );
}

/** Confirm before any second-check spend: shows the dry_run estimate. */
export function SecondCheckConfirm({ n, est, model, busy, onCancel, onRun }: { n: number; est: SecondPassEstimate; model: string; busy: boolean; onCancel: () => void; onRun: () => void }) {
  return (
    <Modal title={SECOND.confirmTitle} onClose={onCancel}
      footer={<><button className="btn btn-secondary" onClick={onCancel}>{S.cancel}</button><button className="btn btn-primary" disabled={busy} onClick={onRun}>{SECOND.run}</button></>}>
      <p className="num">{SECOND.confirmBody(n, model, money(est.estimate_usd))}</p>
      {(est.already_done ?? 0) > 0 && <p className="muted">{SECOND.alreadyDone(est.already_done ?? 0)}</p>}
    </Modal>
  );
}

const reasonLines = (r: { line_ids?: string[]; line_refs?: string[] }): string[] => (r.line_ids ?? (r.line_refs ?? []).map(refToLineId));

/** Second-check section of the evidence pane: none, pending, unavailable or done. */
export function SecondCheckSection({ sp, canRun, runBusy, onRun, onJump, review, busy, onReview }: {
  sp?: SecondPass; canRun: boolean; runBusy: boolean; onRun: () => void; onJump: (lineId: string) => void;
  review: IntegrityReview | null | undefined; busy: boolean; onReview: (d: 'confirmed' | 'cleared', note: string) => void;
}) {
  const st = sp?.status ?? 'none';
  const runBtn = canRun && st !== 'pending' && !(st === 'unavailable' && sp?.unavailable_reason === 'ai_off')
    ? <div><button className="btn btn-secondary" disabled={runBusy} onClick={onRun}>{SECOND.runOne}</button></div> : null;
  if (st === 'done' && sp) {
    const delta = sp.delta ?? 0;
    return (
      <section className="card-ai" aria-label={SECOND.sectionTitle} data-testid="second-section">
        <header>
          <strong className="grow">{sp.label ?? SECOND.sectionTitle} · {shortModel(sp.model)}</strong>
          <span className="num mono">{SECOND.score(sp.score ?? 0)}</span>
          {sp.band && <span className="badge badge-ai">Band {sp.band}</span>}
        </header>
        <div className="body">
          <div className="row" style={{ flexWrap: 'wrap' }}>
            <span className="num" data-testid="second-delta">{SECOND.delta(delta)}</span>
            {sp.disagrees && <span className="badge badge-warn" title={SECOND.disagreesTitle}>{SECOND.disagrees}</span>}
          </div>
          <div>
            <span className="field-label">{SECOND.reasons}</span>
            {(sp.reasons ?? []).length === 0 && <span className="muted">{SECOND.noReasons}</span>}
            <div className="stack" style={{ gap: 'var(--prg-space-2)' }}>
              {(sp.reasons ?? []).map((raw, i) => {
                const r = typeof raw === 'string' ? { text: raw } : raw;
                return (
                  <div key={i} className="stack" style={{ gap: 2 }} data-testid="second-reason">
                    <span>{r.text}</span>
                    {reasonLines(r).length > 0 && <span className="row" style={{ flexWrap: 'wrap', gap: 4 }}>{reasonLines(r).map((id) => <button key={id} className="span-chip" onClick={() => onJump(id)} title="Scroll the CV to this line">{spanLabel(id)}</button>)}</span>}
                  </div>
                );
              })}
            </div>
          </div>
          {sp.integrity && <IntegrityReport integrity={sp.integrity as Integrity} review={review} busy={busy} onJump={onJump} onReview={onReview} heading={SECOND.integrityHeading} testId="second-integrity" />}
          {sp.cost_usd != null && <span className="muted num">{SECOND.cost(money(sp.cost_usd), !!sp.cached)}</span>}
          {runBtn}
        </div>
      </section>
    );
  }
  return (
    <section className="card-ai" aria-label={SECOND.sectionTitle} data-testid="second-section">
      <header><strong className="grow">{SECOND.sectionTitle}</strong>{st === 'unavailable' && <span className="badge">{SECOND.unavailableTitle}</span>}</header>
      <div className="body">
        {st === 'pending' && <div className="row" role="status" data-testid="second-pending"><span className="spin" aria-hidden />{SECOND.pending}</div>}
        {st === 'unavailable' && <div className="missing" role="note" data-testid="second-unavailable">{SECOND.unavailable[sp?.unavailable_reason ?? ''] ?? SECOND.unavailableOther}</div>}
        {st === 'none' && <span className="muted">{SECOND.none}</span>}
        {runBtn}
      </div>
    </section>
  );
}

/** CVs on the shortlist whose second check could not run. */
export const uncheckedCount = (items: Row[]): number => items.filter((r) => r.second_pass?.status === 'unavailable').length;

/** Check banner for a shortlist: pending, passed, failed (per-CV review and remove) or unavailable. */
export function CheckBanner({ sid, check, items, canWrite, onChanged }: { sid: string; check: ShortlistCheck; items: Row[]; canWrite: boolean; onChanged: () => void }) {
  const { toast } = useApp();
  const [busy, setBusy] = useState<string | null>(null);
  const [decided, setDecided] = useState<Record<string, 'confirmed' | 'cleared'>>({});
  const nPending = Math.max(1, items.filter((r) => r.second_pass?.status === 'pending').length);
  const uncheckedN = uncheckedCount(items);
  if (check.status === 'pending') return <div className="banner banner-info" role="status" data-testid="check-pending"><span className="spin" aria-hidden />{SECOND.bannerPending(nPending)}</div>;
  if (check.status === 'passed') return <div className="banner banner-info" role="status" data-testid="check-passed">{SECOND.bannerPassed}</div>;
  if (check.status === 'unavailable') return <div className="banner banner-warn" role="status" data-testid="check-unavailable">{SECOND.bannerUnavailable(uncheckedN)}</div>;
  const review = async (r: CheckReason, d: 'confirmed' | 'cleared') => {
    setBusy(r.cv_id + d);
    try { await api.reviewIntegrity(r.cv_id, d, ''); setDecided((m) => ({ ...m, [r.cv_id]: d })); toast(INTEG.saved); onChanged(); }
    catch { toast(INTEG.saveErr, 'err'); }
    setBusy(null);
  };
  const remove = async (r: CheckReason) => {
    setBusy(r.cv_id + 'rm');
    try { await api.removeFromShortlist(sid, r.cv_id); toast(SECOND.removed); onChanged(); }
    catch { toast(SECOND.removeErr, 'err'); }
    setBusy(null);
  };
  return (
    <div className="banner banner-warn stack" role="alert" data-testid="check-failed" style={{ height: 'auto', alignItems: 'stretch', padding: 'var(--prg-space-3)' }}>
      <strong>{SECOND.bannerFailed}</strong>
      <span className="sec">{SECOND.bannerFailedLead}</span>
      {check.reasons.map((r, i) => (
        <div key={`${r.cv_id}-${r.kind}-${i}`} className="stack" style={{ gap: 4 }} data-testid="check-line">
          <div><strong>{r.display_name}</strong> · {r.label} · <span className="muted">{r.source === 'second_pass' ? SECOND.sourceSecond : SECOND.sourceFirst}</span></div>
          {decided[r.cv_id] === 'confirmed' && <div className="muted" role="status">{SECOND.confirmedNote}</div>}
          {canWrite && (
            <div className="row" style={{ flexWrap: 'wrap' }}>
              <button className="btn btn-secondary btn-sm" disabled={!!busy} onClick={() => void review(r, 'confirmed')}>{INTEG.confirm}</button>
              <button className="btn btn-secondary btn-sm" disabled={!!busy} onClick={() => void review(r, 'cleared')}>{INTEG.clear}</button>
              <button className="btn btn-ghost btn-sm" disabled={!!busy} onClick={() => void remove(r)}>{SECOND.removeFromShortlist}</button>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
