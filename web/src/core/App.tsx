import { useCallback, useEffect, useState } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { api } from './api';
import { AppProvider } from './state';
import type { Session, TenantConfig } from './types';
import { Shell } from './components/Shell';
import { ErrorState } from './components/ui';
import { RankedList } from './screens/RankedList';
import { CorePanel } from './screens/CorePanel';
import { GuestPage } from './screens/Guest';
import { ShortlistPage } from './screens/ShortlistPage';
import { S } from './strings';
import { Home } from './screens/Home';

export function App() {
  const [boot, setBoot] = useState<{ cfg: TenantConfig; session: Session } | null>(null);
  const [err, setErr] = useState(false);
  const load = useCallback(() => {
    setErr(false);
    Promise.all([api.tenant(), api.session().catch(() => ({ role: 'recruiter', roles: [] }) as Session)])
      .then(([cfg, session]) => {
        if (cfg.theme) document.documentElement.dataset.tenant = cfg.theme; else delete document.documentElement.dataset.tenant;
        document.title = cfg.ui.brand.productName;
        setBoot({ cfg, session });
      })
      .catch(() => setErr(true));
  }, []);
  useEffect(load, [load]);
  if (err) return <ErrorState what="The workspace did not load." onRetry={load} />;
  if (!boot) return <div className="empty muted">{S.loading}</div>;
  return (
    <AppProvider cfg={boot.cfg} session={boot.session}>
      <Routes>
        <Route path="/g/:token" element={<GuestPage />} />
        <Route path="*" element={
          <Shell>
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="/jobs/:id" element={<RankedList />} />
              <Route path="/shortlist" element={<ShortlistPage />} />
              <Route path="/core" element={<CorePanel />} />
              <Route path="/soon/:key" element={<div className="page"><div className="empty">{S.notDemo}.</div></div>} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Shell>
        } />
      </Routes>
    </AppProvider>
  );
}
