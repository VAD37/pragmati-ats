import { Fragment, useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { poll } from '../poll';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { Wordmark } from '../tenantSlot';
import { useApp } from '../state';
import { api } from '../api';
import { money } from '../util';
import { Banner } from './legacy';
import { Toasts } from './overlays';
import { Icon, type IconName } from './Icon';
import { Guide, GuideButton, guideDone, useGuideMode, type GuideMode } from './Guide';
import { ShellContext, type ShellHead } from './shellCtx';
import { AllowanceModal, DegradedBanner } from './DegradedBanner';
import { DS, S, roleLabel, setLang } from '../strings';
import { Inspector } from '../screens/Inspector';

export { useRailCollapse } from './shellCtx';
const noop = (_t: string | null) => undefined;
/** Pre-v2: the page title now lives in PageHead and reaches the breadcrumb from there. Kept so old screens compile. */
export const useCrumbTitle = () => noop;
export const INSPECTOR_TAB_KEY = 'ats_inspector_tab';
/** Inspector demo faults the shell reacts to (contract J): the payroll lock banner (rail shell, HCM) and the ERP maintenance pill (top-nav shell). */
export const FAULT_PAYROLL_LOCK = 'payroll_lock';
export const FAULT_ERP_LOCK = 'erp_lock';

/** The demo shows two views. Any other role the server lists stays reachable only if it is the current one. */
const DEMO_ROLES = ['recruiter', 'fde'];
const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const MODULE_ICON: IconName[] = ['users', 'file', 'clock', 'refresh'];

/** Avatar + "Viewing as" menu: the demo's persona switch. A plain menu; no login, no code, no toast. */
function RoleMenu() {
  const { session, setRole, cfg, isFde } = useApp();
  const all = session.roles.length ? session.roles : cfg.roles;
  // contract S1: on a tenant with pods the pod lead is a third view (no password); the pod control picks the pod led
  const roles = all.filter((r) => DEMO_ROLES.includes(r) || r === session.role || (session.pod_roles ?? []).includes(r));
  const rl = (r: string, short = false) => (r === 'fde' ? (short ? S.roleFdeShort : S.roleFde) : r === 'recruiter' ? S.roleRecruiter : cfg.role_labels?.[r] ?? roleLabel(r));
  const [open, setOpen] = useState(false);
  if (session.pilot) return <span className="tag" title={`${S.viewingAs}: ${rl(session.role)}`}>{rl(session.role, true)}</span>;
  return (
    <div className="menu-wrap" data-testid="role-switch" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setOpen(false); }}>
      <button type="button" className="btn btn-ghost btn-sm role-btn" aria-haspopup="menu" aria-expanded={open} title={`${S.viewingAs}: ${rl(session.role)}`} onClick={() => setOpen(!open)}>
        <span className="avatar" aria-hidden="true">{rl(session.role, true)[0]}</span>
        <span className="role-now">{rl(session.role, true)}</span>
        <Icon name="chevron-down" size={14} />
      </button>
      {open && (
        <div className="menu" role="menu" aria-label={S.viewingAs}>
          <div className="menu-title">{S.viewingAs}</div>
          {roles.map((r) => (
            <button key={r} type="button" role="menuitemradio" aria-checked={r === session.role} data-role={r} className="menu-item" onClick={() => { setOpen(false); void setRole(r).catch(() => undefined); }}>
              <span className="grow">{rl(r)}</span>{r === session.role && <Icon name="check" />}
            </button>
          ))}
          {isFde && cfg.ui.showSharedCoreNav && cfg.ui.shellLayout === 'topnav' && <Link to="/core" role="menuitem" className="menu-item" onClick={() => setOpen(false)}><Icon name="layers" /><span className="grow">{S.sharedCore}</span></Link>}
        </div>
      )}
    </div>
  );
}

function LangToggle() {
  const { lang } = useApp();
  return (
    <div className="lang" role="radiogroup" aria-label={S.language} data-testid="lang">
      {(['en', 'vi'] as const).map((l) => <button key={l} type="button" role="radio" aria-checked={lang === l} onClick={() => setLang(l)}>{l.toUpperCase()}</button>)}
    </div>
  );
}

/** Top-nav shell (SIL 3.1, contract S1): the pod control, "{pod} · Isolated RLS". A pod lead picks the pod led (the server scopes);
 *  a recruiter or FDE picks a pod to filter Home and Shortlists by, or `All pods`. Only where the tenant has pods. */
function PodSwitch() {
  const { session, setRole, isFde, podFilter, setPodFilter } = useApp();
  const pods = (session.pod_roles ?? []).length ? session.pods ?? [] : [];
  const lead = (session.pod_roles ?? []).includes(session.role);
  const name = (n: string) => (isFde ? `${n} · ${DS.isolatedRls}` : n); // the DS literal is for the engineer view only
  if (session.pilot) {
    const pod = session.pods?.find((p) => p.id === session.pod);
    return <span className="pod" data-ds="pod-switcher">{pod?.name ?? session.pod ?? S.allPods}</span>;
  }
  if (!pods.length) return <span className="pod" data-ds="pod-switcher">{S.allPods}</span>;
  const pick = (v: string) => (lead ? void setRole(session.role, v).catch(() => undefined) : setPodFilter(v || null));
  return (
    <select className="select select-sm pod" aria-label={S.pod} data-testid="pod-switch" data-ds="pod-switcher" value={lead ? session.pod ?? '' : podFilter ?? ''} onChange={(e) => pick(e.target.value)}>
      {!lead && <option value="">{S.allPods}</option>}
      {pods.map((p) => <option key={p.id} value={p.id}>{name(p.name)}</option>)}
    </select>
  );
}

/** Right side of the top bar, in DS order (DS 3.1, SIL 3.1). Every DS literal carries data-ds and shows once. */
function Tools({ rail, guide }: { rail: boolean; guide: GuideMode }) {
  const { cfg, session, isFde, metrics, health, inspectorOpen, setInspectorOpen } = useApp();
  const b = metrics?.budget;
  const used = b && b.cap_usd > 0 ? Math.round((b.spent_usd / b.cap_usd) * 100) : 0;
  const erpLocked = health?.fault === FAULT_ERP_LOCK;
  return (
    <>
      {rail && cfg.ui.showRecruiterFinOpsPopups && isFde && b && b.cap_usd > 0 && (used >= 80
        ? <span className="flag flag-warn num" data-ds="quota">{DS.quotaWarn(used)}</span>
        : <span className="tag num" data-ds="quota">{S.quota(money(b.spent_usd), money(b.cap_usd), used)}</span>)}
      {rail
        ? isFde && <span className="tag" data-ds="security" title={DS.securityLiteral}><Icon name="shield" size={12} />{DS.securityChip}</span>
        : <>
            {cfg.adapters.includes('bench_erp') && (erpLocked
              ? <span className="flag flag-warn num" data-ds="erp-sync" title={`${DS.erpLocked} · ${S.demoData}`}><span className="wide-only">{DS.erpLocked}</span><span className="tight-only">{DS.erpLockedShort}</span></span>
              : <span className="tag num" title={`${DS.erpPill} · ${S.demoData}`}><i className="dot" />{S.benchErp}</span>)}
            {isFde && <span className="tag" data-ds="isolation" title={DS.isolation}><Icon name="lock" size={12} /><span className="wide-only">{DS.isolation}</span></span>}
          </>}
      <LangToggle />
      {!session.pilot && <GuideButton mode={guide} />}
      <RoleMenu />
      {session.pilot && isFde && cfg.ui.showSharedCoreNav && !rail && <Link to="/core" className="btn btn-ghost btn-sm" title={S.sharedCore}><Icon name="layers" size={14} /><span className="tool-label">{S.sharedCore}</span></Link>}
      {isFde && <button type="button" className="btn btn-ghost btn-sm" data-testid="inspector-open" title={S.navInspector} aria-pressed={inspectorOpen} onClick={() => setInspectorOpen(!inspectorOpen)}><Icon name="activity" size={14} /><span className="tool-label">{S.navInspector}</span></button>}
    </>
  );
}

function Brand({ compact }: { compact?: boolean }) {
  const { cfg } = useApp();
  const name = cfg.ui.brand.productName;
  return (
    <Link to="/" className="brand" title={name}>
      <span className="brand-mark" aria-hidden="true">{name[0]}</span>
      {!compact && <span className="brand-name"><Wordmark id={cfg.ui.brand.wordmark} name={name} /></span>}
    </Link>
  );
}

interface NavEntry { to: string; icon: IconName; label: string; on: boolean; soon?: boolean; count?: number }

/** Contract K9: guest answers the recruiter has not seen yet. Total from GET /api/jobs (`answered`); seen = total at the last visit to /shortlist. */
function useUnreadAnswers(): number {
  const { pathname } = useLocation();
  const { session } = useApp();
  const [total, setTotal] = useState(0);
  const [waiting, setWaiting] = useState<number | null>(null);
  const [seen, setSeen] = useState(() => Number(localStorage.getItem('ats_answers_seen') ?? 0));
  useEffect(() => {
    let live = true;
    // the real API counts sent shortlists still waiting on someone: that is the badge, no 'seen' arithmetic
    const tick = () => api.jobs().then((j) => { if (!live) return; setTotal(j.reduce((n, x) => n + (x.answered ?? 0), 0)); setWaiting(j.some((x) => x.waiting_shortlists != null) ? j.reduce((n, x) => n + (x.waiting_shortlists ?? 0), 0) : null); }).catch(() => undefined);
    const stop = poll(tick, 20_000);
    return () => { live = false; stop(); };
  }, [session.role, pathname]);
  useEffect(() => {
    if (pathname.startsWith('/shortlist') && total !== seen) { localStorage.setItem('ats_answers_seen', String(total)); setSeen(total); }
  }, [pathname, total, seen]);
  return waiting ?? Math.max(0, total - seen);
}
/** Every item the specs name (contract I4). Unbuilt ones open /soon/:key. */
function useNav(unread = 0): { main: NavEntry[]; modules: NavEntry[] } {
  const { cfg, isFde, term } = useApp();
  const { pathname } = useLocation();
  const at = (p: string) => pathname.startsWith(p);
  const jobs: NavEntry = { to: '/', icon: 'briefcase', label: term('job_plural', term('nav_1', S.navJobs)), on: pathname === '/' || at('/jobs') };
  const links: NavEntry = { to: '/shortlist', icon: 'send', label: term('nav_3', S.navLinks), on: at('/shortlist'), count: unread };
  const core: NavEntry[] = isFde && cfg.ui.showSharedCoreNav ? [{ to: '/core', icon: 'layers', label: S.sharedCore, on: at('/core') }] : [];
  const handoffs: NavEntry = { to: '/handoffs', icon: 'refresh', label: term('nav_4', S.navSync), on: at('/handoffs') }; // contract U: payroll or ERP hand-offs, one screen
  if (cfg.ui.shellLayout === 'topnav') {
    return { main: [jobs, { to: '/pool', icon: 'users', label: term('nav_2', S.navPool), on: at('/pool') }, links, handoffs], modules: [] }; // Shared core sits in the role menu here: the 56px bar holds the four SIL links
  }
  const modules = cfg.ui.showCoreHcmChrome ? (cfg.ui.hcmModules ?? DS.modules).map((m, i) => ({ to: `/soon/${slug(m)}`, icon: MODULE_ICON[i % MODULE_ICON.length], label: m, on: at(`/soon/${slug(m)}`), soon: true })) : [];
  return { main: [jobs, links, handoffs, ...core], modules };
}
/** Title for /soon/:key: the nav item's own name. */
export function useSoonTitle(key: string): string {
  const nav = useNav();
  return [...nav.main, ...nav.modules].find((n) => n.to === `/soon/${key}`)?.label ?? key;
}
function NavItems({ items, cls }: { items: NavEntry[]; cls: string }) {
  return <>{items.map((n) => (
    <NavLink key={n.to} to={n.to} data-tip={n.label} title={cls === 'topnav-item' ? n.label : undefined} aria-current={n.on ? 'page' : undefined} className={`${cls} ${n.on ? 'active' : ''} ${n.soon ? 'soon' : ''}`}>
      <Icon name={n.icon} /><span className="nav-label">{n.label}</span>
      {!!n.count && <span className="count-chip num" data-testid="answers-count" title={S.newAnswers(n.count)} aria-label={S.newAnswers(n.count)}>{n.count}</span>}
    </NavLink>
  ))}</>;
}

function Rail({ collapsed, toggle }: { collapsed: boolean; toggle: () => void }) {
  const nav = useNav(useUnreadAnswers());
  const { term } = useApp();
  const footer = term('footer', '');
  return (
    <nav className={`rail ${collapsed ? 'collapsed' : ''}`} aria-label="Main" data-testid="shell-nav">
      <div className="rail-brand"><Brand compact={collapsed} /></div>
      <div className="rail-nav">
        <div className="rail-group">{S.railGroup}</div>
        <NavItems items={nav.main} cls="rail-item" />
        {nav.modules.length > 0 && <div className="rail-sep" />}
        <NavItems items={nav.modules} cls="rail-item" />
      </div>
      <div className="rail-foot">
        {footer && !collapsed && <div className="rail-brandline" data-ds="footer-brand">{footer}</div>}
        <button type="button" className="rail-item rail-toggle" data-tip={collapsed ? S.expandRail : S.collapseRail} aria-label={collapsed ? S.expandRail : S.collapseRail} onClick={toggle}>
          <Icon name="panel" /><span className="nav-label">{S.collapseRail}</span>
        </button>
      </div>
    </nav>
  );
}

/** Rail shell (DS 3.1): "TalentFlow ATS / {jobs} / {job title}" in the top bar. */
function Breadcrumb({ head }: { head: ShellHead | null }) {
  const { term } = useApp();
  return (
    <nav className="crumb grow" aria-label="Breadcrumb">
      <span>{term('crumb_root', S.crumbRoot)}</span>
      {(head?.crumb ?? []).map((c) => <Link key={c.to} to={c.to}>{c.label}</Link>)}
      {head?.title && <span aria-current="page">{head.title}</span>}
    </nav>
  );
}

function TopLinks() {
  const nav = useNav(useUnreadAnswers());
  return <nav className="topnav-links" aria-label="Main"><NavItems items={nav.main} cls="topnav-item" /></nav>;
}

export function Shell({ children }: { children: ReactNode }) {
  const { requestOpen, setRequestOpen, cfg, degraded, isFde, inspectorOpen, setInspectorOpen, health, term, session } = useApp();
  // a pod lead's data scope is the server's: a new pod (or becoming pod lead) remounts the page so it reloads (contract S1)
  const scope = (session.pod_roles ?? []).includes(session.role) ? `pod:${session.pod ?? ''}` : 'all';
  const [inspecting, setInspecting] = useState(false);
  const [head, setHead] = useState<ShellHead | null>(null);
  const [userCollapsed, setUserCollapsed] = useState<boolean | null>(null);
  const [wide, setWide] = useState(window.innerWidth >= 1440);
  useEffect(() => {
    const h = () => setWide(window.innerWidth >= 1440);
    window.addEventListener('resize', h);
    return () => window.removeEventListener('resize', h);
  }, []);
  useEffect(() => { if (inspectorOpen && !session.pilot) guideDone('inspector'); }, [inspectorOpen, session.pilot]);
  const collapseRail = useCallback((v: boolean) => setInspecting(v), []);
  const ctx = useMemo(() => ({ setHead, collapseRail }), [collapseRail]);
  const rail = cfg.ui.shellLayout === 'rail';
  const collapsed = userCollapsed ?? (inspecting && !wide);
  const guide = useGuideMode(!session.pilot);
  const footer = term('footer', '');
  // Everything the gate counts as page body sits in <main>; the rest carries data-testid="shell-nav" (contract M) and is the same element on both tenants.
  return (
    <ShellContext.Provider value={ctx}>
      <div className={`app ${rail ? 'app-rail' : 'app-topnav'}`}>
        {rail && <Rail collapsed={collapsed} toggle={() => setUserCollapsed(!collapsed)} />}
        <div className="app-col">
          {rail ? (
            <header className="topbar" data-testid="shell-nav"><Breadcrumb head={head} /><Tools rail guide={guide} /></header>
          ) : (
            <header className="topbar topnav" data-testid="shell-nav">
              <Brand />
              <PodSwitch />
              <TopLinks />
              <span className="grow" />
              <Tools rail={false} guide={guide} />
            </header>
          )}
          <div className="shell-banners" data-testid="shell-nav">
            <DegradedBanner openControls={() => { sessionStorage.setItem(INSPECTOR_TAB_KEY, 'controls'); setInspectorOpen(true); }} openHealth={() => { sessionStorage.setItem(INSPECTOR_TAB_KEY, 'health'); setInspectorOpen(true); }} />
            {rail && cfg.ui.showCoreHcmChrome && health?.fault === FAULT_PAYROLL_LOCK && <Banner kind="lock"><span data-ds="payroll-lock">{DS.payrollLock}</span><span className="banner-note">{DS.payrollLockLink}</span></Banner>}
            {!degraded && isFde && health?.fault && health.fault !== FAULT_PAYROLL_LOCK && health.fault !== FAULT_ERP_LOCK && <Banner kind="warn"><strong>{S.kill}</strong> — {S.killRest}</Banner>}
          </div>
          <div className={`app-body ${guide === 'column' ? 'with-guide' : ''}`}>
            <div className="app-main">
              <main className="main">
                <Fragment key={scope}>{children}</Fragment>
                {footer && <footer className="app-foot" data-testid="shell-nav" data-ds="footer-brand">{footer}</footer>}
              </main>
            </div>
            {guide === 'column' && <div className="guide-col" data-testid="shell-nav"><Guide /></div>}
          </div>
        </div>
        {inspectorOpen && <Inspector />}
        {requestOpen && !session.pilot && <AllowanceModal onClose={() => setRequestOpen(false)} />}
        <div className="dock" data-testid="shell-nav"><Toasts /></div>
      </div>
    </ShellContext.Provider>
  );
}
