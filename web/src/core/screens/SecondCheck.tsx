import { useId, useState } from 'react';
import { api } from '../api';
import type { CheckReason, Integrity, Row, IntegrityReview, SecondPass, SecondPassEstimate, ShortlistCheck } from '../types';
import { useApp } from '../state';
import { Button, Facts, Icon, Modal } from '../components/ui';
import { S } from '../strings';
import { LIST_DS } from '../strings/list';
import { money, refToLineId, shortModel, spanLabel } from '../util';
import { IntegrityReport } from './IntegrityReport';
import '../styles/list.css';

/** Roles that may start a second check (viewer gets 403). */
export const SECOND_ROLES = ['recruiter', 'fde', 'admin'];

const cause = (r?: string): string => ({ ai_off: S.causeAiOff, budget: S.causeBudget, ai_quota: S.causeQuota, ai_error: S.causeError } as Record<string, string>)[r ?? ''] ?? S.causeError;

/** Compact second-check result for lines outside the ranked list (rows never carry it, contract 0.3). */
export function SecondPassChip({ sp }: { sp?: SecondPass }) {
  if (!sp || sp.status === 'none') return null;
  if (sp.status === 'pending') return <span className="sc-chip quiet" data-testid="second-chip-pending"><i className="spin" />{S.secRunning}</span>;
  if (sp.status === 'unavailable') return <span className="sc-chip quiet" title={cause(sp.unavailable_reason)} data-testid="second-chip-unavailable">{S.secNotRun(cause(sp.unavailable_reason))}</span>;
  return (
    <>
      <span className="sc-chip num" title={S.secTitle} data-testid="second-chip">{shortModel(sp.model)} {sp.score ?? 0}% · {sp.band ?? ''}</span>
      {sp.disagrees && <span className="sc-chip warn" data-testid="second-disagrees">{S.disagrees}</span>}
    </>
  );
}

/** Confirm before a second AI check (contract C6): title and facts. Over the FinOps line (tenants with showRecruiterFinOpsPopups) it is the blocking spend gate. */
export function SecondCheckConfirm({ n, est, model, busy, onCancel, onRun }: { n: number; est: SecondPassEstimate; model: string; busy: boolean; onCancel: () => void; onRun: () => void }) {
  const { cfg } = useApp();
  const finops = cfg.ui.showRecruiterFinOpsPopups;
  const gate = finops && cfg.cost.cold_batch_modal_usd != null && est.estimate_usd > cfg.cost.cold_batch_modal_usd;
  return (
    <Modal title={S.secConfirmTitle(n)} onClose={onCancel} blocking={gate}
      footer={<><Button onClick={onCancel}>{S.cancel}</Button><Button variant="primary" data-primary busy={busy} onClick={onRun}>{gate ? <span data-ds="finops">{LIST_DS.confirmSpend}</span> : S.run}</Button></>}>
      <ul className="facts-list num" data-testid="second-confirm">
        <li>{S.secModel(model)}</li>
        {finops && <li>{S.secCost(money(est.estimate_usd))}</li>}
        {(est.already_done ?? 0) > 0 && <li>{S.secAlready(est.already_done ?? 0)}</li>}
      </ul>
    </Modal>
  );
}

const reasonLines = (r: { line_ids?: string[]; line_refs?: string[] }): string[] => (r.line_ids ?? (r.line_refs ?? []).map(refToLineId));

/** `Second AI check` disclosure at the bottom of the evidence pane (contract C6.8, H3). Closed, unless it holds an open finding. */
export function SecondCheckSection({ sp, canRun, runBusy, onRun, onJump, review, busy, onReview }: {
  sp?: SecondPass; canRun: boolean; runBusy: boolean; onRun: () => void; onJump: (lineId: string) => void;
  review: IntegrityReview | null | undefined; busy: boolean; onReview: (d: 'confirmed' | 'cleared', note: string) => void;
}) {
  const st = sp?.status ?? 'none';
  const done = st === 'done' && !!sp;
  const finding = done && sp?.integrity?.status === 'flagged';
  const [open, setOpen] = useState(!!finding && !review);
  const id = useId();
  const mayRun = canRun && st !== 'pending' && !(st === 'unavailable' && sp?.unavailable_reason === 'ai_off');
  const label = done ? S.secHead(sp?.score ?? 0, sp?.band ?? '') : S.secTitle;
  return (
    <div className={`disc ${open ? 'open' : ''}`} data-testid="second-section">
      <button type="button" className="disc-btn" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <Icon name={open ? 'chevron-down' : 'chevron-right'} size={14} />
        <span className="num">{label}</span>
        {done && sp?.disagrees && <span className="sc-chip warn sc-head-tag" data-testid="second-disagrees">{S.disagrees}</span>}
        {st === 'pending' && <i className="spin" />}
      </button>
      {open && (
        <div className="disc-body" id={id}>
          <div className="ai-box sc-body">
            {done && (
              <>
                <div className="facts-label">{S.secWhy}:</div>
                <ul className="facts-list">
                  {(sp?.reasons ?? []).map((raw, i) => {
                    const r = typeof raw === 'string' ? { text: raw } : raw;
                    return (
                      <li key={i} data-testid="second-reason">
                        <span className="fb-item">
                          <span data-quote>{r.text}</span>
                          {reasonLines(r).map((ln) => <button key={ln} type="button" className="fb-ref mono num" onClick={() => onJump(ln)}>{spanLabel(ln)}</button>)}
                        </span>
                      </li>
                    );
                  })}
                </ul>
                {sp?.integrity && <IntegrityReport integrity={sp.integrity as Integrity} review={review} busy={busy} onJump={onJump} onReview={onReview} source="second" testId="second-integrity" />}
              </>
            )}
            {st === 'pending' && <div className="sc-line" role="status" data-testid="second-pending">{S.secRunning}</div>}
            {st === 'unavailable' && <div className="sc-line" role="note" data-testid="second-unavailable">{S.secNotRun(cause(sp?.unavailable_reason))}</div>}
            {mayRun && <div><Button size="sm" icon="refresh" busy={runBusy} onClick={onRun}>{S.secRun}</Button></div>}
          </div>
        </div>
      )}
    </div>
  );
}

/** CVs on the shortlist whose second check could not run. */
export const uncheckedCount = (items: Row[]): number => items.filter((r) => r.second_pass?.status === 'unavailable').length;

/** Shortlist check inside the send modal: one fact line, or the names to review first. A passed check shows nothing. */
export function CheckBanner({ sid, check, items, canWrite, onChanged }: { sid: string; check: ShortlistCheck; items: Row[]; canWrite: boolean; onChanged: () => void }) {
  const { toast } = useApp();
  const [busy, setBusy] = useState<string | null>(null);
  if (check.status === 'passed') return null;
  if (check.status === 'pending') return <div className="sc-line" role="status" data-testid="check-pending"><i className="spin" />{S.checkRunning}</div>;
  if (check.status === 'unavailable') return <div className="sc-line num" role="status" data-testid="check-unavailable">{S.notChecked(uncheckedCount(items))}</div>;
  const act = async (r: CheckReason, what: 'cleared' | 'remove') => {
    setBusy(r.cv_id + what);
    try {
      if (what === 'remove') { await api.removeFromShortlist(sid, r.cv_id); toast(S.removed); }
      else { await api.reviewIntegrity(r.cv_id, 'cleared', ''); toast(S.saved); }
      onChanged();
    } catch { toast(S.notSaved, 'err'); }
    setBusy(null);
  };
  const names = [...new Set(check.reasons.map((r) => r.cv_id))].length;
  return (
    <div role="alert" data-testid="check-failed">
      <Facts title={S.reviewFirst(names)} tone="warn" icon="flag" items={check.reasons.map((r, i) => (
        <span key={`${r.cv_id}-${i}`} className="cb-line" data-testid="check-line">
          <span className="grow"><strong data-quote>{r.display_name}</strong> · <span data-quote>{r.label}</span>{r.source === 'second_pass' && <span className="muted"> · {S.viaSecond}</span>}</span>
          {canWrite && <Button variant="icon" size="sm" icon="check" title={S.clearFinding} disabled={!!busy} onClick={() => void act(r, 'cleared')} />}
          {canWrite && <Button variant="icon" size="sm" icon="x" title={S.remove} disabled={!!busy} onClick={() => void act(r, 'remove')} />}
        </span>
      ))} />
    </div>
  );
}
