import { useId, useState } from 'react';
import { api } from '../api';
import type { CheckReason, Row, IntegrityReview, MustHave, SecondPass, SecondPassEstimate, SecondReason, ShortlistCheck } from '../types';
import { useApp } from '../state';
import { Button, Facts, Icon, Modal } from '../components/ui';
import { S } from '../strings';
import { LIST_DS } from '../strings/list';
import { money, refToLineId, spanLabel } from '../util';
import { IntegrityReport } from './IntegrityReport';
import '../styles/list.css';

/** Roles that may start a second check (viewer gets 403). */
export const SECOND_ROLES = ['recruiter', 'fde', 'admin'];

const cause = (r?: string): string => ({ ai_off: S.causeAiOff, budget: S.causeBudget, ai_quota: S.causeQuota, ai_error: S.causeError, no_text: S.causeNoText, ai_timeout: S.causeTimeout } as Record<string, string>)[r ?? ''] ?? S.causeError;

/** Candidate-header status before a second score is available. */
export function SecondCheckStatus({ sp }: { sp?: SecondPass }) {
  if (sp?.status === 'pending') return <span className="sc-line" role="status" data-testid="second-pending"><i className="spin" />{S.secRunning}</span>;
  if (sp?.status === 'unavailable') return <span className="sc-line" role="status" data-testid="second-unavailable">{S.secNotRun(cause(sp.unavailable_reason))}</span>;
  return null;
}

/** Confirm the CVs proposed by the dry run (contract Y). */
export function SecondCheckConfirm({ people, est, model, busy, onCancel, onRun }: { people: Pick<Row, 'cv_id' | 'display_name' | 'alias'>[]; est: SecondPassEstimate; model: string; busy: boolean; onCancel: () => void; onRun: (ids: string[]) => void }) {
  const { cfg } = useApp();
  const finops = cfg.ui.showRecruiterFinOpsPopups;
  const gate = finops && cfg.cost.cold_batch_modal_usd != null && est.estimate_usd > cfg.cost.cold_batch_modal_usd;
  const plannedIds = est.todo_cv_ids?.map(String);
  const planned = est.n > 0 ? people.filter((row) => plannedIds?.includes(String(row.cv_id)) ?? true) : [];
  const cachedIds = est.cache_only ? est.cached_cv_ids?.map(String) : undefined;
  const listed = planned.filter((row) => cachedIds?.includes(String(row.cv_id)) ?? true);
  const cacheMiss = est.cache_only ? (est.cold ?? 0) : 0;
  return (
    <Modal title={listed.length ? S.secConfirmTitle(listed.length) : S.secTitle} onClose={onCancel} blocking={gate || busy}
      footer={listed.length ? <><Button disabled={busy} onClick={onCancel}>{S.cancel}</Button><Button variant="primary" data-primary busy={busy} onClick={() => onRun(listed.map((row) => row.cv_id))}>{gate ? <span data-ds="finops">{LIST_DS.confirmSpend}</span> : S.run}</Button></> : <Button variant="primary" data-primary onClick={onCancel}>{S.done}</Button>}>
      {listed.length > 0 && <ul className="sc-selection facts-list" aria-label={S.secSelected}>
        {listed.map((row) => <li data-quote key={row.cv_id}>{row.alias ?? row.display_name}</li>)}
      </ul>}
      <ul className="facts-list num" data-testid="second-confirm">
        <li>{S.secModel(model)}</li>
        {finops && <li>{S.secCost(money(est.estimate_usd))}</li>}
        {(est.already_done ?? 0) > 0 && <li>{S.secAlready(est.already_done ?? 0)}</li>}
        {cacheMiss > 0 && <li>{S.secCacheMiss(cacheMiss)}</li>}
      </ul>
    </Modal>
  );
}

const reasonLines = (r: { line_ids?: string[]; line_refs?: string[] }): string[] => (r.line_ids ?? (r.line_refs ?? []).map(refToLineId));

/** Second-check reasons, opened by Compare scores or an unresolved finding. */
export function SecondCheckSection({ sp, first, onJump, review, busy, onReview }: {
  sp: SecondPass; first: MustHave[]; onJump: (lineId: string) => void;
  review: IntegrityReview | null | undefined; busy: boolean; onReview: (d: 'confirmed' | 'cleared', note: string) => void;
}) {
  const finding = sp.integrity?.status === 'flagged';
  const [open, setOpen] = useState(!!finding && !review);
  const id = useId();
  const label = sp.score != null && sp.band ? S.secHead(sp.score, sp.band) : S.secTitle;
  const verdictLabels: Record<string, string> = { met: S.metWord, partial: S.partly, not_found: S.evMissing };
  const reasons: SecondReason[] = (sp.reasons ?? []).map((raw) => typeof raw === 'string' ? { text: raw } : raw);
  const fit = reasons.find((reason) => reason.kind === 'fit');
  const criteria = reasons.filter((reason) => reason.kind === 'must_have');
  const met = criteria.filter((reason) => reason.verdict === 'met').length;
  const repeatedSummary = fit && `${sp.score} · ${sp.band} · ${fit.text} · ${met}/${criteria.length} must-haves`.toLowerCase();
  const shown = reasons.filter((reason) => reason.kind !== 'summary' || reasonLines(reason).length > 0 || reason.text.toLowerCase() !== repeatedSummary);
  const changed = reasons.flatMap((reason) => {
    const verdict = reason.verdict;
    if (reason.kind !== 'must_have' || !verdict || !verdictLabels[verdict]) return [];
    const matches = first.filter((item) => reason.text === `${item.text}: ${verdict.replace(/_/g, ' ')}`);
    if (matches.length !== 1 || matches[0].verdict === verdict || !verdictLabels[matches[0].verdict]) return [];
    return [{ previous: matches[0], reason, verdict }];
  }).slice(0, 3);
  const citations = (lines: string[]) => lines.map((line) => (
    <button key={line} type="button" className="fb-ref mono num" onClick={() => onJump(line)}>{spanLabel(line)}</button>
  ));
  return (
    <div className={`disc ${open ? 'open' : ''}`} data-testid="second-section">
      <button type="button" className="disc-btn" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <Icon name={open ? 'chevron-down' : 'chevron-right'} size={14} />
        <span className="num">{label}</span>
        {sp.delta != null && <span className="num sc-delta">{S.secDelta(sp.delta)}</span>}
        {sp.disagrees && <span className="sc-chip warn sc-head-tag" data-testid="second-disagrees">{S.disagrees}</span>}
      </button>
      {open && (
        <div className="disc-body" id={id}>
          <div className="ai-box sc-body">
            <div className="facts-label">{S.secWhy}:</div>
            <ul className="facts-list">
              {changed.map(({ previous, reason, verdict }) => (
                <li key={previous.id} data-testid="second-reason">
                  <div className="sc-changed">
                    <strong data-quote>{previous.text}</strong>
                    <span className="fb-item">{S.secFirstVerdict(verdictLabels[previous.verdict])}{citations(previous.line_ids.filter((line) => !reasonLines(reason).includes(line)))}</span>
                    <span className="fb-item">{S.secSecondVerdict(verdictLabels[verdict])}{citations(reasonLines(reason))}</span>
                  </div>
                </li>
              ))}
              {shown.filter((reason) => !changed.some((item) => item.reason === reason)).map((reason, i) => (
                <li key={i} data-testid="second-reason"><span className="fb-item"><span data-quote>{reason.text}</span>{citations(reasonLines(reason))}</span></li>
              ))}
            </ul>
            {sp.integrity && <IntegrityReport integrity={sp.integrity} review={review} busy={busy} onJump={onJump} onReview={onReview} source="second" testId="second-integrity" />}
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
