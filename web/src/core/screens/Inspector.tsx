import { useCallback, useEffect, useRef, useState } from 'react';
import { api, fire } from '../api';
import type { InspectorEvent, InspectorRun, Metrics } from '../types';
import { S } from '../strings';
import { INSPECTOR as I } from '../strings/inspector';
import { useApp } from '../state';
import { Button, Drawer, Modal, Segmented, StatRow, StatTile } from '../components/ui';
import { INSPECTOR_TAB_KEY } from '../components/Shell';
import { ictTime, usd } from '../util';
import { EventsTab } from './inspector/EventsTab';
import { ControlsTab } from './inspector/ControlsTab';
import { HealthTab } from './inspector/HealthTab';
import { money } from './inspector/eventFacts';
import '../styles/inspector.css';

type Tab = 'events' | 'controls' | 'health';
const QUOTA_WARN = 0.8;

export function secs(s: number | null | undefined): string {
  if (s == null) return I.none;
  const t = Math.round(s);
  return t < 1000 ? `${t} s` : `${Math.round(t / 60)} min`;
}

/** DS literal quota pill (J): `AI Quota: $4.20 / $25 (17%)`, amber at 80%. */
export function quotaText(spent: number, cap: number): { text: string; warn: boolean } {
  const p = cap > 0 ? spent / cap : 0;
  const warn = p >= QUOTA_WARN;
  return warn
    ? { text: `AI Quota: ${Math.round(p * 100)}% Used — Tier-1 Pre-Filter Active`, warn }
    : { text: `AI Quota: ${usd(spent)} / ${usd(cap, cap % 1 ? 2 : 0)} (${Math.round(p * 100)}%)`, warn };
}

/** FDE Inspector: a 480 px right drawer. Status line, three tiles, tabs Events · Controls · Health. One primary: the kill switch. */
export function Inspector() {
  const { degraded, allowance, refreshAllowance, setInspectorOpen, aiOff, setAiOn, toast, cfg, health, metrics: shared } = useApp();
  const [tab, setTab] = useState<Tab>(() => { const t = sessionStorage.getItem(INSPECTOR_TAB_KEY); return t === 'controls' || t === 'health' ? t : 'events'; });
  const [events, setEvents] = useState<InspectorEvent[]>([]);
  const [runs, setRuns] = useState<InspectorRun[]>([]);
  const [m, setM] = useState<Metrics | null>(shared);
  const [evErr, setEvErr] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [fault, setFaultState] = useState<string | null>(health?.fault ?? null);
  const last = useRef(0);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => { sessionStorage.removeItem(INSPECTOR_TAB_KEY); }, []);
  // The kit Drawer has no surface prop: mark its root for the gate (contract M).
  useEffect(() => { root.current?.closest('.drawer-v2')?.setAttribute('data-surface', 'inspector'); }, []);
  useEffect(() => { if (health && health.fault !== undefined) setFaultState(health.fault ?? null); }, [health]);

  const tick = useCallback(() => {
    api.events(last.current).then((ev) => {
      setEvErr(false);
      if (!ev.length) return;
      last.current = Math.max(last.current, ...ev.map((e) => e.id));
      setEvents((cur) => { const seen = new Set(cur.map((e) => e.id)); return [...ev.filter((e) => !seen.has(e.id)).reverse(), ...cur].slice(0, 300); });
    }).catch(() => setEvErr(true));
    api.metrics().then(setM).catch(() => undefined);
    api.runs().then(setRuns).catch(() => undefined);
  }, []);
  useEffect(() => { tick(); const t = setInterval(tick, 2000); return () => clearInterval(t); }, [tick]);

  const toggleAi = async (on: boolean, why: string) => {
    setBusy(true);
    try { const r = await api.kill(on, why); setAiOn(r.ai_on); toast(r.ai_on ? I.tOn : I.tOff); setConfirm(false); setReason(''); tick(); }
    catch { toast(I.tSwitchFail, 'err'); }
    finally { setBusy(false); }
  };
  const setFault = async (f: string | null) => {
    try { const r = await api.fault(f); setFaultState(r.fault); toast(f ? I.tFault : I.tFaultClear); tick(); } catch { toast(I.tFailed, 'err'); }
  };
  const reset = () => {
    setConfirmReset(false);
    void api.reset().then(() => { toast(I.tReset); setEvents([]); last.current = 0; fire('inspector.toggled', { reset: true }); }).catch(() => toast(I.tFailed, 'err'));
  };

  const offEv = events.find((e) => e.name === 'ai.off');
  const status = aiOff
    ? I.statusOff(offEv ? ictTime(offEv.ts).slice(0, 5) : '')
    : degraded?.cause ? I.statusPaused(I.causeWord[degraded.cause] ?? degraded.cause)
    : health?.ai_mode === 'mock' ? I.statusMock : I.statusReal;
  const on = !aiOff && !degraded?.cause;
  const spent = allowance?.spent_usd ?? m?.budget.spent_usd;
  const cap = allowance?.cap_usd ?? m?.budget.cap_usd;
  const quota = spent != null && cap != null ? quotaText(spent, cap) : null;
  const tenant = cfg.ui.brand.productName;
  const run = m?.cost_per_run_usd;
  const ev = m?.cost_per_eval_blended_usd ?? m?.cost_per_eval_cached_usd;

  return (
    <>
      <Drawer title={S.inspector} testId="inspector" onClose={() => setInspectorOpen(false)}
        meta={quota && <span className={`insp-quota mono ${quota.warn ? 'warn' : ''}`} data-ds="quota">{quota.text}</span>}
        footer={aiOff
          ? <Button variant="primary" icon="refresh" data-primary busy={busy} onClick={() => void toggleAi(true, 'restore')}>{S.aiOn}</Button>
          : <Button variant="primary" icon="x" data-primary busy={busy} onClick={() => setConfirm(true)}>{S.killSwitch}</Button>}>
        <div ref={root} className="insp">
          <div className={`insp-status ${on ? 'on' : 'off'}`} role="status"><i className="insp-led" aria-hidden />{status}</div>
          <StatRow>
            <StatTile value={secs(m?.time_to_shortlist_s)} label={I.tts} hint={I.ttsHint} />
            <StatTile value={run == null ? I.none : money(run)} label={I.perRun} hint={I.perRunHint} />
            <StatTile value={ev == null ? I.none : money(ev)} label={I.perEval} hint={I.perEvalHint} />
          </StatRow>
          <Segmented<Tab> label={S.inspector} size="sm" value={tab} onChange={setTab}
            options={[{ id: 'events', label: S.tabEvents }, { id: 'controls', label: S.tabControls }, { id: 'health', label: S.tabHealth }]} />
          {tab === 'events' && <EventsTab events={events} runs={runs} err={evErr} onRetry={tick} />}
          {tab === 'controls' && <ControlsTab fault={fault} setFault={(f) => void setFault(f)} onReset={() => setConfirmReset(true)} />}
          {tab === 'health' && <HealthTab fault={fault} metrics={m} allowance={allowance} refreshAllowance={refreshAllowance} />}
        </div>
      </Drawer>
      {confirm && (
        <Modal title={I.offTitle(tenant)} blocking onClose={() => setConfirm(false)}
          footer={<><Button onClick={() => setConfirm(false)}>{I.cancel}</Button><Button variant="primary" data-primary busy={busy} disabled={reason.trim().length < 3} onClick={() => void toggleAi(false, reason.trim())}>{S.killSwitch}</Button></>}>
          <ul className="facts-list">{[I.offNewCvs, I.offOthers].map((x) => <li key={x}>{x}</li>)}</ul>
          <label className="field"><span className="field-label">{I.reasonLogged}</span><input className="input" autoFocus value={reason} onChange={(e) => setReason(e.target.value)} /></label>
        </Modal>
      )}
      {confirmReset && (
        <Modal title={I.resetTitle} onClose={() => setConfirmReset(false)}
          footer={<><Button onClick={() => setConfirmReset(false)}>{I.cancel}</Button><Button variant="danger" icon="refresh" data-primary onClick={reset}>{I.resetGo}</Button></>}>
          <ul className="facts-list">{[I.resetRemoved, I.resetSeed].map((x) => <li key={x}>{x}</li>)}</ul>
        </Modal>
      )}
    </>
  );
}
