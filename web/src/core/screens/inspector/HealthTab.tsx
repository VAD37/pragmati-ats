import { useEffect, useState, type ReactNode } from 'react';
import { poll } from '../../poll';
import { api } from '../../api';
import type { Allowance, DeadLetter, InspectorHealth, Metrics } from '../../types';
import { Button, Disclosure, Flag, Icon, Tag } from '../../components/ui';
import { secs } from '../Inspector';
import { FAULT_ERP_LOCK, FAULT_PAYROLL_LOCK } from '../../components/Shell';
import { useApp } from '../../state';
import { DS } from '../../strings';
import { INSPECTOR as I, RUNBOOK } from '../../strings/inspector';
import { ictTime, pct, usd } from '../../util';
import { money } from './eventFacts';

const DUP_NOTE = 'Duplicate Event ID Acknowledged — No Double Allocation';

function Row({ k, children }: { k: string; children: ReactNode }) {
  return <div className="insp-kv"><dt>{k}</dt><dd className="num">{children}</dd></div>;
}

export function HealthTab({ fault, metrics, allowance, refreshAllowance }: { fault: string | null; metrics: Metrics | null; allowance: Allowance | null; refreshAllowance: () => void }) {
  const { degraded, toast, cfg, term, session } = useApp();
  const [h, setH] = useState<InspectorHealth | null>(null);
  const [dead, setDead] = useState<DeadLetter[]>([]);
  const [note, setNote] = useState('');
  useEffect(() => {
    let live = true;
    const tick = () => Promise.all([
      api.deadLetters().then((d) => live && setDead(d.items)).catch(() => undefined),
      api.inspectorHealth().then((x) => live && setH(x)).catch(() => undefined),
    ]);
    const stop = poll(tick, 6000);
    return () => { live = false; stop(); };
  }, []);
  const cur = h?.current ?? degraded;
  const open = (h?.windows ?? []).find((w) => !w.ended_at);
  const share = (n?: number | null) => (n == null ? I.none : `${Math.round(n <= 1 ? n * 100 : n)}%`);
  const pending = allowance?.requests.filter((r) => r.status === 'pending') ?? [];
  const decide = (id: string | number, ok: boolean) => { void api.decideAllowance(id, ok).then(() => { toast(ok ? I.tApproved : I.tDeclined); refreshAllowance(); }).catch(() => toast(I.tFailed, 'err')); };
  const hcm = cfg.ui.showCoreHcmChrome;
  const erp = cfg.adapters?.includes('bench_erp');
  const downstream = term('downstream', hcm ? 'VN-PaySync Pre-Payroll Handoff' : 'Bench-Allocation ERP Sync');
  const m = metrics;
  const blended = m?.cost_per_eval_blended_usd ?? m?.cost_per_eval_cached_usd;
  return (
    <div className="stack insp-health">
      <dl className="insp-dl">
        {cur?.cause ? (
          <>
            <Row k={I.cause}>{I.causeWord[cur.cause] ?? cur.cause}</Row>
            <Row k={I.since}>{cur.since ? `${ictTime(cur.since).slice(0, 5)} ICT` : I.none}</Row>
            <Row k={I.cvsAffected}>{open?.cvs_affected ?? 0}</Row>
            <Row k={I.fallbackShare}>{share(h?.fallback_share)}</Row>
          </>
        ) : <div className="insp-kv insp-ok"><Icon name="check" size={14} /><span>{I.noFault}</span></div>}
        <Row k={downstream}>
          {hcm
            ? (fault === FAULT_PAYROLL_LOCK ? <Flag tone="lock"><span data-ds="payroll-lock">{DS.payrollLock}</span></Flag> : <Tag icon="check">{I.synced}</Tag>)
            : erp ? (fault === FAULT_ERP_LOCK ? <Flag tone="warn"><span data-ds="erp-sync">{DS.erpLockedShort}</span></Flag> : <Tag icon="check"><span data-ds="erp-sync">{DS.erpPillShort}</span></Tag>) : <Tag>{I.synced}</Tag>}
        </Row>
      </dl>
      {erp && (
        <Disclosure label={`Bench ERP · ${I.demoData}`} icon="layers">
          <ul className="insp-plain">
            <li data-ds="erp-sync">{fault === FAULT_ERP_LOCK ? DS.erpLocked : DS.erpPill}</li>
            <li className="insp-slate" data-ds="erp-dup">{DUP_NOTE}</li>
          </ul>
        </Disclosure>
      )}
      {pending.length > 0 && (
        <section className="insp-sec" aria-label={I.allowance}>
          <h3>{I.allowance}</h3>
          {pending.map((r) => (
            <div key={r.id} className="row">
              <span className="num mono">{r.ticket?.id ?? r.id}</span><span className="num">{usd(r.amount_usd)}</span>
              <span className="grow muted insp-clip" data-quote title={r.reason}>{r.reason}</span>
              {!session.pilot && <>
                <Button size="sm" icon="check" onClick={() => decide(r.id, true)}>{I.approve}</Button>
                <Button size="sm" icon="x" onClick={() => decide(r.id, false)}>{I.decline}</Button>
              </>}
            </div>
          ))}
        </section>
      )}
      {dead.length > 0 && (
        <section className="insp-sec" aria-label={I.dead}>
          <h3>{I.dead} <span className="num muted">{dead.length}</span></h3>
          {dead.map((d) => (
            <div key={d.id} className="row">
              <span className="mono grow insp-clip" title={d.last_error ?? ''}>{d.kind} · {d.attempts}×</span>
              <Button size="sm" icon="refresh" onClick={() => void api.retryDead(d.id).then(() => { toast(I.tSent); setDead(dead.filter((x) => x.id !== d.id)); }).catch(() => toast(I.tFailed, 'err'))}>{I.retry}</Button>
            </div>
          ))}
        </section>
      )}
      {(h?.windows ?? []).length > 0 && (
        <section className="insp-sec" aria-label={I.windows}>
          <h3>{I.windows}</h3>
          <table className="insp-table num">
            <thead><tr><th>{I.cause}</th><th>{I.wStart}</th><th>{I.wEnd}</th><th className="r">CVs</th></tr></thead>
            <tbody>{(h?.windows ?? []).map((w, i) => (
              <tr key={w.id ?? i}><td>{I.causeWord[w.cause] ?? w.cause}</td><td>{ictTime(w.started_at).slice(0, 5)}</td><td>{w.ended_at ? ictTime(w.ended_at).slice(0, 5) : I.wOpen}</td><td className="r">{w.cvs_affected ?? 0}</td></tr>
            ))}</tbody>
          </table>
        </section>
      )}
      <Disclosure label={I.moreMetrics} icon="activity">
        <dl className="insp-dl">
          <Row k={I.saved}>{m ? `${Math.round(m.roi.minutes_saved)} min · ${usd(m.roi.usd_saved, 0)}` : I.none}</Row>
          <Row k={I.cacheHit}>{pct(m?.cache_hit_rate)}</Row>
          <Row k={I.overrideRate}>{pct(m?.override_rate)}</Row>
          <Row k={I.guards}>{m?.guardrail_seeded ? `${m.guardrail_caught} / ${m.guardrail_seeded}` : pct(m?.guardrail_catch_rate)}</Row>
          <Row k={I.ttd}>{m?.time_to_decision_s != null ? secs(m.time_to_decision_s) : I.none}</Row>
          <Row k={I.coldCv}>{m?.cost_per_cv_cold_usd != null ? money(m.cost_per_cv_cold_usd) : I.none}</Row>
          <Row k={I.roi}>{m?.roi.rate_usd_per_hour ? `$${m.roi.rate_usd_per_hour}/h` : I.none}{blended != null ? ` · ${money(blended)}` : ''}</Row>
          <Row k={I.budget}>{m ? `${usd(m.budget.spent_usd)} / ${usd(m.budget.cap_usd)}` : I.none}</Row>
          {Object.entries(m?.roi.build_vs_buy ?? cfg.cost?.build_vs_buy ?? {}).map(([k, v]) => <Row key={k} k={k.replace(/_/g, ' ')}>{typeof v === 'number' ? usd(v, 0) : v}</Row>)}
        </dl>
      </Disclosure>
      <Disclosure label={I.runbook} icon="file">
        <ol className="insp-runbook">{RUNBOOK.map((r) => <li key={r} data-ds="runbook">{r}</li>)}</ol>
        <div className="row">
          {!session.pilot && <Button size="sm" icon="activity" onClick={() => void api.probe().then(() => toast(I.tProbe)).catch(() => toast(I.tFailed, 'err'))}>{I.probe}</Button>}
          <input className="input grow" maxLength={120} aria-label={I.update} placeholder={I.update} value={note} onChange={(e) => setNote(e.target.value)} />
          <Button size="sm" icon="send" disabled={!note.trim()} onClick={() => void api.postUpdate(note.trim()).then(() => { toast(I.tPosted); setNote(''); }).catch(() => toast(I.tFailed, 'err'))}>{I.post}</Button>
        </div>
      </Disclosure>
    </div>
  );
}
