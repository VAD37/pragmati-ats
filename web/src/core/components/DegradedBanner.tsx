import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useApp } from '../state';
import { api } from '../api';
import { DEG, S } from '../strings';
import { ictTime, plural, usd } from '../util';
import { Banner, Modal } from './ui';

const hhmm = (iso: string | undefined | null) => (iso ? ictTime(iso).slice(0, 5) : '');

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

/** One Level 1 banner at a time: K > P > B > SLOW, then B-BACK. Wording per persona (docs/ux/degraded.md 2.1). */
export function DegradedBanner({ openHealth, openControls }: { openHealth: () => void; openControls: () => void }) {
  const { degraded: d, persona, term, cfg, allowance, metrics, kw, canInspect, toast, setRequestOpen, refreshAllowance } = useApp();
  const [dismissed, setDismissed] = useState(() => sessionStorage.getItem('ats_back_dismissed') === '1');
  if (d && dismissed) { sessionStorage.removeItem('ats_back_dismissed'); setDismissed(false); }
  const support = term('support_name', 'Support');
  const supportInline = term('support_inline', 'support');
  const finops = cfg.ui.showRecruiterFinOpsPopups; // tenants that tell recruiters who approves allowance
  const since = hhmm(d?.since);
  const tk = d?.ticket ?? null;
  const spent = allowance?.spent_usd ?? metrics?.budget.spent_usd ?? 0;
  const cap = allowance?.cap_usd ?? metrics?.budget.cap_usd ?? 0;
  const pending = allowance?.requests.find((r) => r.status === 'pending') ?? null;
  const last = allowance?.requests.length ? allowance.requests[0] : null;
  const btn = (label: string, on: () => void) => <button className="btn btn-ghost btn-sm" style={{ marginLeft: 'auto' }} onClick={on}>{label}</button>;

  if (d?.cause === 'kill_switch') {
    return <Banner kind="warn"><strong>{S.kill}</strong> — {S.killRest}{since ? ` · since ${since} ICT` : ''}{canInspect && btn(S.turnAiOn, openControls)}</Banner>;
  }
  if (d?.cause === 'provider_limit') {
    const text = persona === 'recruiter'
      ? `AI scoring paused — keyword triage active · ${supportInline} is restoring it${since ? ` · since ${since}` : ''}`
      : persona === 'admin'
        ? `AI provider limit reached — ${support} is on it · ${tk ? `ticket ${tk.id}, opened ${hhmm(tk.opened_at)}` : DEG.noText}`
        : `Provider usage limit (HTTP 400 usage limits) · since ${since}${kw ? ` · ${kw.count} CVs on keywords` : ''}${tk ? ` · ${tk.id}` : ''}`;
    return <Banner kind="lock">{text}{persona === 'admin' && btn('View status', openHealth)}{persona === 'fde' && btn('Open runbook', openHealth)}</Banner>;
  }
  if (d?.cause === 'tenant_budget') {
    if (persona === 'recruiter') {
      return <Banner kind="lock">AI scoring paused — {finops ? (tk ? 'your admin has been asked to approve more' : 'ask your admin to approve more') : 'keyword triage active'}</Banner>;
    }
    const sent = pending ?? (last?.status === 'declined' ? last : null);
    const text = pending
      ? `Request ${pending.ticket?.id ?? ''} sent · reply within 4 business hours`.replace('  ', ' ')
      : sent ? `Request ${sent.ticket?.id ?? ''} declined` : `Monthly AI allowance used: ${usd(spent)} of ${usd(cap)} · new CVs use keyword rules`;
    return (
      <>
        <Banner kind="lock"><span className="num">{text}</span>
          {!pending && persona === 'admin' && btn(DEG.requestMore, () => setRequestOpen(true))}
          {persona === 'fde' && pending && btn('Approve request', () => { void api.decideAllowance(pending.id, true).then(() => { toast('Request approved'); refreshAllowance(); }); })}
          {persona === 'fde' && !pending && btn(DEG.requestMore, () => setRequestOpen(true))}
        </Banner>
      </>
    );
  }
  if (d?.cause === 'slow_ai') {
    return <Banner kind="warn">{persona === 'fde' ? 'AI errors: 3 in 2 min (timeout) · keyword fallback on' : 'AI is slow right now — new CVs use keyword rules · retrying'}</Banner>;
  }
  if (!d && kw && !dismissed) {
    const peak = Number(sessionStorage.getItem('ats_kw_peak') ?? 0);
    if (kw.count > 0) {
      sessionStorage.setItem('ats_kw_peak', String(Math.max(peak, kw.count)));
      const est = kw.count * DEG.perCv;
      const dismiss = <button className="btn btn-ghost btn-sm" aria-label="Dismiss" onClick={() => { sessionStorage.setItem('ats_back_dismissed', '1'); setDismissed(true); }}>x</button>;
      if (persona === 'recruiter') return <Banner kind="info"><strong>{DEG.back}</strong> — {finops ? `${plural(kw.count, 'CV')} still keyword-screened; your admin can re-score ${kw.count === 1 ? 'it' : 'them'}` : `${plural(kw.count, 'CV')} ${kw.count === 1 ? 'is' : 'are'} still keyword-screened`}{dismiss}</Banner>;
      return (
        <Banner kind="info"><strong>{DEG.back}</strong> · {plural(kw.count, 'CV')} still {kw.count === 1 ? 'has a keyword score' : 'have keyword scores'}
          {btn(`${DEG.rescore} · est. ${usd(est, est < 0.1 ? 4 : 2)}`, () => void kw.rescore())}{dismiss}
        </Banner>
      );
    }
    if (peak > 0) {
      return (
        <Banner kind="info"><strong>{DEG.back}</strong> — {DEG.rescored(peak)}
          <Link className="btn btn-ghost btn-sm" style={{ marginLeft: 'auto' }} to={`/jobs/${kw.jobId}?changed=1`}>{DEG.seeChanged}</Link>
          <button className="btn btn-ghost btn-sm" aria-label="Dismiss" onClick={() => { sessionStorage.setItem('ats_back_dismissed', '1'); sessionStorage.removeItem('ats_kw_peak'); setDismissed(true); }}>x</button>
        </Banner>
      );
    }
  }
  return null;
}
