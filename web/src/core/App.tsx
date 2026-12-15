import { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { api } from './api';
import { AppProvider } from './state';
import type { Session, TenantConfig } from './types';
import { Shell } from './components/Shell';
import { ErrorState, Skeleton } from './components/ui';
import { RankedList } from './screens/RankedList';
import { CorePanel } from './screens/CorePanel';
import { GuestPage } from './screens/Guest';
import { ShortlistPage } from './screens/ShortlistPage';
import { NewJob } from './screens/NewJob';
import { Soon } from './screens/Soon';
import { Handoffs } from './screens/Handoffs';
import { S } from './strings';
import { Home } from './screens/Home';
import { Pool } from './screens/Pool';

// Dev only: every primitive in every variant. Never in the production bundle.
const Kit = import.meta.env.DEV ? lazy(() => import('./screens/Kit')) : null;

/* The final v2 route table. Screen builders replace the screen files, never this file. */
function AppRoutes() {
  return (
    <Routes>
      <Route path="/g/:token" element={<GuestPage />} />
      <Route path="*" element={
        <Shell>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/jobs/new" element={<NewJob />} />
            <Route path="/jobs/:id" element={<RankedList />} />
            <Route path="/shortlist" element={<ShortlistPage />} />
            <Route path="/core" element={<CorePanel />} />
            <Route path="/pool" element={<Pool />} />
            <Route path="/handoffs" element={<Handoffs />} />
            <Route path="/soon/:key" element={<Soon />} />
            {Kit && <Route path="/kit" element={<Suspense fallback={<Skeleton />}><Kit /></Suspense>} />}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Shell>
      } />
    </Routes>
  );
}

export function App() {
  const [boot, setBoot] = useState<{ cfg: TenantConfig; session: Session } | null>(null);
  const [err, setErr] = useState(false);
  const load = useCallback(() => {
    setErr(false);
    Promise.all([api.tenant(), api.session().catch(() => ({ role: 'recruiter', roles: [] }) as Session)])
      .then(([cfg, session]) => {
        if (cfg.theme) document.documentElement.dataset.tenant = cfg.theme; else delete document.documentElement.dataset.tenant;
        document.documentElement.dataset.density = cfg.ui.density;
        document.title = cfg.ui.brand.productName;
        setBoot({ cfg, session });
      })
      .catch(() => setErr(true));
  }, []);
  useEffect(load, [load]);
  if (err) return <ErrorState title={S.appErr} onRetry={load} />;
  if (!boot) return <div className="boot"><Skeleton rows={4} /></div>;
  return (
    <AppProvider cfg={boot.cfg} session={boot.session}>
      <AppRoutes />
    </AppProvider>
  );
}
