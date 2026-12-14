import { useCallback, useEffect, useState } from 'react';
import { api, fire } from '../api';
import type { Manifest } from '../types';
import { ErrorState } from '../components/ui';

export function CorePanel() {
  const [m, setM] = useState<Manifest | null>(null);
  const [err, setErr] = useState(false);
  const load = useCallback(() => { setErr(false); api.manifest().then(setM).catch(() => setErr(true)); }, []);
  useEffect(() => { load(); fire('core.viewed'); }, [load]);
  if (err) return <div className="page"><ErrorState what="Manifest missing: the shared-core manifest could not be read" onRetry={load} /></div>;
  if (!m) return <div className="page muted">Loading…</div>;
  const counts = { core: 0, adapter: 0, config: 0 };
  m.units.forEach((u) => { counts[u.class]++; });
  return (
    <div className="page stack">
      <div className="page-head">
        <h1>Shared core</h1>
        <span className="badge badge-core num" title="Share of units that are core, across five axes">Total core: {m.total_core_pct.toFixed(1)}%</span>
      </div>
      <div className="card">
        <h2 style={{ marginBottom: 'var(--prg-space-3)' }}>Split per axis</h2>
        <div className="table-wrap" style={{ maxHeight: 'none' }}>
          <table className="grid">
            <thead><tr><th>Axis</th><th>Split</th><th className="r">Core</th><th className="r">Adapter</th><th className="r">Config</th></tr></thead>
            <tbody>
              {m.axes.map((a) => (
                <tr key={a.axis} style={{ cursor: 'default' }}>
                  <td>{a.axis}</td>
                  <td><div className="splitbar" aria-hidden><i className="c" style={{ width: `${a.core_pct}%` }} /><i className="a" style={{ width: `${a.adapter_pct}%` }} /><i className="g" style={{ width: `${a.config_pct}%` }} /></div></td>
                  <td className="r num">{a.core_pct.toFixed(1)}%</td><td className="r num">{a.adapter_pct.toFixed(1)}%</td><td className="r num">{a.config_pct.toFixed(1)}%</td>
                </tr>
              ))}
              <tr style={{ cursor: 'default' }}><td><strong>Total</strong></td><td /><td className="r num"><strong>{m.total_core_pct.toFixed(1)}%</strong></td><td /><td /></tr>
            </tbody>
          </table>
        </div>
      </div>
      <div className="card">
        <div className="row" style={{ marginBottom: 'var(--prg-space-3)' }}>
          <h2>Units</h2>
          <span className="badge badge-core num">core {counts.core}</span><span className="badge badge-adapter num">adapter {counts.adapter}</span><span className="badge badge-config num">config {counts.config}</span>
        </div>
        <div className="table-wrap" style={{ maxHeight: 360 }}>
          <table className="grid">
            <thead><tr><th>Path</th><th>Axis</th><th>Class</th></tr></thead>
            <tbody>
              {m.units.map((u) => (
                <tr key={u.path} style={{ cursor: 'default' }}>
                  <td className="mono">{u.path}</td><td>{u.axis}</td><td><span className={`badge badge-${u.class}`}>{u.class}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
