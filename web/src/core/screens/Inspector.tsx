import { Fragment, useEffect, useRef, useState } from 'react';
import { api, fire } from '../api';
import type { AiCall, InspectorEvent, InspectorRun, Metrics } from '../types';
import { S } from '../strings';
import { useApp } from '../state';
import { Modal, Tabs } from '../components/ui';
import { ictTime, pct, usd } from '../util';

const ICON = { info: 'i', warn: '!', guard: '✓' } as const;
const LEVEL_CLS = { info: 'badge-info', warn: 'badge-warn', guard: 'badge-ok' } as const;
const cost4 = (n: number | null | undefined) => (n ? `$${n.toFixed(4)}` : '$0.00');

function EventRow({ e }: { e: InspectorEvent }) {
  const [raw, setRaw] = useState(false);
  const lvl = e.level ?? 'info';
  return (
    <div className="ev-row">
      <div className="row" style={{ alignItems: 'flex-start' }}>
        <span className="mono num muted" style={{ flex: 'none' }}>{ictTime(e.ts)}</span>
        <span className={`badge ${LEVEL_CLS[lvl]}`} title={lvl} aria-label={lvl} style={{ flex: 'none' }}>{ICON[lvl]}</span>
        <span className="grow">{e.summary ?? e.name}</span>
        <span className="mono num" style={{ flex: 'none' }}>{cost4(e.cost_usd)}</span>
      </div>
      <div className="row" style={{ paddingLeft: 'var(--prg-space-1)' }}>
        <span className="mono muted">{e.name}{e.actor ? ` · ${e.actor}` : ''}</span>
        {e.metric && <span className="badge badge-info">{e.metric}</span>}
        <span className="grow" />
        <button className="btn btn-ghost btn-sm" aria-expanded={raw} onClick={() => setRaw(!raw)}>{raw ? S.hideRaw : S.showRaw}</button>
      </div>
      {raw && <pre className="mono-box" style={{ margin: 0, padding: 'var(--prg-space-2)', whiteSpace: 'pre-wrap' }}>{JSON.stringify(e, null, 2)}</pre>}
    </div>
  );
}

function RunsTab({ m }: { m: Metrics | null }) {
  const [runs, setRuns] = useState<InspectorRun[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [calls, setCalls] = useState<AiCall[] | null>(null);
  useEffect(() => {
    let live = true;
    const tick = () => api.runs().then((r) => live && setRuns(r)).catch(() => live && setRuns([]));
    tick(); const t = setInterval(tick, 4000);
    return () => { live = false; clearInterval(t); };
  }, []);
  useEffect(() => { setCalls(null); if (open) api.aiCalls(open).then(setCalls).catch(() => setCalls([])); }, [open]);
  const latest = runs?.length ? runs[runs.length - 1] : null;
  return (
    <>
      <div className="card mono num" style={{ padding: 'var(--prg-space-3)' }}>
        <div>Cost this run: <strong>{cost4(latest?.cost_usd ?? m?.cost_per_run_usd)}</strong></div>
        <div>Cached cost per eval: <strong>{cost4(m?.cost_per_eval_cached_usd)}</strong></div>
        <div>Budget: <strong>{m ? `${usd(m.budget.spent_usd)} / ${usd(m.budget.cap_usd, 0)}` : '--'}</strong></div>
      </div>
      {runs && runs.length === 0 && <div className="empty muted">No runs yet.</div>}
      <div className="table-wrap" style={{ maxHeight: 'none' }}>
        <table className="grid">
          <thead><tr><th>Run</th><th className="r">CVs</th><th className="r">Cache hits</th><th className="r">AI calls</th><th className="r">Cost</th><th className="r">Time</th></tr></thead>
          <tbody>
            {runs?.map((r) => (
              <Fragment key={r.run_id}>
                <tr onClick={() => setOpen(open === r.run_id ? null : r.run_id)} aria-expanded={open === r.run_id}>
                  <td className="mono">{r.run_id}</td><td className="r num">{r.cvs}</td><td className="r num">{r.cache_hits}</td><td className="r num">{r.ai_calls}</td>
                  <td className="r mono num">{cost4(r.cost_usd)}</td><td className="r num">{r.duration_s}s</td>
                </tr>
                {open === r.run_id && (
                  <tr style={{ cursor: 'default' }}><td colSpan={6}>
                    {!calls ? <span className="muted">Loading…</span> : (
                      <table className="grid"><thead><tr><th>Model</th><th className="r">In</th><th className="r">Out</th><th className="r">Cost</th><th className="r">Latency</th><th>Cache</th></tr></thead>
                        <tbody>{calls.map((c, i) => (
                          <tr key={i} style={{ cursor: 'default' }}><td className="mono">{c.model}</td><td className="r num">{c.tokens_in}</td><td className="r num">{c.tokens_out}</td>
                            <td className="r mono num">{cost4(c.cost_usd)}</td><td className="r num">{c.latency_ms} ms</td><td>{c.cache_hit ? 'hit' : 'miss'}</td></tr>
                        ))}</tbody></table>
                    )}
                  </td></tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Tile({ k, v }: { k: string; v: string }) { return <div className="tile"><div className="k">{k}</div><div className="v">{v}</div></div>; }

/** FDE Inspector drawer (480): Events and Controls. */
export function Inspector() {
  const { setInspectorOpen, isFde, aiOff, setAiOn, toast, cfg, metrics: shared } = useApp();
  const [tab, setTab] = useState<'events' | 'runs' | 'controls'>('events');
  const [events, setEvents] = useState<InspectorEvent[]>([]);
  const [m, setM] = useState<Metrics | null>(shared);
  const [confirm, setConfirm] = useState(false);
  const [reason, setReason] = useState('');
  const [fault, setFault] = useState<string | null>(null);
  const last = useRef(0);

  useEffect(() => {
    let live = true;
    const tick = () => {
      api.events(last.current).then((ev) => {
        if (!live || !ev.length) return;
        last.current = Math.max(last.current, ...ev.map((e) => e.id));
        setEvents((cur) => [...ev.slice().reverse(), ...cur].slice(0, 200));
      }).catch(() => undefined);
      api.metrics().then((x) => live && setM(x)).catch(() => undefined);
    };
    tick();
    const t = setInterval(tick, 2000);
    return () => { live = false; clearInterval(t); };
  }, []);

  const toggleAi = async (on: boolean, why: string) => {
    try { const r = await api.kill(on, why); setAiOn(r.ai_on); toast(r.ai_on ? 'AI scoring is on' : 'AI scoring is off for this tenant'); setConfirm(false); setReason(''); }
    catch { toast('Could not change the kill switch', 'err'); }
  };
  const setF = async (f: string | null) => {
    try { const r = await api.fault(f); setFault(r.fault); toast(f ? `Fault set: ${f}` : 'Faults cleared'); } catch { toast('Could not set the fault', 'err'); }
  };
  const bvb = cfg.cost.build_vs_buy ?? {};

  return (
    <>
      <aside className="drawer under-top" aria-label="FDE Inspector">
        <header><h2 className="grow">FDE Inspector</h2><button className="btn btn-ghost btn-sm" onClick={() => setInspectorOpen(false)}>Close</button></header>
        <Tabs value={tab} onChange={setTab} tabs={[{ id: 'events', label: S.tabEvents }, { id: 'runs', label: S.tabRuns }, { id: 'controls', label: S.tabControls }]} />
        <div className="body">
          {tab === 'runs' ? <RunsTab m={m} /> : tab === 'events' ? (
            <>
              <div className="muted">Live, newest first. Each event feeds one metric.</div>
              {events.length === 0 && <div className="empty muted">No events yet. Upload or re-sort to see them.</div>}
              {events.map((e) => <EventRow key={e.id} e={e} />)}
            </>
          ) : (
            <>
              <div className="card stack" style={{ padding: 'var(--prg-space-3)' }}>
                <div className="switch-row">
                  <div><strong>AI scoring</strong><div className="muted">{aiOff ? 'Off: keyword rules only' : 'On'}</div></div>
                  {aiOff
                    ? <button className="btn btn-primary" onClick={() => void toggleAi(true, 'restore')}>{S.aiOn}</button>
                    : <button className="btn btn-danger" onClick={() => setConfirm(true)}>{S.killSwitch}</button>}
                </div>
              </div>
              <div className="card stack" style={{ padding: 'var(--prg-space-3)' }}>
                <strong>Fault injection</strong>
                <div className="row" style={{ flexWrap: 'wrap' }}>
                  <button className="btn btn-secondary" disabled={!isFde} aria-pressed={fault === 'ai_timeout'} onClick={() => void setF('ai_timeout')}>AI timeout</button>
                  <button className="btn btn-secondary" disabled={!isFde} aria-pressed={fault === 'low_confidence'} onClick={() => void setF('low_confidence')}>Low confidence</button>
                  <button className="btn btn-ghost" disabled={!isFde} onClick={() => void setF(null)}>Clear</button>
                </div>
                {!isFde && <span className="muted">Only the FDE role can inject faults.</span>}
                {fault && <span className="badge badge-warn">Active: {fault}</span>}
              </div>
              <div className="tiles">
                <Tile k="Time to shortlist" v={m?.time_to_shortlist_s != null ? `${Math.round(m.time_to_shortlist_s / 60)} min` : '--'} />
                <Tile k="Cache hit rate" v={pct(m?.cache_hit_rate)} />
                <Tile k="Cost per run" v={usd(m?.cost_per_run_usd)} />
                <Tile k="Cached cost per eval" v={usd(m?.cost_per_eval_cached_usd, 4)} />
                <Tile k="Guardrail catch rate" v={pct(m?.guardrail_catch_rate)} />
                <Tile k="Override rate" v={pct(m?.override_rate)} />
                <Tile k="Budget" v={m ? `${usd(m.budget.spent_usd)} / ${usd(m.budget.cap_usd, 0)}` : '--'} />
                <Tile k="Saved this batch" v={m ? `${Math.round(m.roi.minutes_saved)} min · ${usd(m.roi.usd_saved, 0)}` : '--'} />
              </div>
              <div className="card" style={{ padding: 'var(--prg-space-3)' }}>
                <strong>ROI against build or buy</strong>
                <div className="mono num" style={{ marginTop: 4 }}>
                  Measured: {m ? usd(m.roi.usd_saved, 0) : '--'} saved
                  {Object.entries(bvb).map(([k, v]) => <div key={k}>{k.replace(/_/g, ' ')}: {typeof v === 'number' ? usd(v, 0) : v}</div>)}
                </div>
              </div>
              {isFde && <div><button className="btn btn-secondary" onClick={() => { void api.reset().then(() => { toast('Demo reset'); setEvents([]); last.current = 0; fire('inspector.toggled', { reset: true }); }); }}>Reset demo data</button></div>}
            </>
          )}
        </div>
      </aside>
      {confirm && (
        <Modal title="Turn AI scoring off?" onClose={() => setConfirm(false)}
          footer={<><button className="btn btn-secondary" onClick={() => setConfirm(false)}>Cancel</button><button className="btn btn-danger" disabled={reason.trim().length < 5} onClick={() => void toggleAi(false, reason.trim())}>Turn AI off</button></>}>
          <p>Scoring falls back to deterministic keyword rules for this tenant only. People are not rejected automatically.</p>
          <label><span className="field-label">Reason (logged)</span><textarea className="textarea" rows={2} autoFocus value={reason} onChange={(e) => setReason(e.target.value)} /></label>
        </Modal>
      )}
    </>
  );
}
