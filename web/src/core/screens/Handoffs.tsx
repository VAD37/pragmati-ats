// Hand-offs `/handoffs` (contract U): did each placed person reach the downstream system (payroll, the ERP)?
// One row per placed person: who, job, state, position, the receiver's reference, when. `Retry` on a failed one.
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { handoffApi } from '../api.handoff';
import type { Handoff, HandoffPage } from '../types.handoff';
import { useApp } from '../state';
import { Button, Card, EmptyState, ErrorState, Flag, PageHead, Skeleton, Tag } from '../components/ui';
import { poll } from '../poll';
import { fmtTime } from '../util';
import { HANDOFF as H } from '../strings/handoff';
import '../styles/list.css';
import '../styles/handoff.css';

const cap = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);
/** `15 Dec 14:05` (ICT); the full time in `title`. */
const when = (iso: string) => { const t = fmtTime(iso); const p = t.text.replace(',', '').split(' '); return { ...t, short: `${p[0]} ${p[1]} ${p[3] ?? ''}`.trim() }; };

export function Handoffs() {
  const { term, toast } = useApp();
  const [data, setData] = useState<HandoffPage | null>(null);
  const [err, setErr] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);

  const load = useCallback(() => handoffApi.list().then((r) => { setData(r); setErr(false); }).catch(() => setErr(true)), []);
  useEffect(() => poll(load, 5000), [load]); // a release in the Inspector shows as Sent without a reload

  const retry = async (h: Handoff) => {
    setBusy(h.id);
    try {
      const r = await handoffApi.retry(h.id);
      toast(r.state === 'sent' ? H.tSent : H.tHeld, r.state === 'sent' ? undefined : 'err');
    } catch { toast(H.tFailed, 'err'); }
    setBusy(null);
    void load();
  };

  const title = term('nav_4', H.title);
  const sys = data?.system ?? '';
  const c = data?.counts;
  const meta = data && (
    <span className="jl-meta">
      {sys && <span data-quote>{sys}</span>}
      {c && <span>{H.sent(c.sent)}</span>}
      {c && c.held > 0 && <span>{H.held(c.held)}</span>}
      {c && c.failed > 0 && <span>{H.failed(c.failed)}</span>}
      {c && c.queued > 0 && <span>{H.queued(c.queued)}</span>}
      {data.locked && sys && <Flag tone="lock" title={H.lockTip}>{H.locked(sys)}</Flag>}
    </span>
  );
  const items = data?.items ?? [];
  const firstFailed = items.find((i) => i.state === 'failed')?.id;

  if (data && !err && items.length === 0) {
    return (
      <div className="page">
        <PageHead title={title} meta={meta} />
        <EmptyState title={H.empty} icon="refresh" action={<Link className="btn btn-primary" data-primary="" data-testid="primary-action" to="/shortlist">{H.openShortlists}</Link>} />
      </div>
    );
  }

  return (
    <div className="page page-wide handoffs">
      <PageHead title={title} meta={meta} />
      <Card flush className="jl-card">
        <div className="ho-list" data-testid="list" role="table" aria-busy={!data && !err}>
          <div className="ho-head" role="row">
            <span role="columnheader">{term('person', H.colPerson)}</span>
            <span role="columnheader">{cap(term('job_word', H.colJob))}</span>
            <span role="columnheader">{H.colStatus}</span>
            <span role="columnheader" title={data?.source ? H.posTip(data.source) : undefined}>{H.colPosition}</span>
            <span role="columnheader" title={sys ? H.refTip(sys) : undefined}>{H.colReceipt}</span>
            <span role="columnheader">{H.colUpdated}</span>
            <span role="columnheader" />
          </div>
          {err && <ErrorState title={H.err} onRetry={() => void load()} />}
          {!data && !err && <Skeleton rows={4} />}
          {!err && items.map((h) => <Row key={h.id} h={h} source={data?.source ?? null} sys={sys} primary={h.id === firstFailed} busy={busy === h.id} onRetry={() => void retry(h)} />)}
        </div>
      </Card>
    </div>
  );
}

function State({ h }: { h: Handoff }) {
  if (h.state === 'held') return <Flag tone="lock" title={h.error ?? undefined}>{H.state.held}</Flag>;
  if (h.state === 'failed') return <Flag tone="warn" title={h.error ?? undefined}>{H.state.failed}</Flag>;
  return <Tag icon={h.state === 'sent' ? 'check' : 'clock'}>{H.state[h.state] ?? h.state}</Tag>;
}

function Row({ h, source, sys, primary, busy, onRetry }: { h: Handoff; source: string | null; sys: string; primary: boolean; busy: boolean; onRetry: () => void }) {
  const t = when(h.at);
  return (
    <div className="list-row ho-row" data-testid="row" role="row" data-state={h.state}>
      <strong className="row-title" data-quote>{h.who}</strong>
      <span className="ho-job" data-quote title={h.job_title}>{h.job_title}</span>
      <span><State h={h} /></span>
      <span><Tag title={source ? H.posTip(source) : undefined}><span data-quote>{h.position_ref}</span></Tag></span>
      <span>{h.ref && <Tag title={sys ? H.refTip(sys) : undefined}><span data-quote>{h.ref}</span></Tag>}</span>
      <span className="ho-when num"><time dateTime={t.dateTime} title={t.title}>{t.short}</time>{h.attempts > 1 && ` · ${H.tries(h.attempts)}`}</span>
      <span className="ho-act">
        {h.state === 'failed' && (primary
          ? <Button variant="primary" size="sm" icon="refresh" data-primary="" busy={busy} onClick={onRetry}>{H.retry}</Button>
          : <Button size="sm" icon="refresh" busy={busy} onClick={onRetry}>{H.retry}</Button>)}
      </span>
    </div>
  );
}
