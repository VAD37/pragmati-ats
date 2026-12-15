import { useCallback, useEffect, useState } from 'react';
import { api, fire } from '../api';
import { Card, Disclosure, ErrorState, PageHead, Skeleton } from '../components/ui';
import { CORE as C } from '../strings/inspector';
import type { CoreReport } from '../types.insp';
import '../styles/inspector.css';

const UPPER: Record<string, string> = { ai: 'AI', api: 'API', ui: 'UI', loc: 'LOC' };
const axisName = (a: string) => { const s = a.split(/[_\s]+/).map((w) => UPPER[w.toLowerCase()] ?? w).join(' '); return s.charAt(0).toUpperCase() + s.slice(1); };
const p1 = (n: number) => `${n.toFixed(1)}%`;

/** Per axis, in capability units: shared (core class), Carbon-only, Silico-only. */
export function axisCounts(r: CoreReport) {
  return r.axes.map((a) => {
    const caps = (r.capabilities ?? []).filter((c) => c.axis === a.axis);
    const has = caps.length > 0;
    const total = a.capabilities ?? caps.length;
    return {
      axis: a.axis,
      shared: has ? caps.filter((c) => c.class === 'core').length : Math.round((a.core_pct * total) / 100),
      carbon: has ? caps.filter((c) => c.tenant === 'carbon').length : Math.round(((a.carbon_pct ?? 0) * total) / 100),
      silico: has ? caps.filter((c) => c.tenant === 'silico').length : Math.round(((a.silico_pct ?? 0) * total) / 100),
    };
  });
}

export function CorePanel() {
  const [r, setR] = useState<CoreReport | null>(null);
  const [err, setErr] = useState(false);
  const load = useCallback(() => { setErr(false); api.manifest().then((x) => setR(x as unknown as CoreReport)).catch(() => setErr(true)); }, []);
  useEffect(() => { load(); fire('core.viewed'); }, [load]);
  if (err) return <div className="page"><PageHead title={C.title} /><ErrorState title={C.err} onRetry={load} /></div>;
  if (!r) return <div className="page" aria-busy="true"><PageHead title={C.title} /><Skeleton rows={4} /></div>;
  const shared = r.total_core_pct;
  const carbon = r.total_carbon_pct ?? 0;
  const silico = r.total_silico_pct ?? 0;
  const rows = axisCounts(r);
  const tot = rows.reduce((a, x) => ({ shared: a.shared + x.shared, carbon: a.carbon + x.carbon, silico: a.silico + x.silico }), { shared: 0, carbon: 0, silico: 0 });
  return (
    <div className="page core-page stack">
      <PageHead title={C.title} />
      <div className="core-hero">
        <span className="core-big num" data-testid="core-pct">{p1(shared)}</span>
        <span className="core-target num">{C.target}</span>
      </div>
      <div>
        <div className="core-bar" role="img" aria-label={`${C.split}: ${p1(shared)}, ${p1(carbon)}, ${p1(silico)}`}>
          <i className="core-seg-shared" style={{ width: `${shared}%` }} title={`${C.shared} ${p1(shared)}`} />
          <i className="core-seg-carbon" style={{ width: `${carbon}%` }} title={`${C.carbon} ${p1(carbon)}`} />
          <i className="core-seg-silico" style={{ width: `${silico}%` }} title={`${C.silico} ${p1(silico)}`} />
        </div>
        <div className="core-legend num">
          <span><i className="core-seg-shared" />{C.shared}</span>
          <span><i className="core-seg-carbon" />{C.carbon} {p1(carbon)}</span>
          <span><i className="core-seg-silico" />{C.silico} {p1(silico)}</span>
        </div>
      </div>
      <Card flush>
        <table className="core-table" data-testid="list">
          <thead><tr><th>{C.axis}</th><th className="r">{C.shared}</th><th className="r">{C.carbon}</th><th className="r">{C.silico}</th></tr></thead>
          <tbody>
            {rows.map((a) => <tr key={a.axis}><td>{axisName(a.axis)}</td><td className="r">{a.shared}</td><td className="r">{a.carbon}</td><td className="r">{a.silico}</td></tr>)}
            <tr className="total"><td>{C.total}</td><td className="r">{tot.shared}</td><td className="r">{tot.carbon}</td><td className="r">{tot.silico}</td></tr>
          </tbody>
        </table>
      </Card>
      <div className="core-facts mono">{C.facts}</div>
      <Disclosure label={C.loc}>
        {r.loc_view && (
          <table className="core-table">
            <thead><tr><th>{C.axis}</th><th className="r">{C.locCol}</th><th className="r">{C.shared}</th></tr></thead>
            <tbody>
              {r.loc_view.axes.map((a) => <tr key={a.axis}><td>{axisName(a.axis)}</td><td className="r">{a.loc}</td><td className="r">{p1(a.core_pct)}</td></tr>)}
              <tr className="total"><td>{C.total}</td><td className="r">{r.loc_view.total_loc}</td><td className="r">{p1(r.loc_view.total_core_pct)}</td></tr>
            </tbody>
          </table>
        )}
        {(r.capabilities ?? []).length > 0 && (
          <table className="core-table">
            <thead><tr><th>{C.capabilities}</th><th>{C.axis}</th><th>{C.shared}</th></tr></thead>
            <tbody>{(r.capabilities ?? []).map((c) => (
              <tr key={c.id}><td className="mono" title={c.evidence.join(', ')}>{c.id} · {c.name}</td><td>{axisName(c.axis)}</td><td>{c.class === 'core' ? C.shared : c.tenant ? axisName(c.tenant) : c.class}</td></tr>
            ))}</tbody>
          </table>
        )}
      </Disclosure>
    </div>
  );
}
