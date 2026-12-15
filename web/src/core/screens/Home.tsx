// PLACEHOLDER (foundation): the jobs builder replaces this file. It shows the page recipe: PageHead + list card.
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { useApp } from '../state';
import type { JobSummary } from '../types';
import { S } from '../strings';
import { BandBar, Card, EmptyState, ErrorState, Icon, PageHead, Skeleton, StatRow, StatTile } from '../components/ui';

export function Home() {
  const { term } = useApp();
  const [jobs, setJobs] = useState<JobSummary[] | null>(null);
  const [err, setErr] = useState(false);
  const load = () => { setErr(false); api.jobs().then(setJobs).catch(() => setErr(true)); };
  useEffect(load, []);
  const plural = term('job_plural', 'Jobs');
  const cvs = (jobs ?? []).reduce((n, j) => n + j.cv_count, 0);
  const strong = (jobs ?? []).reduce((n, j) => n + (j.band_counts?.A ?? 0), 0);
  return (
    <div className="page">
      <PageHead title={plural}
        primary={<Link to="/jobs/new" className="btn btn-primary" data-testid="primary-action"><Icon name="plus" />{S.newJob}</Link>} />
      {err ? <ErrorState title={S.jobsErr} onRetry={load} /> : !jobs ? <Skeleton /> : jobs.length === 0 ? <EmptyState title={S.noJobs} icon="briefcase" /> : (
        <>
          <StatRow>
            <StatTile value={jobs.length} label={plural} />
            <StatTile value={cvs} label="CVs" />
            <StatTile value={strong} label="Band A" />
          </StatRow>
          <Card flush>
            <ul className="list">
              {jobs.map((j) => (
                <li key={j.id}>
                  <Link to={`/jobs/${j.id}`} className="list-row list-row-tall" data-testid="row">
                    <span className="grow"><strong className="row-title">{j.title}</strong><span className="row-sub num">{j.unit} · {S.cvCount(j.cv_count)}</span></span>
                    <span className="row-bar"><BandBar counts={j.band_counts ?? {}} legend /></span>
                    <Icon name="chevron-right" />
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        </>
      )}
    </div>
  );
}
