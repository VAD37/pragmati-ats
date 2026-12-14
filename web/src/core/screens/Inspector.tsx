import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { api, fire } from '../api';
import type { DeadLetter, InspectorEvent, InspectorHealth, InspectorRun, Metrics, Allowance } from '../types';
import { DEG, FAULT_WORD, INSPECTOR as I, S } from '../strings';
import { useApp } from '../state';
import { Banner, Modal, Tabs } from '../components/ui';
import { INSPECTOR_TAB_KEY } from '../components/Shell';
import { ictTime, pct, plural, usd } from '../util';

type Lvl = 'info' | 'cost' | 'warn' | 'guard';
// Icon shape carries the level; colour is only a second signal (logs.md section 2).
const ICON: Record<Lvl, string> = { info: '●', cost: '$', guard: '⛨', warn: '▲' };
const LEVEL_CLS: Record<Lvl, string> = { info: 'badge', cost: 'badge', guard: 'badge-info', warn: 'badge-warn' };
const cost4 = (n: number) => `$${n.toFixed(4)}`;

/** Cost cell per logs.md: blank when null; cached and no-AI words; 4 decimals otherwise. */
function costCell(e: InspectorEvent): string {
  if (e.name === 'ai.fallback' || e.name === 'ai.quota') return '$0.00 (no AI)';
  if (e.cached) return '$0.00 (cached)';
  if (e.cost_usd == null) return '';
  return cost4(e.cost_usd);
}
function dur(s: number | null | undefined): string {
  if (s == null) return I.noData;
  const t = Math.round(s);
  return t < 60 ? `${t} s` : `${Math.floor(t / 60)} min ${String(t % 60).padStart(2, '0')} s`;
}

function Line({ e, count, sub }: { e: InspectorEvent; count?: number; sub?: boolean }) {
  const [raw, setRaw] = useState(false);
  const lvl = (e.level ?? 'info') as Lvl;
  return (
    <div className={`ev-row ev-${lvl}`} style={sub ? { paddingLeft: 'var(--prg-space-4)' } : undefined}>
      <div className="row" style={{ alignItems: 'flex-start' }}>
        <span className="mono num muted" style={{ flex: 'none' }} title={e.ts}>{ictTime(e.ts)}</span>
        <span className={`badge ${LEVEL_CLS[lvl]}`} title={lvl} aria-label={lvl} style={{ flex: 'none' }}>{ICON[lvl]}</span>
        <span className="grow">{e.summary ?? e.name}{count && count > 1 ? ` ×${count}` : ''}</span>
        <span className="mono num" style={{ flex: 'none', fontWeight: lvl === 'cost' ? 700 : 400 }}>{costCell(e)}</span>
      </div>
      <div className="row" style={{ paddingLeft: 'var(--prg-space-1)' }}>
        {raw && e.metric && <span className="badge badge-info" title={e.metric}>{e.metric.replace(/_usd$/, '').replace(/_/g, ' ')}</span>}
        <span className="grow" />
        <button className="btn btn-ghost btn-sm" aria-expanded={raw} onClick={() => setRaw(!raw)}>{raw ? S.hideRaw : S.showRaw}</button>
      </div>
      {raw && <pre className="mono-box" style={{ margin: 0, padding: 'var(--prg-space-2)', whiteSpace: 'pre-wrap' }}>{JSON.stringify(e, null, 2)}</pre>}
    </div>
  );
}

const FB_REASON: Record<string, string> = { ai_quota: 'AI provider limit reached', ai_off: 'AI turned off', budget: 'allowance reached', ai_timeout: 'AI timeout', ai_error: 'AI error', low_confidence: 'AI unsure' };
function RunLine({ runId, evs, run, fb }: { runId: string; evs: InspectorEvent[]; run?: InspectorRun; fb: InspectorEvent[] }) {
  const [open, setOpen] = useState(false);
  const guards = evs.filter((e) => e.level === 'guard').length;
  const warns = evs.filter((e) => e.level === 'warn').length;
  const sum = evs.reduce((a, e) => a + (e.cost_usd ?? 0), 0);
  const done = run?.status === 'done' || run?.status === 'partial' || evs.some((e) => e.name === 'run.finished');
  const text = run
    ? `Run ${runId} · ${run.cvs} CVs · ${run.cache_hits} cached${done ? ` · ${run.ai_calls} AI calls · ${cost4(run.cost_usd)} · ${dur(run.duration_s)}` : ` · ${cost4(run.cost_usd)} so far`}`
    : `Run ${runId} · ${evs.length} events · ${cost4(sum)} so far`;
  const newest = evs[0] ?? fb[0];
  const reasons = Array.from(new Set(fb.map((e) => FB_REASON[String(e.props?.fallback_reason ?? e.props?.reason ?? '')] ?? 'AI unavailable')));
  const fbText = fb.length ? `Run ${runId}: ${plural(fb.length, 'CV')} keyword-screened — ${reasons.join(', ')}` : null;
  return (
    <div className={`ev-row ${fb.length ? 'ev-warn' : 'ev-cost'}`}>
      {fbText && <div className="row"><span className="mono num muted" style={{ flex: 'none' }}>{ictTime(fb[0].ts)}</span><span className="badge badge-warn" aria-label="warn">{ICON.warn}</span><span className="grow">{fbText}</span></div>}
      <div className="row" style={{ alignItems: 'flex-start' }}>
        <span className="mono num muted" style={{ flex: 'none' }} title={newest.ts}>{ictTime(newest.ts)}</span>
        <span className="badge" aria-label="cost" style={{ flex: 'none' }}>{ICON.cost}</span>
        <span className="grow">{text}</span>
        {guards > 0 && <span className="badge badge-info" aria-label={`${guards} guards`}>{ICON.guard} {guards}</span>}
        {warns > 0 && !fb.length && <span className="badge badge-warn" aria-label={`${warns} fallbacks or warnings`}>{ICON.warn} {warns}</span>}
        <button className="btn btn-ghost btn-sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide' : 'Open'}</button>
      </div>
      {open && evs.map((e) => <Line key={e.id} e={e} sub />)}
    </div>
  );
}

function Gate({ v, limit, off }: { v: number | null | undefined; limit: number; off?: boolean }) {
  if (v == null || off) return null;
  return <span className="badge" style={{ marginLeft: 6 }}>{v <= limit ? '✓ under' : '▲ over'}</span>;
}

function CostHeader({ m, run, off }: { m: Metrics | null; run: InspectorRun | null; off?: boolean }) {
  const spentPct = m && m.budget.cap_usd > 0 ? Math.round((m.budget.spent_usd / m.budget.cap_usd) * 100) : 0;
  const row = (k: string, v: string, extra?: ReactNode) => <div className="row"><span className="muted" style={{ width: 150, flex: 'none' }}>{k}</span><span className="mono num grow">{v}</span>{extra}</div>;
  const nd = (n: number | null | undefined) => (n == null ? I.noData : cost4(n));
  const blended = m?.cost_per_eval_blended_usd ?? m?.cost_per_eval_cached_usd;
  return (
    <div className="card stack" style={{ padding: 'var(--prg-space-3)', gap: 4 }} aria-label="Cost header">
      {row(I.thisRun, run ? `${cost4(run.cost_usd)} · ${run.cvs} CVs · ${run.cache_hits} cached` : I.noData)}
      {row(I.perCold, nd(m?.cost_per_cv_cold_usd))}
      {row(I.perEval, `${nd(blended)} · ${I.gateEval}`, <Gate v={blended} limit={0.08} off={off} />)}
      {row(I.perRun, `${nd(m?.cost_per_run_usd)} · ${I.gateRun}`, <Gate v={m?.cost_per_run_usd} limit={0.12} off={off} />)}
      {row(I.budget, m ? `${usd(m.budget.spent_usd)} of ${usd(m.budget.cap_usd)} (${spentPct}%)` : I.noData)}
      <div className="progress" role="progressbar" aria-valuenow={spentPct} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${Math.min(100, spentPct)}%`, background: spentPct >= 100 ? 'var(--prg-lock-solid)' : spentPct >= 80 ? 'var(--prg-band-b-solid)' : undefined }} /></div>
    </div>
  );
}

function buyLabel(k: string, v: number | string): string {
  const n = typeof v === 'number' ? usd(v, 0) : v;
  if (/hirepulse|vendor/i.test(k)) return `HirePulse ${n} / year`;
  if (/build/i.test(k)) return `Internal build ${n} / month`;
  return `${k.replace(/_/g, ' ')} ${n}`;
}

/** FDE Inspector drawer (480): Events and Controls. */
const RUNBOOK = [
  'Inspector › Health: confirm cause, since, CVs affected.',
  'Provider console: raise the monthly spend limit, or switch to the backup key in the node .env and restart only the two api services by name.',
  'Confirm the AI answers again; the incident resolves by itself.',
  'Not fixed in 30 min: post an update with the plan and the next time.',
  'Afterwards: one line in DECISIONS.md if the key or cap changed.',
];
const CAUSE_WORD: Record<string, string> = { kill_switch: 'AI turned off', provider_limit: 'Provider usage limit', tenant_budget: 'Allowance reached', slow_ai: 'AI slow' };

function HealthTab({ allowance, persona, onRequest, refresh }: { allowance: Allowance | null; persona: string; onRequest: () => void; refresh: () => void }) {
  const { degraded, toast } = useApp();
  const [h, setH] = useState<InspectorHealth | null>(null);
  const [err, setErr] = useState(false);
  const [note, setNote] = useState('');
  const [dead, setDead] = useState<DeadLetter[]>([]);
  useEffect(() => {
    let live = true;
    const tick = () => { api.deadLetters().then((d) => live && setDead(d.items)).catch(() => undefined); return api.inspectorHealth().then((x) => { if (live) { setH(x); setErr(false); } }).catch(() => live && setErr(true)); };
    void tick();
    const t = setInterval(tick, 3000);
    return () => { live = false; clearInterval(t); };
  }, []);
  const cur = h?.current ?? degraded;
  const mins = (n?: number | null) => (n == null ? I.noData : n < 1 ? `${Math.round(n * 60)} s` : `${Math.round(n)} min`);
  const share = (n?: number | null) => (n == null ? I.noData : `${Math.round(n <= 1 ? n * 100 : n)}%`);
  const pending = allowance?.requests.filter((r) => r.status === 'pending') ?? [];
  const decide = (id: string | number, ok: boolean) => { void api.decideAllowance(id, ok).then(() => { toast(ok ? 'Request approved' : 'Request declined'); refresh(); }).catch(() => toast('Did not save. Retry', 'err')); };
  const events = [...(h?.windows ?? []).map((w) => ({ ts: w.started_at, text: `${CAUSE_WORD[w.cause] ?? w.cause} began${w.ticket ? ` · ${w.ticket.id}` : ''}` })),
    ...(h?.windows ?? []).filter((w) => w.ended_at).map((w) => ({ ts: w.ended_at as string, text: `${CAUSE_WORD[w.cause] ?? w.cause} ended${w.minutes != null ? ` after ${mins(w.minutes)}` : ''} · ${w.cvs_affected ?? 0} CVs on keywords` })),
    ...(h?.incidents ?? []).map((i) => ({ ts: i.opened_at ?? '', text: `Ticket ${i.id ?? i.ref ?? ''} (${i.kind ?? ''}) ${i.status ?? ''}${Array.isArray(i.notes) && i.notes.length ? ` · last update: ${String((i.notes[i.notes.length - 1] as { note?: string })?.note ?? i.notes[i.notes.length - 1])}` : ''}` }))]
    .sort((a, b) => b.ts.localeCompare(a.ts));
  return (
    <>
      <div className="card stack" style={{ padding: 'var(--prg-space-3)' }} aria-label="Current AI state">
        {cur?.cause
          ? <><strong>{CAUSE_WORD[cur.cause] ?? cur.cause}{cur.since ? ` since ${ictTime(cur.since).slice(0, 5)} ICT` : ''}</strong>
            <span className="num muted">{persona === 'fde' || cur.cause !== 'provider_limit' ? `${(h?.windows ?? []).find((w) => !w.ended_at)?.cvs_affected ?? 0} CVs on keywords` : ''}{cur.ticket ? ` · ${cur.ticket.id} · ${cur.ticket.status} · opened ${ictTime(cur.ticket.opened_at).slice(0, 5)} · target ${cur.ticket.target_minutes} min` : ''}</span></>
          : <strong>AI on · real calls</strong>}
        {err && <span className="field-err">Health did not load. Retrying.</span>}
      </div>
      <div className="tiles" aria-label="Health today">
        <div className="tile"><div className="k">Degraded</div><div className="v" style={{ fontSize: 22 }}>{mins(h?.degraded_minutes)}</div></div>
        <div className="tile"><div className="k">Fallback share</div><div className="v" style={{ fontSize: 22 }}>{share(h?.fallback_share)}</div></div>
        <div className="tile"><div className="k">Keyword-sent share</div><div className="v" style={{ fontSize: 22 }}>{share(h?.keyword_sent_share)}</div></div>
      </div>
      {allowance && (
        <div className="card stack" style={{ padding: 'var(--prg-space-3)' }} aria-label="Allowance">
          <strong>Allowance {allowance.month}</strong>
          <span className="num">{usd(allowance.spent_usd)} of {usd(allowance.cap_usd)}{allowance.warned && <span className="badge badge-lock" style={{ marginLeft: 8 }}>Warning level {usd(allowance.warn_usd ?? 0)} reached</span>}</span>
          {allowance.credited_cap_usd != null && <span className="muted num">Credited re-scores {usd(allowance.credited_usd ?? 0)} of {usd(allowance.credited_cap_usd)}</span>}
          {allowance.requests.map((r) => (
            <div key={r.id} className="row"><span className="grow num">{r.ticket?.id ?? r.id} · {usd(r.amount_usd)} · “{r.reason}”</span><span className="badge">{r.status}</span>{r.billing_line && <span className="muted">{r.billing_line}</span>}
              {persona === 'fde' && r.status === 'pending' && <><button className="btn btn-primary btn-sm" onClick={() => decide(r.id, true)}>Approve request</button><button className="btn btn-ghost btn-sm" onClick={() => decide(r.id, false)}>Decline</button></>}</div>
          ))}
          {persona === 'admin' && pending.length === 0 && <div><button className="btn btn-secondary" onClick={onRequest}>{DEG.requestMore}</button></div>}
        </div>
      )}
      {dead.length > 0 && (
        <div className="card stack" style={{ padding: 'var(--prg-space-3)' }} aria-label="Dead letters">
          <strong>Not delivered ({dead.length})</strong>
          {dead.map((d) => (
            <div key={d.id} className="row"><span className="grow num">{d.kind} · cand-{d.candidate_id ?? '?'} · {d.attempts} tries · {d.last_error ?? 'no detail'}</span>
              {persona === 'fde' && <button className="btn btn-secondary btn-sm" onClick={() => void api.retryDead(d.id).then(() => { toast('Sent again'); setDead(dead.filter((x) => x.id !== d.id)); }).catch(() => toast('Still failing. Retry later', 'err'))}>Retry now</button>}</div>
          ))}
        </div>
      )}
      <div className="stack" style={{ gap: 0 }} aria-label="Timeline">
        <strong>Timeline</strong>
        {events.length === 0 && <span className="muted">No degraded windows yet.</span>}
        {events.map((e, i) => <div key={i} className="ev-row"><div className="row"><span className="mono num muted">{e.ts ? ictTime(e.ts) : ''}</span><span className="grow">{e.text}</span></div></div>)}
      </div>
      {persona === 'fde' && cur?.cause === 'provider_limit' && (
        <div className="card stack" style={{ padding: 'var(--prg-space-3)' }} aria-label="Runbook">
          <strong>Runbook: provider limit</strong>
          <div className="row">
            <button className="btn btn-secondary btn-sm" onClick={() => void api.probe().then(() => toast('Probe sent')).catch(() => toast('Probe did not run. Retry', 'err'))}>Probe now</button>
            <input className="input grow" maxLength={120} placeholder="Update for the ticket (120 characters)" aria-label="Update note" value={note} onChange={(e) => setNote(e.target.value)} />
            <button className="btn btn-secondary btn-sm" disabled={!note.trim()} onClick={() => void api.postUpdate(note.trim()).then(() => { toast('Update posted'); setNote(''); }).catch(() => toast('Update did not post. Retry', 'err'))}>Post update</button>
          </div>
          <ol style={{ margin: 0, paddingLeft: 18 }}>{RUNBOOK.map((r) => <li key={r}>{r}</li>)}</ol>
        </div>
      )}
    </>
  );
}

export function Inspector() {
  const { degraded, persona, allowance, refreshAllowance, setRequestOpen, setInspectorOpen, isFde, aiOff, setAiOn, toast, cfg, health, metrics: shared } = useApp();
  const [tab, setTab] = useState<'events' | 'metrics' | 'health' | 'controls'>(() => { const t = sessionStorage.getItem(INSPECTOR_TAB_KEY); return t === 'controls' || t === 'health' ? t : 'events'; });
  const [events, setEvents] = useState<InspectorEvent[]>([]);
  const [runs, setRuns] = useState<InspectorRun[]>([]);
  const [m, setM] = useState<Metrics | null>(shared);
  const [evErr, setEvErr] = useState(false);
  const [filter, setFilter] = useState<(typeof I.filters)[number]>('All');
  const [confirm, setConfirm] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [reason, setReason] = useState('');
  const [fault, setFault] = useState<string | null>(health?.fault ?? null);
  const last = useRef(0);

  useEffect(() => { sessionStorage.removeItem(INSPECTOR_TAB_KEY); }, []);
  useEffect(() => { if (health && health.fault !== undefined) setFault(health.fault ?? null); }, [health]);
  useEffect(() => {
    let live = true;
    const tick = () => {
      api.events(last.current).then((ev) => {
        if (!live) return;
        setEvErr(false);
        if (!ev.length) return;
        last.current = Math.max(last.current, ...ev.map((e) => e.id));
        setEvents((cur) => [...ev.slice().reverse(), ...cur].slice(0, 300));
      }).catch(() => live && setEvErr(true));
      api.metrics().then((x) => live && setM(x)).catch(() => undefined);
      api.runs().then((r) => live && setRuns(r)).catch(() => undefined);
    };
    tick();
    const t = setInterval(tick, 2000);
    return () => { live = false; clearInterval(t); };
  }, []);

  const toggleAi = async (on: boolean, why: string) => {
    try { const r = await api.kill(on, why); setAiOn(r.ai_on); toast(r.ai_on ? 'AI scoring is on' : 'AI scoring is off for this deployment'); setConfirm(false); setReason(''); }
    catch { toast('The switch did not change. Nothing was lost. Retry', 'err'); }
  };
  const setF = async (f: string | null) => {
    try { const r = await api.fault(f); setFault(r.fault); toast(f ? `Fault set: ${FAULT_WORD[f] ?? f}` : 'Fault cleared'); } catch { toast('The fault did not change. Retry', 'err'); }
  };

  // Display list: hide folded events, roll a run's events into one line, merge repeated re-sorts within 10 s.
  const fbByRun = useMemo(() => {
    const m: Record<string, InspectorEvent[]> = {};
    for (const e of events) if (e.name === 'ai.fallback' && e.run_id) (m[String(e.run_id)] ??= []).push(e);
    return m;
  }, [events]);
  const items = useMemo(() => {
    const vis = events.filter((e) => e.name !== 'ai.fallback' && !e.props?.folded && (filter === 'All' || (filter === 'Guards' && e.level === 'guard') || (filter === 'Cost' && (e.level === 'cost' || e.cost_usd != null)) || (filter === 'Guest' && e.name.startsWith('guest.'))));
    const out: ({ kind: 'run'; runId: string; evs: InspectorEvent[] } | { kind: 'ev'; e: InspectorEvent; count: number })[] = [];
    const seen = new Set<string>();
    for (const e of vis) {
      if (e.run_id != null && e.run_id !== '') {
        const id = String(e.run_id);
        if (seen.has(id)) continue;
        seen.add(id);
        out.push({ kind: 'run', runId: id, evs: vis.filter((x) => String(x.run_id) === id) });
        continue;
      }
      const prev = out[out.length - 1];
      if (e.name === 'list.filtered' && prev?.kind === 'ev' && prev.e.name === 'list.filtered' && Math.abs(Date.parse(prev.e.ts) - Date.parse(e.ts)) < 10_000) { prev.count++; continue; }
      out.push({ kind: 'ev', e, count: 1 });
    }
    return out;
  }, [events, filter]);

  const latest = runs.length ? runs[0] : null;
  const aiOffEv = events.find((e) => e.name === 'ai.off');
  const quotaEv = events.find((e) => e.name === 'ai.quota' && Date.now() - Date.parse(e.ts) < 10 * 60 * 1000);
  const dg = degraded;
  const dgWord = dg ? (dg.cause === 'provider_limit' ? `Provider usage limit since ${ictTime(dg.since).slice(0, 5)}${dg.ticket ? ` · ${dg.ticket.id}` : ''}` : dg.cause === 'tenant_budget' ? 'Allowance used · keyword rules' : dg.cause === 'slow_ai' ? 'AI slow · keyword fallback' : null) : null;
  const status = dgWord ? dgWord : aiOff ? I.statusOff(aiOffEv ? ictTime(aiOffEv.ts).slice(0, 5) : '') : health?.ai_mode === 'mock' ? I.statusMock : I.statusReal;
  const bvb = m?.roi.build_vs_buy ?? cfg.cost.build_vs_buy ?? {};
  const faultWord = fault ? FAULT_WORD[fault] ?? fault : null;

  return (
    <>
      <aside className="drawer under-top" aria-label={S.inspector}>
        <header><h2 className="grow">{S.inspector}</h2><button className="btn btn-ghost btn-sm" onClick={() => setInspectorOpen(false)}>{S.close}</button></header>
        <div className="row" style={{ padding: 'var(--prg-space-2) var(--prg-space-4)' }} title={health?.ai_mode ? `Mode: ${health.ai_mode}` : undefined}>
          <span className={`badge ${aiOff || dg ? 'badge-warn' : 'badge-ok'}`}>{status}</span>
          <button className="btn btn-ghost btn-sm" onClick={() => setTab('controls')}>Kill switch</button>
          <span className="grow" />
          <span className="muted">{I.only(cfg.ui.brand.productName)}</span>
        </div>
        {quotaEv && <Banner kind="warn">{I.quota}</Banner>}
        <Tabs value={tab} onChange={setTab} tabs={[{ id: 'events', label: S.tabEvents }, { id: 'metrics', label: 'Metrics' }, { id: 'health', label: 'Health' }, { id: 'controls', label: S.tabControls }]} />
        <div className="body">
          <div className="tiles" aria-label="Headline numbers">
            <div className="tile"><div className="k">Cost per run</div><div className="v" style={{ fontSize: 22 }}>{m?.cost_per_run_usd == null ? I.noData : cost4(m.cost_per_run_usd)}</div><div className="muted">gate $0.12</div></div>
            <div className="tile"><div className="k">{I.tts}</div><div className="v" style={{ fontSize: 22 }}>{dur(m?.time_to_shortlist_s)}</div><div className="muted">Upload → shared shortlist · target ≤ 15 min</div></div>
            <div className="tile"><div className="k">AI</div><div className="v" style={{ fontSize: 16 }}>{status}</div></div>
          </div>
          {tab === 'events' ? (
            <>
              <div className="row" role="group" aria-label="Filter events">
                {I.filters.map((f) => <button key={f} className="chip" aria-pressed={filter === f} onClick={() => setFilter(f)}>{f}</button>)}
              </div>
              {evErr && <div className="field-err">{I.eventsErr}</div>}
              {items.length === 0 && !evErr && <div className="empty muted">{S.noEvents}</div>}
              {items.map((it) => it.kind === 'run'
                ? <RunLine key={`run-${it.runId}`} runId={it.runId} evs={it.evs} fb={fbByRun[it.runId] ?? []} run={runs.find((r) => String(r.run_id) === it.runId)} />
                : <Line key={it.e.id} e={it.e} count={it.count} />)}
            </>
          ) : tab === 'health' ? (
            <HealthTab allowance={allowance} persona={persona} onRequest={() => setRequestOpen(true)} refresh={refreshAllowance} />
          ) : tab === 'metrics' ? (
            <>
              <CostHeader m={m} run={latest} off={!!dg} />
              <div className="tiles">
                <div className="tile"><div className="k">Cache hit rate</div><div className="v">{pct(m?.cache_hit_rate)}</div></div>
                <div className="tile"><div className="k">Guardrails</div><div className="v">{m?.guardrail_seeded ? `Caught ${m.guardrail_caught} of ${m.guardrail_seeded}` : pct(m?.guardrail_catch_rate)}</div><div className="muted">seeded cases: PII, hidden instruction, unreadable scan</div></div>
                <div className="tile"><div className="k">Override rate</div><div className="v">{pct(m?.override_rate)}</div></div>
              </div>
              <div className="card stack" style={{ padding: 'var(--prg-space-3)', gap: 2 }}>
                <strong>ROI (estimate)</strong>
                <span className="num">Saved this batch {m ? `${Math.round(m.roi.minutes_saved)} min · ${usd(m.roi.usd_saved, 0)}` : I.noData}{aiOff ? ' (rules only)' : ''}</span>
                {m && <span className="muted">Estimate at ${m.roi.rate_usd_per_hour ?? ''}/h{m.roi.rate_assumption ? ', assumed' : ''}; minutes per CV by hand {m.roi.minutes_assumption ? 'assumed' : 'from the data room'}.</span>}
                {Object.entries(bvb).map(([k, v]) => <span key={k} className="num">{buyLabel(k, v)} · data room §5.5</span>)}
              </div>
            </>
          ) : (
            <>
              <div className="card stack" style={{ padding: 'var(--prg-space-3)' }}>
                <div className="switch-row">
                  <div><strong>{I.aiScoring}</strong><div className="muted">{aiOff ? I.offRules : I.on}</div></div>
                  {aiOff
                    ? <button className="btn btn-primary" onClick={() => void toggleAi(true, 'restore')}>{S.aiOn}</button>
                    : <button className="btn btn-danger" onClick={() => setConfirm(true)}>{S.killSwitch}</button>}
                </div>
              </div>
              <div className="card stack" style={{ padding: 'var(--prg-space-3)' }}>
                <strong>{I.faults}</strong>
                <div className="row" style={{ flexWrap: 'wrap' }}>
                  <button className="btn btn-secondary" disabled={!isFde} aria-pressed={fault === 'ai_timeout'} onClick={() => void setF('ai_timeout')}>{S.injectTimeout}</button>
                  <button className="btn btn-secondary" disabled={!isFde} aria-pressed={fault === 'low_confidence'} onClick={() => void setF('low_confidence')}>{S.injectLow}</button>
                  <button className="btn btn-secondary" disabled={!isFde} aria-pressed={fault === 'provider_limit'} onClick={() => void setF('provider_limit')}>{S.injectLimit}</button>
                  <button className="btn btn-ghost" disabled={!isFde} onClick={() => void setF(null)}>{S.clearFault}</button>
                </div>
                {!isFde && <span className="muted">{S.fdeOnly}</span>}
                {faultWord && <span className="badge badge-warn">{I.faultOn(faultWord)}</span>}
              </div>
              {isFde && <div className="card stack" style={{ padding: 'var(--prg-space-3)' }}><span className="muted">Clears every upload, link and override and reloads the seed data.</span><div><button className="btn btn-secondary" onClick={() => setConfirmReset(true)}>{I.reset}</button></div></div>}
            </>
          )}
        </div>
      </aside>
      {confirmReset && (
        <Modal title="Reset demo data?" onClose={() => setConfirmReset(false)}
          footer={<><button className="btn btn-secondary" onClick={() => setConfirmReset(false)}>{S.cancel}</button><button className="btn btn-danger" onClick={() => { setConfirmReset(false); void api.reset().then(() => { toast('Demo data reset'); setEvents([]); last.current = 0; fire('inspector.toggled', { reset: true }); }); }}>{I.reset}</button></>}>
          <p>Every upload, link and override is removed and the seed data is loaded again. It takes a few seconds.</p>
        </Modal>
      )}
      {confirm && (
        <Modal title={S.turnOffTitle} onClose={() => setConfirm(false)}
          footer={<><button className="btn btn-secondary" onClick={() => setConfirm(false)}>{S.cancel}</button><button className="btn btn-danger" disabled={reason.trim().length < 5} onClick={() => void toggleAi(false, reason.trim())}>{S.killSwitch}</button></>}>
          <p>{S.turnOffBody}</p>
          <label><span className="field-label">{I.reasonLogged}</span><textarea className="textarea" rows={2} autoFocus value={reason} onChange={(e) => setReason(e.target.value)} /></label>
        </Modal>
      )}
    </>
  );
}
