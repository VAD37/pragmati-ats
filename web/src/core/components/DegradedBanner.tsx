import { useState } from 'react';
import { useApp } from '../state';
import { api } from '../api';
import { DEG, S } from '../strings';
import { Banner } from './legacy';
import { Modal } from './overlays';
import { Icon } from './Icon';

/** "Request more allowance" (560 modal, admin). */
export function AllowanceModal({ onClose }: { onClose: () => void }) {
  const { toast, refreshAllowance } = useApp();
  const [amount, setAmount] = useState(5);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const cvs = Math.round(amount / DEG.perCv / 100) * 100;
  const ok = amount > 0 && reason.trim().length >= 20;
  const send = async () => {
    setBusy(true);
    try { await api.requestAllowance(amount, reason.trim()); toast('Request sent'); refreshAllowance(); onClose(); }
    catch { toast('The request did not send. Nothing was lost. Retry', 'err'); }
    setBusy(false);
  };
  return (
    <Modal width={560} title="Request more AI allowance" onClose={onClose}
      footer={<><button className="btn btn-secondary" onClick={onClose}>{S.cancel}</button><button className="btn btn-primary" disabled={busy || !ok} onClick={() => void send()}>Send request</button></>}>
      <div className="row" role="group" aria-label="Amount">
        {[5, 10, 25].map((a) => <button key={a} className="chip" aria-pressed={amount === a} onClick={() => setAmount(a)}>+${a}</button>)}
        <label className="row"><span className="muted">or</span><input className="input num" type="number" min={1} aria-label="Amount in dollars" style={{ width: 90 }} value={amount} onChange={(e) => setAmount(Number(e.target.value))} /></label>
      </div>
      <p className="muted num">At today's cost, ${amount} scores about {cvs.toLocaleString('en-US')} new CVs.</p>
      <label><span className="field-label">Reason (at least 20 characters)</span>
        <textarea className="textarea" rows={3} aria-label="Reason" autoFocus value={reason} onChange={(e) => setReason(e.target.value)} /></label>
      {reason.length > 0 && reason.trim().length < 20 && <span className="field-err num">{reason.trim().length}/20 characters</span>}
    </Modal>
  );
}

/** The shell's one banner slot (contract C12). Kill switch and budget hold until the state clears; "back" can be dismissed. Slow AI shows nothing. */
export function DegradedBanner({ openControls }: { openHealth: () => void; openControls: () => void }) {
  const { degraded: d, kw, isFde, session } = useApp();
  const canRestoreAi = isFde && !session.pilot;
  const [dismissed, setDismissed] = useState(() => sessionStorage.getItem('ats_back_dismissed') === '1');
  const [running, setRunning] = useState(false);
  if (d && dismissed) { sessionStorage.removeItem('ats_back_dismissed'); setDismissed(false); }
  const side = (label: string, on: () => void) => <button className="btn btn-ghost btn-sm" style={{ marginLeft: 'auto' }} onClick={on}>{label}</button>;

  if (d?.cause === 'kill_switch') return <Banner kind="warn"><span data-ds="kill-switch">{DEG.killLine}</span>{canRestoreAi && side(S.turnAiOn, openControls)}</Banner>;
  if (d?.cause === 'provider_limit' || d?.cause === 'tenant_budget') return <Banner kind="lock">{DEG.budgetLine}</Banner>;
  if (d || !kw || dismissed) return null;

  const peak = Math.max(Number(sessionStorage.getItem('ats_kw_peak') ?? 0), kw.count);
  if (peak === 0) return null;
  sessionStorage.setItem('ats_kw_peak', String(peak));
  const done = peak - kw.count;
  const close = () => { sessionStorage.setItem('ats_back_dismissed', '1'); sessionStorage.removeItem('ats_kw_peak'); setDismissed(true); };
  return (
    <Banner kind="info">
      <span className="num">{running || done > 0 ? S.degProgress(done, peak) : S.degBack(kw.count)}</span>
      <span style={{ marginLeft: 'auto' }} className="row">
        {canRestoreAi && kw.count > 0 && !running && <button className="btn btn-ghost btn-sm" onClick={() => { setRunning(true); void kw.rescore().finally(() => setRunning(false)); }}>{S.degRescore}</button>}
        <button className="btn btn-icon btn-sm" title={S.dismiss} aria-label={S.dismiss} onClick={close}><Icon name="x" size={14} /></button>
      </span>
    </Banner>
  );
}
