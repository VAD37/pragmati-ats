import { Button, Flag } from '../../components/ui';
import { FAULT_ERP_LOCK, FAULT_PAYROLL_LOCK } from '../../components/Shell';
import { useApp } from '../../state';
import { FAULT_WORD, INSPECTOR as I } from '../../strings/inspector';

const BASE_FAULTS = ['ai_timeout', 'low_confidence', 'provider_limit'];

/** Controls: faults and reset. The kill switch is the drawer's one primary, in its sticky footer. */
export function ControlsTab({ fault, setFault, onReset }: { fault: string | null; setFault: (f: string | null) => void; onReset: () => void }) {
  const { cfg } = useApp();
  const faults = [...BASE_FAULTS, ...(cfg.ui.showCoreHcmChrome ? [FAULT_PAYROLL_LOCK] : []), ...(cfg.adapters?.includes('bench_erp') ? [FAULT_ERP_LOCK] : [])];
  return (
    <div className="stack insp-controls">
      <section className="insp-sec" aria-label={I.faults}>
        <h3>{I.faults}</h3>
        <div className="row wrap">
          {faults.map((f) => (
            <Button key={f} size="sm" aria-pressed={fault === f} className={fault === f ? 'insp-on' : undefined} onClick={() => setFault(f)}>{FAULT_WORD[f] ?? f}</Button>
          ))}
          <Button size="sm" icon="x" disabled={!fault} onClick={() => setFault(null)}>{I.clear}</Button>
        </div>
        {fault && <div><Flag tone="warn">{I.faultOn(FAULT_WORD[fault] ?? fault)}</Flag></div>}
      </section>
      <section className="insp-sec">
        <div><Button variant="danger" icon="refresh" onClick={onReset}>{I.reset}</Button></div>
      </section>
    </div>
  );
}
