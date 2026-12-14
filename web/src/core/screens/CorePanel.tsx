import { useCallback, useEffect, useState } from 'react';
import { api, fire } from '../api';
import { ErrorState } from '../components/ui';

type Cls = 'core' | 'adapter' | 'config';
interface Report {
  axes: { axis: string; capabilities: number; core_pct: number; adapter_pct: number; config_pct: number; carbon_pct: number; silico_pct: number }[];
  total_core_pct: number; total_adapter_pct: number; total_config_pct: number;
  capabilities: { id: string; name: string; axis: string; class: Cls; tenant: string | null; evidence: string[] }[];
  loc_view: { axes: { axis: string; loc: number; core_pct: number; adapter_pct: number; config_pct: number }[]; total_loc: number; total_core_pct: number };
  target: { low: number; high: number; in_range: boolean };
}

export function CorePanel() {
  const [m, setM] = useState<Report | null>(null);
  const [err, setErr] = useState(false);
  const load = useCallback(() => { setErr(false); api.manifest().then((r) => setM(r as unknown as Report)).catch(() => setErr(true)); }, []);
  useEffect(() => { load(); fire('core.viewed'); }, [load]);
  if (err) return <div className="page"><ErrorState what="The shared-core manifest did not load." onRetry={load} /></div>;
  if (!m) return <div className="page muted">Loading</div>;
  const counts = { core: 0, adapter: 0, config: 0 };
  m.capabilities.forEach((u) => { counts[u.class]++; });
  return (
    <div className="page stack">
      <div className="page-head">
        <h1>Shared core</h1>
        </div>
      <div>
        <span className="badge badge-core num">{m.total_core_pct.toFixed(1)}% core across {m.axes.length} axes · target 60–75% · {m.total_core_pct >= 60 && m.total_core_pct <= 75 ? 'In range' : 'Out of range'}</span>
        <div className="muted">From shared-core.json, checked in CI.</div>
      </div>
      <div className="card">
        <h2 style={{ marginBottom: 'var(--prg-space-3)' }}>Split per axis</h2>
        <div className="table-wrap" style={{ maxHeight: 'none' }}>
          <table className="grid">
            <thead><tr><th>Axis</th><th className="r">Units</th><th>Split</th><th className="r">Core</th><th className="r">Adapter</th><th className="r">Config</th></tr></thead>
            <tbody>
              {m.axes.map((a) => (
                <tr key={a.axis} style={{ cursor: 'default' }}>
                  <td>{a.axis}</td><td className="r num">{a.capabilities}</td>
                  <td><div className="splitbar" aria-hidden><i className="c" style={{ width: `${a.core_pct}%` }} /><i className="a" style={{ width: `${a.adapter_pct}%` }} /><i className="g" style={{ width: `${a.config_pct}%` }} /></div></td>
                  <td className="r num">{a.core_pct.toFixed(1)}%</td><td className="r num">{a.adapter_pct.toFixed(1)}%</td><td className="r num">{a.config_pct.toFixed(1)}%</td>
                </tr>
              ))}
              <tr style={{ cursor: 'default' }}><td><strong>Total</strong></td><td className="r num"><strong>{m.capabilities.length}</strong></td><td /><td className="r num"><strong>{m.total_core_pct.toFixed(1)}%</strong></td><td className="r num">{m.total_adapter_pct.toFixed(1)}%</td><td className="r num">{m.total_config_pct.toFixed(1)}%</td></tr>
            </tbody>
          </table>
        </div>
      </div>
      <div className="card">
        <div className="row" style={{ marginBottom: 'var(--prg-space-3)' }}>
          <h2>Capabilities</h2>
          <span className="badge badge-core num">core {counts.core}</span><span className="badge badge-adapter num">adapter {counts.adapter}</span><span className="badge badge-config num">config {counts.config}</span>
        </div>
        <div className="table-wrap" style={{ maxHeight: 360 }}>
          <table className="grid">
            <thead><tr><th>Id</th><th>Capability</th><th>Axis</th><th>Class</th><th>Tenant</th><th>Evidence</th></tr></thead>
            <tbody>
              {m.capabilities.map((u) => (
                <tr key={u.id} style={{ cursor: 'default' }}>
                  <td className="mono">{u.id}</td><td>{u.name}</td><td>{u.axis}</td><td><span className={`badge badge-${u.class}`}>{u.class}</span></td><td>{u.tenant ?? ''}</td><td className="mono">{u.evidence.join(', ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <div className="card">
        <h2 style={{ marginBottom: 'var(--prg-space-3)' }}>Lines of code (second view)</h2>
        <p className="muted">Core is large because it is built once; adapters are thin mocks.</p>
        <div className="table-wrap" style={{ maxHeight: 'none' }}>
          <table className="grid">
            <thead><tr><th>Axis</th><th className="r">LOC</th><th className="r">Core</th><th className="r">Adapter</th><th className="r">Config</th></tr></thead>
            <tbody>
              {m.loc_view.axes.map((a) => (
                <tr key={a.axis} style={{ cursor: 'default' }}>
                  <td>{a.axis}</td><td className="r num">{a.loc}</td><td className="r num">{a.core_pct.toFixed(1)}%</td><td className="r num">{a.adapter_pct.toFixed(1)}%</td><td className="r num">{a.config_pct.toFixed(1)}%</td>
                </tr>
              ))}
              <tr style={{ cursor: 'default' }}><td><strong>Total</strong></td><td className="r num">{m.loc_view.total_loc}</td><td className="r num"><strong>{m.loc_view.total_core_pct.toFixed(1)}%</strong></td><td /><td /></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
