import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { Wordmark } from '../tenantSlot';
import { useApp } from '../state';
import { money } from '../util';
import { Banner, Toasts } from './ui';
import { AllowanceModal, DegradedBanner } from './DegradedBanner';
import { S, roleLabel } from '../strings';
import { Inspector } from '../screens/Inspector';

const Layout = createContext<(v: boolean) => void>(() => undefined);
/** Screens call this with true while a split-pane inspector is open. */
export const useRailCollapse = () => useContext(Layout);

const CrumbCtx = createContext<(t: string | null) => void>(() => undefined);
/** A screen calls this with its title so the page crumb reads "Job Requisitions / {title}". */
export const useCrumbTitle = () => useContext(CrumbCtx);
export const INSPECTOR_TAB_KEY = 'ats_inspector_tab';

function AvatarMenu() {
  const { session, setRole, cfg, canInspect, toast } = useApp();
  const [open, setOpen] = useState(false);
  const rl = (r: string) => cfg.role_labels?.[r] ?? roleLabel(r);
  const initials = session.role.slice(0, 2).toUpperCase();
  return (
    <div style={{ position: 'relative' }}>
      <button className="avatar" aria-haspopup="menu" aria-expanded={open} aria-label={`${S.roleLabel}: ${rl(session.role)}`} onClick={() => setOpen(!open)}>{initials}</button>
      {open && (
        <div className="menu" role="menu">
          <div className="menu-title">{S.roleLabel}: {rl(session.role)}</div>
          {(session.roles.length ? session.roles : cfg.roles).map((r) => (
            <button key={r} role="menuitemradio" aria-checked={r === session.role} className="menu-item"
              onClick={() => {
                const needsCode = (session.ops_roles ?? []).includes(r);
                if (needsCode && session.ops_configured === false) { toast(S.opsNotConfigured, 'err'); setOpen(false); return; }
                const code = needsCode ? window.prompt(S.opsCodePrompt) : undefined;
                if (needsCode && !code) { toast(S.opsCodeNeeded, 'err'); setOpen(false); return; }
                setRole(r, code ?? undefined).then(() => toast(`Role set to ${rl(r)}`)).catch(() => toast(needsCode ? S.opsCodeWrong : 'Could not change role', 'err'));
                setOpen(false);
              }}>
              <span>{rl(r)}</span>{r === session.role && <span>✓</span>}
            </button>
          ))}
          {(session.pod_roles ?? []).includes(session.role) && (session.pods ?? []).map((p) => (
            <button key={p.id} role="menuitemradio" aria-checked={p.id === session.pod} className="menu-item"
              onClick={() => { setRole(session.role, undefined, p.id).then(() => toast(`Pod set to ${p.name}`)).catch(() => toast('Could not change pod', 'err')); setOpen(false); }}>
              <span>{p.name}</span>{p.id === session.pod && <span>✓</span>}
            </button>
          ))}
          {canInspect && cfg.ui.shellLayout === 'topnav' && (
            <Link to="/core" className="menu-item" role="menuitem" onClick={() => setOpen(false)}>{S.sharedCore}</Link>
          )}
        </div>
      )}
    </div>
  );
}

function TopBar({ crumbTitle }: { crumbTitle: string | null }) {
  const { cfg, canInspect, inspectorOpen, setInspectorOpen, metrics, term } = useApp();
  const loc = useLocation();
  const topnav = cfg.ui.shellLayout === 'topnav';
  const brand = (
    <Link to="/" className="brand" style={{ color: 'inherit', textDecoration: 'none' }}>
      <Wordmark id={cfg.ui.brand.wordmark} name={cfg.ui.brand.productName} />
    </Link>
  );
  // Quota pill: only where the tenant shows FinOps popups, and only to fde and admin.
  const { degraded, persona, setRequestOpen } = useApp();
  const pctUsed = metrics && metrics.budget.cap_usd > 0 ? Math.round((metrics.budget.spent_usd / metrics.budget.cap_usd) * 100) : 0;
  const pill = cfg.ui.showRecruiterFinOpsPopups && canInspect && metrics && (
    degraded && degraded.cause !== 'slow_ai'
      ? <span className="badge badge-warn" title="AI scoring state">AI paused · keyword triage</span>
      : persona === 'admin' && pctUsed >= 80
        ? <button className="badge badge-warn num" onClick={() => setRequestOpen(true)}>AI Quota: {pctUsed}% Used — Request more</button>
        : <span className="badge num" title="AI spend against the monthly cap">AI Quota: {money(metrics.budget.spent_usd)} of {money(metrics.budget.cap_usd)} ({pctUsed}%)</span>
  );
  const onJobs = loc.pathname === '/' || loc.pathname.startsWith('/jobs');
  const links = [
    { to: '/', label: term('nav_1', 'Active Demands'), active: onJobs },
    { to: '/soon/pool', label: term('nav_2', 'Unified Talent Pool'), active: loc.pathname.startsWith('/soon/pool') },
    { to: '/shortlist', label: term('nav_3', 'Shortlists & Guest Links'), active: loc.pathname.startsWith('/shortlist') },
    { to: '/soon/sync', label: term('nav_4', 'ERP Webhooks'), active: loc.pathname.startsWith('/soon/sync') },
  ];
  const where = loc.pathname.startsWith('/core') ? S.sharedCore : loc.pathname.startsWith('/shortlist') ? term('nav_3', 'Shortlists') : term('job_plural', term('nav_1', 'Jobs'));
  const crumb = onJobs && crumbTitle ? `${where} / ${crumbTitle}` : where;
  const sync = term('sync_pill', '');
  return (
    <header className={`topbar ${topnav ? 'topnav' : ''}`}>
      {brand}
      {topnav ? (
        <nav className="topnav-links" aria-label="Main">
          {links.map((l) => <Link key={l.to} to={l.to} aria-current={l.active ? 'page' : undefined} className={l.active ? 'active' : ''}>{l.label}</Link>)}
        </nav>
      ) : (
        <span className="crumbs grow">{crumb}</span>
      )}
      {!topnav && <span className="grow" />}
      {pill}
      {sync && <span className="badge badge-ok" title="Simulated Bench ERP: this demo does not connect to a live system"><i className="dot" /> {sync}</span>}
      <span className="badge" title={cfg.ui.showCoreHcmChrome ? 'Personal details are masked before every AI call' : "Pod leads see only their own pod's requisitions; the database enforces it"}>{term('isolation', cfg.ui.showCoreHcmChrome ? S.vpc : S.isolation)}</span>
      {canInspect && (
        <button className="btn btn-secondary btn-sm" aria-pressed={inspectorOpen} onClick={() => setInspectorOpen(!inspectorOpen)}>{S.inspector}</button>
      )}
      <AvatarMenu />
    </header>
  );
}

function Rail({ collapsed }: { collapsed: boolean }) {
  const { cfg, term, canInspect } = useApp();
  const item = (to: string, ico: string, label: string, end = false) => (
    <NavLink to={to} end={end} className={({ isActive }) => `rail-item ${isActive ? 'active' : ''}`} title={label}>
      <span className="rail-ico">{ico}</span><span className="rail-label">{label}</span>
    </NavLink>
  );
  return (
    <nav className={`rail ${collapsed ? 'collapsed' : ''}`} aria-label="Modules">
      <div className="rail-group">{term('rail_group', cfg.ui.brand.productName)}</div>
      {item('/', 'R', term('job_plural', term('nav_1', 'Jobs')), true)}
      {item('/shortlist', 'S', term('nav_3', 'Shortlists'))}
      {canInspect && item('/core', 'C', S.sharedCore)}
      {cfg.ui.showCoreHcmChrome && (
        <>
          <div className="rail-group">{term('rail_group_hcm', 'Modules')}</div>
          {(cfg.ui.hcmModules ?? []).map((m) => (
            <span key={m} className="rail-item off" title={S.notDemo}><span className="rail-ico">{m[0]}</span><span className="rail-label">{m}</span></span>
          ))}
        </>
      )}
    </nav>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { requestOpen, setRequestOpen, cfg, degraded, isFde, inspectorOpen, setInspectorOpen, health } = useApp();
  const [inspecting, setInspecting] = useState(false);
  const [crumbTitle, setCrumbTitle] = useState<string | null>(null);
  const [wide, setWide] = useState(window.innerWidth >= 1440);
  useEffect(() => {
    const h = () => setWide(window.innerWidth >= 1440);
    window.addEventListener('resize', h);
    return () => window.removeEventListener('resize', h);
  }, []);
  const rail = cfg.ui.shellLayout === 'rail';
  return (
    <Layout.Provider value={setInspecting}>
      <CrumbCtx.Provider value={setCrumbTitle}>
      <div className="app">
        <TopBar crumbTitle={crumbTitle} />
        <DegradedBanner openControls={() => { sessionStorage.setItem(INSPECTOR_TAB_KEY, 'controls'); setInspectorOpen(true); }} openHealth={() => { sessionStorage.setItem(INSPECTOR_TAB_KEY, 'health'); setInspectorOpen(true); }} />
        {!degraded && isFde && health?.fault && <Banner kind="warn"><strong>{S.kill}</strong> — {S.killRest} · fault injected, new CVs fall back to keyword rules</Banner>}
        <div className="app-body">
          {rail && <Rail collapsed={inspecting && !wide} />}
          <main className="main">{children}</main>
        </div>
        {inspectorOpen && <Inspector />}
        {requestOpen && <AllowanceModal onClose={() => setRequestOpen(false)} />}
        <Toasts />
      </div>
      </CrumbCtx.Provider>
    </Layout.Provider>
  );
}

