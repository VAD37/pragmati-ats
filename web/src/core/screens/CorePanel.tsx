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
    const total = has ? caps.length : (a.capabilities ?? 0);
    return {
      axis: a.axis, total,
      shared: has ? caps.filter((c) => c.class === 'core').length : Math.round((a.core_pct * total) / 100),
      byTenant: tenants.map((t) => (has ? caps.filter((c) => c.tenant === t).length : Math.round((pctOf(a, `${t}_pct`) * total) / 100))),
    };
  });
}

/** Capability units by class. Counted from the capability list, so the headline, bar and table always agree. */
export function classMix(r: CoreReport) {
  const caps = r.capabilities ?? [];
  if (caps.length) {
    const k = (c: string) => caps.filter((x) => x.class === c).length;
    return { n: caps.length, core: k('core'), adapter: k('adapter'), config: k('config') };
  }
  const n = r.total_capabilities ?? r.axes.reduce((s, a) => s + (a.capabilities ?? 0), 0);
  const core = Math.round((r.total_core_pct * n) / 100);
  const adapter = Math.round(((r.total_adapter_pct ?? 0) * n) / 100);
  return { n, core, adapter, config: Math.max(0, n - core - adapter) };
}

export function CorePanel() {
  const [r, setR] = useState<CoreReport | null>(null);
  const [err, setErr] = useState(false);
  const load = useCallback(() => { setErr(false); api.manifest().then((x) => setR(x as unknown as CoreReport)).catch(() => setErr(true)); }, []);
  useEffect(() => { load(); fire('core.viewed'); }, [load]);
  if (err) return <div className="page"><PageHead title={C.title} /><ErrorState title={C.err} onRetry={load} /></div>;
  if (!r) return <div className="page" aria-busy="true"><PageHead title={C.title} /><Skeleton rows={4} /></div>;
  const tenants = reportTenants(r);
  const mix = classMix(r);
  const rows = axisCounts(r, tenants);
  const caps = r.capabilities ?? [];
  const byAxis = (axis: string, cls: string) => caps.filter((c) => c.axis === axis && c.class === cls).length;
  const segs = [
    { key: 'core', cls: 'core-seg-core', label: C.legendCore, n: mix.core },
    { key: 'adapter', cls: 'core-seg-adapter', label: C.legendAdapter, n: mix.adapter },
    { key: 'config', cls: 'core-seg-config', label: C.legendConfig, n: mix.config },
  ];
  const share = (k: number) => (mix.n ? (k / mix.n) * 100 : 0);
  const sum = (f: (a: (typeof rows)[number]) => number) => rows.reduce((s, x) => s + f(x), 0);
  return (
    <div className="page core-page stack">
      <PageHead title={C.title} />
      <div>
        <div className="core-hero">
          <span className="core-big num" data-testid="core-pct">{p1(share(mix.core))}</span>
          <span className="core-target num">{C.target}</span>
        </div>
        <div className="core-basis num">{C.basis(mix.n)}</div>
      </div>
      <div>
        <div className="core-bar" role="img" aria-label={segs.map((g) => `${g.label} ${p1(share(g.n))}`).join(', ')}>
          {segs.map((g) => <i key={g.key} className={g.cls} style={{ width: `${share(g.n)}%` }} title={`${g.label} · ${g.n}`} />)}
        </div>
        <div className="core-legend num">
          {segs.map((g) => <span key={g.key}><i className={g.cls} />{g.label} {p1(share(g.n))}</span>)}
        </div>
      </div>
      <Card flush>
        <table className="core-table" data-testid="list">
          <thead><tr><th>{C.axis}</th><th className="r">{C.units}</th><th className="r">{C.colCore}</th><th className="r">{C.colAdapter}</th><th className="r">{C.colConfig}</th>{tenants.map((t) => <th key={t} className="r">{C.only(axisName(t))}</th>)}</tr></thead>
          <tbody>
            {rows.map((a) => <tr key={a.axis}><td>{axisName(a.axis)}</td><td className="r">{a.total}</td><td className="r">{a.shared}</td><td className="r">{byAxis(a.axis, 'adapter')}</td><td className="r">{byAxis(a.axis, 'config')}</td>{a.byTenant.map((n, i) => <td key={tenants[i]} className="r">{n}</td>)}</tr>)}
            <tr className="total"><td>{C.total}</td><td className="r">{mix.n}</td><td className="r">{mix.core}</td><td className="r">{mix.adapter}</td><td className="r">{mix.config}</td>{tenants.map((t, i) => <td key={t} className="r">{sum((x) => x.byTenant[i])}</td>)}</tr>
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
