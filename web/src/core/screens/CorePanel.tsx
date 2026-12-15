import { useCallback, useEffect, useState } from 'react';
import { api, fire } from '../api';
import { Card, Disclosure, ErrorState, PageHead, Skeleton } from '../components/ui';
import { CORE as C } from '../strings/inspector';
import type { CoreReport } from '../types.insp';
import '../styles/inspector.css';

const UPPER: Record<string, string> = { ai: 'AI', api: 'API', ui: 'UI', loc: 'LOC' };
const axisName = (a: string) => { const s = a.split(/[_\s]+/).map((w) => UPPER[w.toLowerCase()] ?? w).join(' '); return s.charAt(0).toUpperCase() + s.slice(1); };
const p1 = (n: number) => `${n.toFixed(1)}%`;

const CLASS_KEYS = new Set(['core', 'adapter', 'config']);
/** The tenants the manifest names, in manifest order: from the capabilities, else from its total_<tenant>_pct keys. */
export function reportTenants(r: CoreReport): string[] {
  const fromCaps = (r.capabilities ?? []).map((c) => c.tenant).filter((t): t is string => !!t);
  const fromKeys = Object.keys(r).map((k) => /^total_(\w+)_pct$/.exec(k)?.[1]).filter((t): t is string => !!t && !CLASS_KEYS.has(t));
  return [...new Set(fromCaps.length ? fromCaps : fromKeys)];
}
const pctOf = (o: object, key: string): number => { const v = (o as Record<string, unknown>)[key]; return typeof v === 'number' ? v : 0; };

/** Per axis, in capability units: shared (core class), then one count per tenant-only column. */
export function axisCounts(r: CoreReport, tenants: string[] = reportTenants(r)) {
  return r.axes.map((a) => {
    const caps = (r.capabilities ?? []).filter((c) => c.axis === a.axis);
    const has = caps.length > 0;
    const total = a.capabilities ?? caps.length;
    return {
      axis: a.axis,
      shared: has ? caps.filter((c) => c.class === 'core').length : Math.round((a.core_pct * total) / 100),
      byTenant: tenants.map((t) => (has ? caps.filter((c) => c.tenant === t).length : Math.round((pctOf(a, `${t}_pct`) * total) / 100))),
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
  const tenants = reportTenants(r);
  const tPct = tenants.map((t) => pctOf(r, `total_${t}_pct`));
  const rows = axisCounts(r, tenants);
  const tot = { shared: rows.reduce((s, x) => s + x.shared, 0), byTenant: tenants.map((_, i) => rows.reduce((s, x) => s + x.byTenant[i], 0)) };
  return (
    <div className="page core-page stack">
      <PageHead title={C.title} />
      <div className="core-hero">
        <span className="core-big num" data-testid="core-pct">{p1(shared)}</span>
        <span className="core-target num">{C.target}</span>
      </div>
      <div>
        <div className="core-bar" role="img" aria-label={`${[C.shared, ...tenants.map(axisName)].join(', ')}: ${[shared, ...tPct].map(p1).join(', ')}`}>
          <i className="core-seg-shared" style={{ width: `${shared}%` }} title={`${C.shared} ${p1(shared)}`} />
          {tenants.map((t, i) => <i key={t} className={`core-seg-t${i + 1}`} style={{ width: `${tPct[i]}%` }} title={`${axisName(t)} ${p1(tPct[i])}`} />)}
        </div>
        <div className="core-legend num">
          <span><i className="core-seg-shared" />{C.shared}</span>
          {tenants.map((t, i) => <span key={t}><i className={`core-seg-t${i + 1}`} />{axisName(t)} {p1(tPct[i])}</span>)}
        </div>
      </div>
      <Card flush>
        <table className="core-table" data-testid="list">
          <thead><tr><th>{C.axis}</th><th className="r">{C.shared}</th>{tenants.map((t) => <th key={t} className="r">{axisName(t)}</th>)}</tr></thead>
          <tbody>
            {rows.map((a) => <tr key={a.axis}><td>{axisName(a.axis)}</td><td className="r">{a.shared}</td>{a.byTenant.map((n, i) => <td key={tenants[i]} className="r">{n}</td>)}</tr>)}
            <tr className="total"><td>{C.total}</td><td className="r">{tot.shared}</td>{tot.byTenant.map((n, i) => <td key={tenants[i]} className="r">{n}</td>)}</tr>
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
