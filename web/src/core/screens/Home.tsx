import { useEffect, useState } from 'react';
import { Navigate } from 'react-router-dom';
import { api } from '../api';
import { ErrorState } from '../components/ui';

export function Home() {
  const [id, setId] = useState<string | null | undefined>(undefined);
  const [err, setErr] = useState(false);
  const load = () => { setErr(false); api.jobs().then((j) => setId(j[0]?.id ?? null)).catch(() => setErr(true)); };
  useEffect(load, []);
  if (err) return <ErrorState what="Could not load jobs" onRetry={load} />;
  if (id === undefined) return <div className="empty muted">Loading…</div>;
  if (id === null) return <div className="empty">No jobs yet.</div>;
  return <Navigate to={`/jobs/${id}`} replace />;
}
