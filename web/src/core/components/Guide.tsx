import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type RefObject } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { api } from '../api';
import { useApp } from '../state';
import { GUIDE, guideSteps, type GuideKey, type GuideStep } from '../strings/guide';
import { Icon } from './Icon';

/** `first`: the first job id each role saw, kept so the step links have their target from the first paint. */
interface GuideState { done: GuideKey[]; closed: boolean; guestUrl: string | null; first?: Record<string, string> }
const EVT = 'ats-guide';
const EMPTY: GuideState = { done: [], closed: false, guestUrl: null };
let cache: { key: string; raw: string | null; val: GuideState } = { key: '', raw: null, val: EMPTY };

/** One guide per tenant in this browser. The tenant theme is on <html> before any screen renders. */
const storeKey = () => `ats_guide_v2_${document.documentElement.dataset.tenant ?? 'default'}`;
function read(): GuideState {
  const key = storeKey();
  let raw: string | null = null;
  try { raw = localStorage.getItem(key); } catch { /* storage blocked */ }
  if (key === cache.key && raw === cache.raw) return cache.val;
  let val = EMPTY;
  try { if (raw) val = { ...EMPTY, ...(JSON.parse(raw) as Partial<GuideState>) }; } catch { /* bad json */ }
  cache = { key, raw, val };
  return val;
}
function write(patch: Partial<GuideState>): void {
  try { localStorage.setItem(storeKey(), JSON.stringify({ ...read(), ...patch })); } catch { /* storage blocked */ }
  window.dispatchEvent(new Event(EVT));
}
function subscribe(cb: () => void): () => void {
  window.addEventListener(EVT, cb);
  window.addEventListener('storage', cb); // other tabs: the guest page ticks "answer" for the recruiter tab
  return () => { window.removeEventListener(EVT, cb); window.removeEventListener('storage', cb); };
}

/** Screens report a finished step: open (list rendered), evidence (pane opened), send (link created), answer (guest answer saved), newjob (job created), inspector. */
export function guideDone(key: GuideKey): void {
  const s = read();
  if (!s.done.includes(key)) write({ done: [...s.done, key] });
}
/** The send modal stores the newest guest link so step 4 can open it. */
export function setGuideGuestUrl(url: string): void { write({ guestUrl: url }); }
export function getGuideGuestUrl(): string | null { return read().guestUrl; }
export function openGuide(): void { write({ closed: false }); }
export function closeGuide(): void { write({ closed: true }); }
export const useGuideState = (): GuideState => useSyncExternalStore(subscribe, read, () => EMPTY);

/** Width under which the open guide folds to its top-bar pill instead of taking a column. */
export const GUIDE_COLUMN_MIN = 1280;
/** Anything that already takes the right side or the whole screen: the evidence slide-over, drawers, modals. */
const OVERLAY = '.slide, .pane-inspector, .drawer-v2, .drawer, .scrim, [role="dialog"], [data-testid="evidence"]';

function useMinWidth(px: number): boolean {
  const q = `(min-width: ${px}px)`;
  const [ok, setOk] = useState(() => typeof window.matchMedia !== 'function' || window.matchMedia(q).matches);
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return;
    const m = window.matchMedia(q);
    const h = () => setOk(m.matches);
    h();
    m.addEventListener?.('change', h);
    return () => m.removeEventListener?.('change', h);
  }, [q]);
  return ok;
}
/** True while a slide-over, drawer or modal is in the DOM (any screen's, kit or legacy). */
function useOverlayOpen(enabled: boolean): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => {
    if (!enabled) return;
    let raf = 0;
    const check = () => { raf = 0; setOn(!!document.querySelector(OVERLAY)); };
    check();
    const mo = new MutationObserver(() => { if (!raf) raf = requestAnimationFrame(check); });
    mo.observe(document.body, { childList: true, subtree: true });
    return () => { mo.disconnect(); if (raf) cancelAnimationFrame(raf); };
  }, [enabled]);
  return on;
}

export type GuideMode = 'closed' | 'column' | 'pill';
/** closed: the top-bar button only. column: Home only, the card takes its own right column. pill: every other route, a narrow screen or an open overlay. */
export function useGuideMode(enabled = true): GuideMode {
  const st = useGuideState();
  const { pathname } = useLocation();
  const wide = useMinWidth(GUIDE_COLUMN_MIN);
  const overlay = useOverlayOpen(enabled);
  return !enabled || st.closed ? 'closed' : pathname === '/' && wide && !overlay ? 'column' : 'pill';
}

const POP_W = 280;
/** Drop the card under the pill, then lower it past any visible primary button it would cover. */
function usePopPosition(open: boolean, anchor: RefObject<HTMLElement>, pop: RefObject<HTMLElement>) {
  const [pos, setPos] = useState<{ top: number; right: number } | null>(null);
  useLayoutEffect(() => {
    if (!open || !anchor.current) { setPos(null); return; }
    const place = () => {
      const a = anchor.current?.getBoundingClientRect();
      if (!a) return;
      const right = Math.max(8, window.innerWidth - a.right);
      const left = window.innerWidth - right - POP_W;
      const h = pop.current?.offsetHeight ?? 260;
      let top = a.bottom + 6;
      const prim = [...document.querySelectorAll<HTMLElement>('[data-primary], [data-testid="primary-action"]')]
        .filter((e) => !e.closest('.guide-pop') && e.offsetParent !== null)
        .map((e) => e.getBoundingClientRect()).sort((x, y) => x.top - y.top);
      for (const r of prim) if (r.right > left && r.left < left + POP_W && r.bottom > top && r.top < top + h) top = r.bottom + 8;
      setPos({ top, right });
    };
    place();
    window.addEventListener('resize', place);
    return () => window.removeEventListener('resize', place);
  }, [open, anchor, pop]);
  return pos;
}

/** The top-bar control. Closed or column: `Guide`. Pill: `Guide · 2 of 6`, which drops the card down under it. */
export function GuideButton({ mode }: { mode: GuideMode }) {
  const { cfg } = useApp();
  const st = useGuideState();
  const { pathname, search } = useLocation();
  const [peek, setPeek] = useState(false);
  const anchor = useRef<HTMLButtonElement>(null);
  const pop = useRef<HTMLDivElement>(null);
  const pos = usePopPosition(peek, anchor, pop);
  useEffect(() => { setPeek(false); }, [pathname, search, mode]);
  useEffect(() => {
    if (!peek) return;
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') setPeek(false); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [peek]);
  const steps = guideSteps(cfg.tenant_mode);
  const done = steps.filter((s) => st.done.includes(s.key)).length;
  if (mode !== 'pill') {
    return (
      <button type="button" className="btn btn-ghost btn-sm guide-btn" data-testid="guide-toggle" title={GUIDE.open} aria-pressed={mode === 'column'} onClick={mode === 'column' ? closeGuide : openGuide}>
        <Icon name="help" size={14} /><span className="guide-label">{GUIDE.open}</span>
      </button>
    );
  }
  return (
    <div className="menu-wrap" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setPeek(false); }}>
      <button type="button" ref={anchor} className="btn btn-ghost btn-sm guide-btn guide-pill" data-testid="guide-toggle" title={GUIDE.open} aria-expanded={peek} onClick={() => setPeek(!peek)}>
        <Icon name="help" size={14} /><span className="guide-label num">{GUIDE.pill(done, steps.length)}</span>
      </button>
      {peek && <div ref={pop} className="guide-pop" style={pos ? { top: pos.top, right: pos.right } : { visibility: 'hidden' }}><Guide /></div>}
    </div>
  );
}

const checked = new Set<string>();

/** The step card. The shell places it: its own right column, or dropped down from the pill. */
export function Guide() {
  const { cfg, session, setRole, setInspectorOpen } = useApp();
  const st = useGuideState();
  const steps = guideSteps(cfg.tenant_mode);
  const first = st.first?.[session.role] ?? null;
  useEffect(() => {
    if (st.closed || checked.has(session.role)) return;
    checked.add(session.role); // once per page load and role: the kept id is used meanwhile, the jobs list only confirms it
    api.jobs().then((j) => { if (j[0] && j[0].id !== read().first?.[session.role]) write({ first: { ...read().first, [session.role]: j[0].id } }); })
      .catch(() => checked.delete(session.role));
  }, [st.closed, session.role]);
  if (st.closed) return null;
  const next = steps.find((s) => !st.done.includes(s.key))?.key;
  const toInspector = () => { void (session.role === 'fde' ? Promise.resolve() : setRole('fde')).then(() => setInspectorOpen(true)).catch(() => undefined); };
  const sibling = cfg.ui?.sibling;

  const row = (s: GuideStep, i: number) => {
    const ok = st.done.includes(s.key);
    const inner = (
      <>
        <span className="guide-n num" aria-hidden="true">{ok ? <Icon name="check" size={12} /> : i + 1}</span>
        <span className="grow">{s.title}</span>
        {ok && <span className="sr">done</span>}
      </>
    );
    if (s.target === 'inspector') return <button type="button" className="guide-step" onClick={toInspector}>{inner}</button>;
    if (s.target === 'guest') {
      return st.guestUrl
        ? <a className="guide-step" href={st.guestUrl} target="_blank" rel="noreferrer">{inner}<Icon name="external" size={14} /></a>
        : <span className="guide-step off" aria-disabled="true" title={GUIDE.afterSend}>{inner}<Icon name="lock" size={12} /></span>;
    }
    return <Link className="guide-step" to={first ? s.target.replace('{first}', first) : s.target.includes('{first}') ? '/' : s.target}>{inner}</Link>;
  };
  return (
    <aside className="guide" data-testid="guide" aria-label={GUIDE.open}>
      <header className="guide-head">
        <h2 className="grow">{GUIDE.title(steps.length)}</h2>
        <button type="button" className="btn btn-icon btn-sm" title={GUIDE.dismiss} aria-label={GUIDE.dismiss} onClick={closeGuide}><Icon name="x" size={14} /></button>
      </header>
      <ol className="guide-steps">
        {steps.map((s, i) => <li key={s.key} data-step={s.key} className={st.done.includes(s.key) ? 'done' : s.key === next ? 'next' : ''}>{row(s, i)}</li>)}
      </ol>
      {sibling?.url && sibling.name && (
        <a className="guide-other" href={sibling.url} data-testid="guide-sibling"><Icon name="external" size={14} /><span className="grow">{GUIDE.other(sibling.name)}</span></a>
      )}
    </aside>
  );
}
