// Talent pool `/pool`: who exists in the shared database, where each person was ranked, and who is locked.
// Five-second read: the count, the five status tiles, and one line per person with its lock flag.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { poolApi } from '../api.pool';
import type { PoolItem, PoolPage, PoolSeen, PoolStage, PoolStatus } from '../types.pool';
import { useApp } from '../state';
import { Button, Card, EmptyState, ErrorState, Flag, Icon, Menu, PageHead, SlideOver, Skeleton, StatRow, StatTile, Tag, type MenuItem } from '../components/ui';
import { useRailCollapse } from '../components/Shell';
import { fmtTime } from '../util';
import { BAND_TEXT } from '../strings';
import { lockLabel } from '../util.list';
import { POOL } from '../strings/pool';
import '../styles/list.css';
import '../styles/pool.css';

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ');
const STATUSES: PoolStatus[] = ['available', 'soft_locked', 'hard_locked', 'placed', 'bench'];
const isStatus = (s: string | null): s is PoolStatus => !!s && (STATUSES as string[]).includes(s);
/** `12 Jan` from an ISO date, ICT. */
const dayMonth = (d: string) => fmtTime(d.length === 10 ? `${d}T00:00:00+07:00` : d).text.split(' ').slice(0, 2).join(' ');
const dayFull = (d: string) => fmtTime(d.length === 10 ? `${d}T00:00:00+07:00` : d).text.split(',')[0];

export function Pool() {
  const { cfg, term } = useApp();
  const bench = cfg.ui.benchStaffing === true; // config flag: people are engineers on a bench, not candidates
  const collapseRail = useRailCollapse();
  const [sp, setSp] = useSearchParams();
  const status = isStatus(sp.get('status')) ? (sp.get('status') as PoolStatus) : null;
  const pod = sp.get('pod') ?? '';
  const [q, setQ] = useState('');
  const [data, setData] = useState<PoolPage | null>(null);
  const [everyone, setEveryone] = useState<number | null>(null);
  const [err, setErr] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const seq = useRef(0);

  const load = useCallback(() => {
    const mine = ++seq.current;
    setErr(false);
    poolApi.list({ q: q.trim() || undefined, pod: pod || undefined, status: status ?? undefined, limit: 500 })
      .then((r) => { if (mine !== seq.current) return; setData(r); if (!q.trim() && !pod && !status) setEveryone(r.total); })
      .catch(() => mine === seq.current && setErr(true));
  }, [q, pod, status]);
  useEffect(() => { const t = setTimeout(load, q ? 200 : 0); return () => clearTimeout(t); }, [load, q]);
  useEffect(() => { collapseRail(!!open); return () => collapseRail(false); }, [open, collapseRail]);

  const pods = useMemo(() => data?.pods ?? [], [data]);
  const c = data?.counts;
  const items = data?.items ?? [];
  const person = open ? items.find((i) => i.candidate_id === open) ?? null : null;
  const title = term('nav_2', POOL.title);
  const scopeAll = c && !pod && !q.trim() ? c.available + c.soft_locked + c.hard_locked + c.placed : null; // counts ignore the status filter
  const total = everyone ?? scopeAll;
  const meta = (
    <span className="jl-meta">
      {total != null && <span>{POOL.people(total, bench)}</span>}
      {pods.length > 0 && <span>{POOL.pods(pods.length)}</span>}
    </span>
  );

  const href = (patch: Record<string, string | null>) => {
    const n = new URLSearchParams(sp);
    Object.entries(patch).forEach(([k, v]) => (v ? n.set(k, v) : n.delete(k)));
    const s = n.toString();
    return `/pool${s ? `?${s}` : ''}`;
  };
  const setParam = (k: string, v: string | null) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); setSp(n, { replace: true }); };
  const clear = () => { setQ(''); setSp(new URLSearchParams(), { replace: true }); };
  const podName = pods.find((p) => p.id === pod)?.name;
  const podItems: MenuItem[] = [
    { id: 'all', label: POOL.allPods, checked: !pod, onSelect: () => setParam('pod', null) },
    ...pods.map((p) => ({ id: p.id, label: `${p.name} · ${p.engineers}`, checked: pod === p.id, onSelect: () => setParam('pod', p.id) })),
  ];
  const tile = (s: PoolStatus, label: string) => <StatTile value={c ? c[s] : '–'} label={label} to={href({ status: status === s ? null : s })} />;
  const empty = !!data && !err && items.length === 0;

  return (
    <div className="page page-wide page-fill pool">
      <PageHead title={title} meta={meta} />
      <div className="pool-stats" data-on={status ?? undefined} aria-label={POOL.colStatus}>
        <StatRow>
          {tile('available', POOL.available)}
          {tile('soft_locked', POOL.soft)}
          {tile('hard_locked', POOL.hard)}
          {tile('placed', POOL.placed)}
          {tile('bench', POOL.bench)}
        </StatRow>
      </div>

      <div className={cx('split', open && 'pool-split-open')}>
        <div className="split-list">
          <div className="toolbar" data-testid="filters" role="group" aria-label={POOL.podFilter}>
            {pods.length > 0 && <Menu label={podName ?? POOL.allPods} icon="layers" items={podItems} />}
            <label className="search"><Icon name="search" /><input className="input" placeholder={POOL.searchPh} aria-label={POOL.searchPh} value={q} onChange={(e) => setQ(e.target.value)} /></label>
          </div>

          <Card flush className="jl-card">
            <div className="pool-list" data-testid="list" role="table" aria-busy={!data && !err}>
              <div className="pool-head" role="row">
                <span role="columnheader">{term('person', POOL.colPerson(bench))}</span>
                <span role="columnheader">{POOL.colRole}</span>
                <span role="columnheader">{POOL.colYears}</span>
                <span role="columnheader" className="pool-c-skills">{POOL.colSkills}</span>
                <span role="columnheader">{POOL.colStatus}</span>
                <span role="columnheader">{POOL.colRanked}</span>
              </div>
              <div className="pool-body">
                {err && <ErrorState title={POOL.err} onRetry={load} />}
                {!data && !err && <Skeleton rows={8} />}
                {!err && items.map((i) => <Row key={i.candidate_id} i={i} open={open === i.candidate_id} onOpen={() => setOpen(open === i.candidate_id ? null : i.candidate_id)} />)}
                {empty && <EmptyState title={bench ? POOL.empty : POOL.emptyPeople} icon="search" action={<Button icon="x" onClick={clear}>{POOL.clear}</Button>} />}
              </div>
            </div>
          </Card>
        </div>
        {person && <Pane i={person} onClose={() => setOpen(null)} />}
      </div>
    </div>
  );
}

/** One lock chip at most (contract Q2): never the pod, demand or client. Bench is a tag, shown only when there is no lock. */
function Status({ i }: { i: PoolItem }) {
  const { status } = i.lock;
  const blocks = i.lock.blocks ?? status !== 'SOFT_LOCKED';
  if (status === 'SOFT_LOCKED') return <Flag tone={blocks ? 'lock' : 'warn'} title={POOL.tipSoft}>{lockLabel({ status, blocks })}</Flag>;
  if (status === 'HARD_LOCKED') return <Flag tone="lock" title={POOL.tipHard}>{lockLabel({ status })}</Flag>;
  if (status === 'PLACED') return <Flag tone="info" title={POOL.tipPlaced}>{lockLabel({ status })}</Flag>;
  if (i.bench_rolloff_date) return <Tag icon="clock" title={POOL.tipBench}>{POOL.tagBench(dayMonth(i.bench_rolloff_date))}</Tag>;
  return null;
}

/** The percent a demand gave this person, in its band colour; the demand and pod in `title`. */
function SeenChip({ s }: { s: PoolSeen }) {
  const tip = [s.job_title, s.pod].filter(Boolean).join(' · ');
  return <span className={`score score-sm score-${s.band.toLowerCase()}`} data-testid="band-chip" data-band={s.band} title={tip} aria-label={`${tip} · ${Math.round(s.score)}% · ${BAND_TEXT[s.band]}`}>{`${Math.round(s.score)}%`}</span>;
}

function Row({ i, open, onOpen }: { i: PoolItem; open: boolean; onOpen: () => void }) {
  const best = i.seen_in.slice(0, 3);
  const rest = i.seen_in.length - best.length;
  return (
    <div className={cx('list-row pool-row', open && 'sel')} data-testid="row" role="button" tabIndex={0} aria-pressed={open} onClick={onOpen}
      onKeyDown={(e) => { if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); onOpen(); } }}>
      <strong className="row-title" data-quote>{i.ref}</strong>
      <span className="pool-role" data-quote>{i.role}</span>
      <span className="num pool-yrs" title={POOL.tipYears}>{i.years != null ? POOL.yrs(i.years) : ''}</span>
      <span className="row-tags pool-c-skills">{i.skills.slice(0, i.bench_rolloff_date && i.lock.status === 'AVAILABLE' ? 2 : 3).map((s) => <Tag key={s}><span data-quote>{s}</span></Tag>)}</span>
      <span className="pool-status"><Status i={i} /></span>
      <span className="pool-seen">
        {best.map((s) => <SeenChip key={s.job_id} s={s} />)}
        {rest > 0 && <span className="pool-more num" title={POOL.tipMore(rest)}>{POOL.more(rest)}</span>}
      </span>
    </div>
  );
}

/** One demand the viewer may see (contract Q3): title, then each step reached with its time. */
function StageLine({ st }: { st: PoolStage }) {
  return (
    <li data-testid="stage-line">
      <strong data-quote>{st.job_title}</strong>
      <span className="pool-steps">{st.steps.map((x, k) => {
        const t = x.at ? fmtTime(x.at) : null;
        return <span key={`${x.status}${k}`} className="pool-step">{POOL.step[x.status] ?? x.status}{t && <> <time className="num muted" dateTime={t.dateTime} title={t.title}>{dayMonth(x.at as string)}</time></>}</span>;
      })}</span>
    </li>
  );
}

/** The person's facts, every demand they were ranked for, the lock and agency ownership. Title plus facts. */
function Pane({ i, onClose }: { i: PoolItem; onClose: () => void }) {
  const lockText = i.lock.status === 'AVAILABLE' ? POOL.lockFree : lockLabel({ status: i.lock.status, blocks: i.lock.blocks ?? i.lock.status !== 'SOFT_LOCKED' });
  const since = i.lock.since ? fmtTime(i.lock.since) : null;
  return (
    <SlideOver title={i.ref} testId="evidence" onClose={onClose}
      meta={<span className="jl-meta"><span data-quote>{i.role}</span>{i.years != null && <span>{POOL.yrs(i.years)}</span>}</span>}>
      <dl className="pool-facts" data-testid="pool-facts">
        <dt>{POOL.lock}</dt>
        <dd className={cx('pool-lock', i.lock.status !== 'AVAILABLE' && 'on')}>{i.lock.pod ? <>{`${lockText} · `}<span data-quote>{i.lock.pod}</span></> : lockText}</dd>
        {since && <><dt>{POOL.since}</dt><dd><time dateTime={since.dateTime} title={since.title}>{since.text}</time></dd></>}
        {i.bench_rolloff_date && <><dt>{POOL.benchFrom}</dt><dd>{dayFull(i.bench_rolloff_date)}</dd></>}
        {i.agency_owned_until && <><dt>{POOL.agency}</dt><dd>{dayFull(i.agency_owned_until)}</dd></>}
        {(i.stages ?? []).length > 0 && <><dt>{POOL.stages}</dt><dd><ul className="pool-stages" data-testid="stages">{(i.stages ?? []).map((st) => <StageLine key={st.job_id} st={st} />)}</ul></dd></>}
        <dt>{POOL.source}</dt><dd data-quote>{i.source}</dd>
        <dt>{POOL.skills}</dt><dd className="row-tags wrap">{i.skills.map((s) => <Tag key={s}><span data-quote>{s}</span></Tag>)}</dd>
      </dl>
      <section className="pool-ranked">
        <h3>{POOL.rankedFor}<span className="count num">{i.seen_in.length}</span></h3>
        {i.seen_in.length === 0 ? <p className="muted">{POOL.notRanked}</p> : (
          <ul className="pool-demands">
            {i.seen_in.map((s) => (
              <li key={s.job_id}>
                <Link to={`/jobs/${encodeURIComponent(s.job_id)}`} className="pool-demand">
                  <span className="grow pool-demand-t"><strong data-quote>{s.job_title}</strong>{s.pod && <span className="muted" data-quote>{s.pod}</span>}</span>
                  <SeenChip s={s} />
                  <Icon name="chevron-right" size={14} />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </SlideOver>
  );
}
