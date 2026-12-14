import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { Wordmark } from '../../tenant';
import { useApp } from '../state';

import { usd } from '../util';
import { Banner, Toasts } from './ui';
import { S } from '../strings';
import { Inspector } from '../screens/Inspector';

const Layout = createContext<(v: boolean) => void>(() => undefined);
/** Screens call this with true while a split-pane inspector is open. */
export const useRailCollapse = () => useContext(Layout);

const HCM_MODULES = ['PeopleCore', 'VN-PaySync', 'TimeGrid', 'PerfCycle 360'];

function AvatarMenu() {
  const { session, setRole, cfg, canInspect, toast } = useApp();
  const [open, setOpen] = useState(false);
  const initials = session.role.slice(0, 2).toUpperCase();
  return (
    <div style={{ position: 'relative' }}>
      <button className="avatar" aria-haspopup="menu" aria-expanded={open} aria-label={`Role: ${session.role}`} onClick={() => setOpen(!open)}>{initials}</button>
      {open && (
        <div className="menu" role="menu">
          <div className="menu-title">Signed in as role (demo sign-in)</div>
          {(session.roles.length ? session.roles : cfg.roles).map((r) => (
            <button key={r} role="menuitemradio" aria-checked={r === session.role} className="menu-item"
              onClick={() => { setRole(r).then(() => toast(`Role set to ${r}`)).catch(() => toast('Could not change role', 'err')); setOpen(false); }}>
              <span>{r}</span>{r === session.role && <span>✓</span>}
            </button>
          ))}
          {canInspect && cfg.ui.shellLayout === 'topnav' && (
            <Link to="/core" className="menu-item" role="menuitem" onClick={() => setOpen(false)}>Shared core</Link>
          )}
        </div>
      )}
    </div>
  );
}

function TopBar() {
  const { cfg, canInspect, inspectorOpen, setInspectorOpen, metrics, showCost, term } = useApp();
  const loc = useLocation();
  const topnav = cfg.ui.shellLayout === 'topnav';
  const brand = (
    <Link to="/" className="brand" style={{ color: 'inherit', textDecoration: 'none' }}>
      <Wordmark id={cfg.ui.brand.wordmark} name={cfg.ui.brand.productName} />
    </Link>
  );
  const pill = showCost && metrics && (cfg.ui.showRecruiterFinOpsPopups || canInspect) && (
    <span className="badge num" title="AI spend against the monthly cap">
      AI Quota: {usd(metrics.budget.spent_usd, 0)} / {usd(metrics.budget.cap_usd, 0)} ({Math.round((metrics.budget.spent_usd / (metrics.budget.cap_usd || 1)) * 100)}%)
    </span>
  );
  const links = [
    { to: '/', label: term('nav_1', 'Jobs') },
    { to: '/soon/pool', label: term('nav_2', 'Talent Pool') },
    { to: '/shortlist', label: term('nav_3', 'Shortlists & Guest Links') },
    { to: '/soon/sync', label: term('nav_4', 'Sync') },
  ];
  const crumb = loc.pathname.startsWith('/core') ? 'Shared core' : loc.pathname.startsWith('/shortlist') ? 'Shortlists' : term('job', 'Job') + 's';
  return (
    <header className={`topbar ${topnav ? 'topnav' : ''}`}>
      {brand}
      {topnav ? (
        <nav className="topnav-links" aria-label="Main">
          {links.map((l) => <NavLink key={l.to} to={l.to} end={l.to === '/'} className={({ isActive }) => (isActive ? 'active' : '')}>{l.label}</NavLink>)}
        </nav>
      ) : (
        <span className="crumbs grow">ATS / {crumb}</span>
      )}
      {!topnav && <span className="grow" />}
      {pill}
      {term('downstream_sync', '') && <span className="badge badge-ok" title="Downstream sync health"><i className="dot" /> {term('downstream_sync', '')} synced</span>}
      <span className="badge" title="Row-level security scopes every read">{term('isolation', cfg.ui.showCoreHcmChrome ? 'Sovereign VPC · RLS Active' : 'Isolation Active')}</span>
      {canInspect && (
        <button className="btn btn-secondary btn-sm" aria-pressed={inspectorOpen} onClick={() => setInspectorOpen(!inspectorOpen)}>{S.inspector}</button>
      )}
      <AvatarMenu />
    </header>
  );
}

function Rail({ collapsed }: { collapsed: boolean }) {
  const { cfg, term } = useApp();
  const item = (to: string, ico: string, label: string, end = false) => (
    <NavLink to={to} end={end} className={({ isActive }) => `rail-item ${isActive ? 'active' : ''}`} title={label}>
      <span className="rail-ico">{ico}</span><span className="rail-label">{label}</span>
    </NavLink>
  );
  return (
    <nav className={`rail ${collapsed ? 'collapsed' : ''}`} aria-label="Modules">
      <div className="rail-group">TalentFlow ATS</div>
      {item('/', 'R', term('job', 'Job') + 's', true)}
      {item('/shortlist', 'S', 'Shortlists & links')}
      {item('/core', 'C', 'Shared core')}
      {cfg.ui.showCoreHcmChrome && (
        <>
          <div className="rail-group">Pragmati HCM</div>
          {HCM_MODULES.map((m) => (
            <span key={m} className="rail-item off" title={`${m} (not part of this demo)`}><span className="rail-ico">{m[0]}</span><span className="rail-label">{m}</span></span>
          ))}
        </>
      )}
    </nav>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { cfg, aiOff, budgetHeld, inspectorOpen } = useApp();
  const [inspecting, setInspecting] = useState(false);
  const [wide, setWide] = useState(window.innerWidth >= 1440);
  useEffect(() => {
    const h = () => setWide(window.innerWidth >= 1440);
    window.addEventListener('resize', h);
    return () => window.removeEventListener('resize', h);
  }, []);
  const rail = cfg.ui.shellLayout === 'rail';
  return (
    <Layout.Provider value={setInspecting}>
      <div className="app">
        <TopBar />
        {aiOff && <Banner kind="warn"><strong>AI Scoring Paused</strong> — Deterministic Keyword Triage Active. Scores come from keyword rules only.</Banner>}
        {budgetHeld && <Banner kind="lock"><strong>AI budget reached</strong> — new AI scoring is held. Cached results still work.</Banner>}
        <div className="app-body">
          {rail && <Rail collapsed={inspecting && !wide} />}
          <main className="main">{children}</main>
        </div>
        {inspectorOpen && <Inspector />}
        <Toasts />
      </div>
    </Layout.Provider>
  );
}

