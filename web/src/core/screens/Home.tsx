import { useEffect, useState } from 'react';
import { Navigate } from 'react-router-dom';
import { api } from '../api';
import { useApp } from '../state';
import { S } from '../strings';
import { ErrorState } from '../components/ui';

export function Home() {
  const { term } = useApp();
  const [id, setId] = useState<string | null | undefined>(undefined);
  const [err, setErr] = useState(false);
  const load = () => { setErr(false); api.jobs().then((j) => setId((j.find((x) => (x.demo_batch_size ?? 0) > 0) ?? j[0])?.id ?? null)).catch(() => setErr(true)); };
  useEffect(load, []);
  if (err) return <ErrorState what="The job list did not load." onRetry={load} />;
  if (id === undefined) return <div className="empty muted">{S.loading}</div>;
  if (id === null) return <div className="empty">No open {term('job_plural', 'jobs')} for your role.</div>;
  return <Navigate to={`/jobs/${id}`} replace />;
}
