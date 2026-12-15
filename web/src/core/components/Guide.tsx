import { useEffect, useState, useSyncExternalStore } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { useApp } from '../state';
import { GUIDE, guideSteps, type GuideKey, type GuideStep } from '../strings/guide';
import { Icon } from './Icon';

interface GuideState { done: GuideKey[]; closed: boolean; guestUrl: string | null }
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
export const useGuideState = (): GuideState => useSyncExternalStore(subscribe, read, () => EMPTY);

/** Bottom-right step card: first visit open, closed by x, reopened by the shell's Guide button. */
export function Guide() {
  const { cfg, session, setRole, setInspectorOpen } = useApp();
  const st = useGuideState();
  const steps = guideSteps(cfg.tenant_mode);
  const [first, setFirst] = useState<string | null>(null);
  useEffect(() => {
    if (st.closed || first) return;
    let live = true;
    api.jobs().then((j) => { if (live && j[0]) setFirst(j[0].id); }).catch(() => undefined);
    return () => { live = false; };
  }, [st.closed, first, session.role]);
  if (st.closed) return null;
  const next = steps.find((s) => !st.done.includes(s.key))?.key;
  const toInspector = () => { void (session.role === 'fde' ? Promise.resolve() : setRole('fde')).then(() => setInspectorOpen(true)).catch(() => undefined); };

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
        : <span className="guide-step off" aria-disabled="true">{inner}<span className="tag">{GUIDE.afterSend}</span></span>;
    }
    return <Link className="guide-step" to={first ? s.target.replace('{first}', first) : s.target.includes('{first}') ? '/' : s.target}>{inner}</Link>;
  };
  return (
    <aside className="guide" data-testid="guide" aria-label={GUIDE.open}>
      <header className="guide-head">
        <h2 className="grow">{GUIDE.title(steps.length)}</h2>
        <button type="button" className="btn btn-icon btn-sm" title={GUIDE.dismiss} aria-label={GUIDE.dismiss} onClick={() => write({ closed: true })}><Icon name="x" size={14} /></button>
      </header>
      <ol className="guide-steps">
        {steps.map((s, i) => <li key={s.key} data-step={s.key} className={st.done.includes(s.key) ? 'done' : s.key === next ? 'next' : ''}>{row(s, i)}</li>)}
      </ol>
    </aside>
  );
}
