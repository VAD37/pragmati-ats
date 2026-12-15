// Home (contract C2, E, H3, H4, H13, K5): what needs me, and which job do I open.
import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api';
import { jobPath, jobsApi } from '../api.jobs';
import { useApp } from '../state';
import type { Band, JobSummary } from '../types';
import { BAND_TEXT, S } from '../strings';
import { jobWords } from '../strings/jobs';
import { Button, Card, EmptyState, ErrorState, Icon, PageHead, Skeleton, StatRow, StatTile, Tag, type IconName } from '../components/ui';
import '../styles/jobs.css';

export type NeedKind = 'review' | 'answers' | 'next' | 'send' | 'rank';
export interface Need { job: JobSummary; kind: NeedKind; n: number; order: number }
const n0 = (v: number | undefined | null) => v ?? 0;
const time = (j: JobSummary) => (j.created_at ? Date.parse(j.created_at) || 0 : 0);
/** Newest first; jobs without a date keep the server's order, after the dated ones. */
export const newestFirst = (jobs: JobSummary[]): JobSummary[] => jobs.map((j, i) => ({ j, i })).sort((a, b) => time(b.j) - time(a.j) || a.i - b.i).map((x) => x.j);

/** Contract E as amended: at most one line per job (its first rule), sorted by rule then newest job, first five. */
export function needsYou(jobs: JobSummary[]): Need[] {
  const out: Need[] = [];
  for (const job of newestFirst(jobs)) {
    const flagged = n0(job.flagged_open); const answered = n0(job.answered); const sent = n0(job.sent);
    if (flagged > 0) out.push({ job, kind: 'review', n: flagged, order: 1 });
    else if (n0(job.decided) > 0) out.push({ job, kind: 'next', n: n0(job.decided), order: 2.5 }); // decided = answered by every reviewer, next step still due
    else if (answered > 0) out.push({ job, kind: 'answers', n: answered, order: 2 });
    else if (n0(job.band_counts?.A) > 0 && sent === 0) out.push({ job, kind: 'send', n: n0(job.band_counts?.A), order: 3 });
    else if (job.cv_count === 0) out.push({ job, kind: 'rank', n: 0, order: 4 });
  }
  return out.sort((a, b) => a.order - b.order).slice(0, 5); // stable: newest first inside a rule
}
/** The four numbers. A tile whose field the API does not send is left out. */
export function homeStats(jobs: JobSummary[]): { open: number; cvs: number; flagged: number | null; awaiting: number | null } {
  const has = (k: 'flagged_open' | 'sent') => jobs.some((j) => j[k] !== undefined);
  return {
    open: jobs.length, cvs: jobs.reduce((n, j) => n + n0(j.cv_count), 0),
    flagged: has('flagged_open') ? jobs.reduce((n, j) => n + n0(j.flagged_open), 0) : null,
    awaiting: has('sent') ? jobs.reduce((n, j) => n + (j.awaiting ?? Math.max(0, n0(j.sent) - n0(j.answered))), 0) : null,
  };
}

const BANDS: Band[] = ['A', 'B', 'C', 'D'];
/** One bar, four band segments, each showing its count (H3). Composed here: the kit BandBar is a thin bar without counts. */
function BandSplit({ counts }: { counts: Partial<Record<Band, number>> }) {
  const label = BANDS.map((b) => `${b} ${n0(counts[b])}`).join(' · ');
  return (
    <span className="bandsplit num" role="img" aria-label={label}>
      {BANDS.map((b) => n0(counts[b]) > 0 && <span key={b} className={`bandsplit-seg bandsplit-${b.toLowerCase()}`} style={{ flexGrow: n0(counts[b]) }} title={`${b} · ${BAND_TEXT[b]} · ${n0(counts[b])}`}>{n0(counts[b])}</span>)}
    </span>
  );
}

const NEED_ICON: Record<NeedKind, IconName> = { review: 'flag', answers: 'eye', next: 'chevron-right', send: 'send', rank: 'list' };

export function Home() {
  const { cfg, term, toast } = useApp();
  const nav = useNavigate();
  const [jobs, setJobs] = useState<JobSummary[] | null>(null);
  const [err, setErr] = useState(false);
  const [ranking, setRanking] = useState<string | null>(null);
  const load = useCallback(() => { setErr(false); api.jobs().then(setJobs).catch(() => setErr(true)); }, []);
  useEffect(load, [load]);

  const w = jobWords(cfg.tenant_mode, term);
  const plural = term('job_plural', S.navJobs);
  const newJob = <Link to="/jobs/new" className="btn btn-primary" data-testid="primary-action" data-primary><Icon name="plus" />{w.newJob}</Link>;
  const facts = <span className="home-facts"><span>{S.homeFactRanked}</span><span>{S.homeFactMasked}</span></span>;
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

  const rank = (job: JobSummary) => {
    setRanking(job.id);
    jobsApi.scorePool(job.id).then((r) => nav(jobPath(job.id, r.run_id))).catch(() => { setRanking(null); toast(S.homeRankFailed, 'err'); });
  };
  const needButton = (n: Need) => {
    const id = encodeURIComponent(n.job.id);
    const link = (to: string, text: string) => <Link to={to} className="btn btn-ghost btn-sm home-need-btn"><Icon name={NEED_ICON[n.kind]} />{text}</Link>;
    if (n.kind === 'review') return link(`/jobs/${id}?flagged=1`, S.homeReview(n.n));
    if (n.kind === 'answers') return link(`/shortlist?job=${id}`, S.homeAnswers(n.n));
    if (n.kind === 'next') return link(`/shortlist?job=${id}`, S.homeNext);
    if (n.kind === 'send') return link(`/jobs/${id}?send=1`, term('send_shortlist', 'Send'));
    return <Button size="sm" icon="list" className="home-need-btn" busy={ranking === n.job.id} disabled={ranking !== null} onClick={() => rank(n.job)}>{S.homeRank}</Button>;
  };

  if (err) return <div className="page home"><PageHead title={plural} meta={facts} /><ErrorState title={S.homeErr(cap(w.jobs))} onRetry={load} /></div>;
  if (!jobs) return <div className="page home"><PageHead title={plural} meta={facts} /><Skeleton /></div>;
  if (jobs.length === 0) return <div className="page home"><PageHead title={plural} meta={facts} /><Card><EmptyState title={S.homeEmpty(w.jobs)} icon="briefcase" action={newJob} /></Card></div>;

  const stats = homeStats(jobs);
  const needs = needsYou(jobs);
  return (
    <div className="page home">
      <PageHead title={plural} meta={facts} primary={newJob} />
      <StatRow>
        <StatTile value={stats.open} label={S.homeTileOpen(w.jobs)} />
        <StatTile value={stats.cvs} label={S.homeTileCvs} />
        {stats.flagged !== null && <StatTile value={stats.flagged} label={S.homeTileFlagged} />}
        {stats.awaiting !== null && <StatTile value={stats.awaiting} label={S.homeTileAwaiting} />}
      </StatRow>

      <div data-testid="needs-you">
        <Card flush title={S.homeNeeds}>
          {needs.length === 0 ? <p className="home-quiet"><Icon name="check" />{S.homeNothing}</p> : (
            <ul className="list">
              {needs.map((n) => (
                <li key={n.job.id}>
                  <div className="list-row home-need" data-testid="row" data-need={n.kind}>
                    <strong className="row-title grow" data-quote>{n.job.title}</strong>
                    {needButton(n)}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div data-testid="list">
        <Card flush>
          <div className="home-jobs" role="table" aria-label={plural}>
            <div className="home-jobs-head" role="row">
              <span role="columnheader">{plural}</span>
              <span role="columnheader">{term('unit', 'Unit')}</span>
              <span role="columnheader" className="home-num">{S.homeColCvs}</span>
              <span role="columnheader" title={S.homeBandsTitle}>{S.homeColBands}</span>
            </div>
            {newestFirst(jobs).map((j) => (
              <Link key={j.id} to={`/jobs/${encodeURIComponent(j.id)}`} className="list-row home-job" role="row" data-testid="row">
                <span className="row-title home-title" role="cell"><strong data-quote>{j.title}</strong>{j.source_ref && cfg.job_source?.name && <span className="home-src" data-testid="source-fact">{S.sourceFact(cfg.job_source.name, j.source_ref)}</span>}</span>
                <span className="home-unit" role="cell" data-quote>{j.unit}</span>
                <span className="home-num num" role="cell">{j.cv_count}</span>
                <span role="cell">{j.cv_count > 0 ? <BandSplit counts={j.band_counts ?? {}} /> : <Tag title={S.homeNotRankedTitle}>{S.homeNotRanked}</Tag>}</span>
              </Link>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
