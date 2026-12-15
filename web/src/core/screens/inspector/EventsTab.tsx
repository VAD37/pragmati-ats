import { useEffect, useMemo, useState } from 'react';
import { api } from '../../api';
import type { AiCall, InspectorEvent, InspectorRun } from '../../types';
import { FilterChip, ErrorState, EmptyState } from '../../components/ui';
import { FACT as T, INSPECTOR as I } from '../../strings/inspector';
import { S } from '../../strings';
import { ictTime } from '../../util';
import { eventFacts, eventMetric, matches, money, tone, type EventFilter } from './eventFacts';

const FILTERS: EventFilter[] = ['All', 'Guards', 'Cost', 'Guest'];

function RunDetail({ runId, run }: { runId: string; run?: InspectorRun }) {
  const [calls, setCalls] = useState<AiCall[] | null>(null);
  useEffect(() => { let live = true; api.aiCalls(runId).then((c) => live && setCalls(c)).catch(() => live && setCalls([])); return () => { live = false; }; }, [runId]);
  return (
    <div className="insp-run">
      {run && <div className="insp-facts num">{`${run.cvs} CVs · ${run.cache_hits} ${I.cached} · ${run.ai_calls} ${I.aiCalls} · ${money(run.cost_usd)} · ${Math.round(run.duration_s)} s`}</div>}
      {calls && calls.length > 0 && (
        <table className="insp-table num" aria-label={I.aiCalls}>
          <thead><tr><th>{T.colCv}</th><th>{T.colModel}</th><th className="r">{T.colTokens}</th><th className="r">ms</th><th className="r">$</th></tr></thead>
          <tbody>{calls.map((c, i) => (
            <tr key={i}><td className="mono">{c.cv_id ?? '—'}</td><td className="mono">{c.model}</td><td className="r">{c.tokens_in + c.tokens_out}</td><td className="r">{c.latency_ms}</td><td className="r">{c.cache_hit ? I.cached : money(c.cost_usd)}</td></tr>
          ))}</tbody>
        </table>
      )}
    </div>
  );
}

function EventLine({ e, count, run }: { e: InspectorEvent; count: number; run?: InspectorRun }) {
  const [open, setOpen] = useState(false);
  const metric = eventMetric(e);
  const runId = e.run_id ?? (e.props?.run_id as string | undefined);
  return (
    <li className={`insp-ev insp-${tone(e)} ${open ? 'open' : ''}`}>
      <div className="insp-ev-row" data-testid="row" role="button" tabIndex={0} aria-expanded={open} title={open ? S.hideRaw : S.showRaw}
        onClick={() => setOpen(!open)} onKeyDown={(k) => { if (k.key === 'Enter' || k.key === ' ') { k.preventDefault(); setOpen(!open); } }}>
        <i className="insp-dot" aria-hidden />
        <time className="num muted insp-time" dateTime={e.ts} title={e.ts}>{ictTime(e.ts).slice(0, 5)}</time>
        <span className="mono insp-name">{e.name}</span>
        <span className="insp-fact grow">{eventFacts(e)}{count > 1 && <span className="num muted"> ×{count}</span>}</span>
        {metric && <span className="insp-metric mono">{metric}</span>}
      </div>
      {open && (
        <div className="insp-raw">
          {runId && e.name.startsWith('run.') && <RunDetail runId={String(runId)} run={run} />}
          <pre className="mono">{JSON.stringify(e, null, 2)}</pre>
        </div>
      )}
    </li>
  );
}

export function EventsTab({ events, runs, err, onRetry }: { events: InspectorEvent[]; runs: InspectorRun[]; err: boolean; onRetry: () => void }) {
  const [filter, setFilter] = useState<EventFilter>('All');
  const items = useMemo(() => {
    const out: { e: InspectorEvent; count: number }[] = [];
    for (const e of events) {
      if (e.props?.folded || !matches(e, filter)) continue;
      const prev = out[out.length - 1];
      if (prev && prev.e.name === e.name && eventFacts(prev.e) === eventFacts(e) && Math.abs(Date.parse(prev.e.ts) - Date.parse(e.ts)) < 60_000) { prev.count++; continue; }
      out.push({ e, count: 1 });
    }
    return out;
  }, [events, filter]);
  const counts = useMemo(() => Object.fromEntries(FILTERS.map((f) => [f, events.filter((e) => matches(e, f)).length])) as Record<EventFilter, number>, [events]);
  return (
    <>
      <div className="insp-chips" role="group" aria-label={I.filterLabel}>
        {FILTERS.map((f) => <FilterChip key={f} active={filter === f} onClick={() => setFilter(f)} title={`${counts[f]}`}>{I.filters[f]}</FilterChip>)}
      </div>
      {err && events.length === 0 ? <ErrorState title={I.eventsErr} onRetry={onRetry} />
        : items.length === 0 ? <EmptyState title={S.noEvents} icon="activity" />
        : <ul className="insp-list" data-testid="list">{items.map(({ e, count }) => <EventLine key={e.id} e={e} count={count} run={runs.find((r) => String(r.run_id) === String(e.run_id ?? e.props?.run_id))} />)}</ul>}
    </>
  );
}
