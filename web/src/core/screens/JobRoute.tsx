import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { listApi } from '../api.list';
import { EmptyState } from '../components/ui';
import { useApp } from '../state';
import { S } from '../strings';
import { RankedList } from './RankedList';

/** /jobs/:id (contract W2): an id the server does not know shows the not-found state with a link to Jobs, never a blank list. */
export function JobRoute() {
  const { id = '' } = useParams();
  const { term } = useApp();
  const [gone, setGone] = useState('');
  useEffect(() => {
    setGone('');
    listApi.job(id).catch((e: unknown) => { if ((e as { status?: number } | null)?.status === 404) setGone(id); });
  }, [id]);
  if (gone !== id) return <RankedList key={id} />;
  return (
    <div className="page" data-testid="job-gone">
      <EmptyState icon="file" title={S.jobGone(term('job_word', 'job'))} action={<Link className="btn btn-secondary" to="/">{term('nav_1', S.navJobs)}</Link>} />
    </div>
  );
}
