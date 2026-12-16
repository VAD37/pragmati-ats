import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { poll } from './poll';
import { api, fire } from './api';
import type { Allowance, Degraded, Health, Metrics, Session, TenantConfig } from './types';
import { useLang, type Lang } from './strings/lang';
import { TERMS_VI } from './strings/terms';

export interface Toast { id: number; msg: string; kind: 'ok' | 'err' }
/** What the ranked list tells the shell: keyword rows left on this job, and how to re-score them. */
export interface KwInfo { jobId: string; count: number; rescore: () => Promise<void> }
export type Persona = 'recruiter' | 'admin' | 'fde';
export interface Ctx {
  degraded: Degraded | null;
  allowance: Allowance | null;
  persona: Persona;
  kw: KwInfo | null;
  setKw: (k: KwInfo | null) => void;
  refreshAllowance: () => void;
  requestOpen: boolean;
  setRequestOpen: (v: boolean) => void;

  cfg: TenantConfig;
  session: Session;
  health: Health | null;
  aiOff: boolean;
  budgetHeld: boolean;
  metrics: Metrics | null;
  inspectorOpen: boolean;
  setInspectorOpen: (v: boolean) => void;
  setRole: (r: string, pod?: string) => Promise<void>;
  /** Contract S1: the pod a recruiter or FDE filters Home and Shortlists by (null: all pods). A pod lead's pod is `session.pod` (the server scopes). */
  podFilter: string | null;
  setPodFilter: (pod: string | null) => void;
  setAiOn: (v: boolean) => void;
  toast: (msg: string, kind?: 'ok' | 'err') => void;
  toasts: Toast[];
  dismissToast: (id: number) => void;
  /** Current UI language. Being in the context value, a switch re-renders every screen. */
  lang: Lang;
  term: (key: string, fallback: string) => string;
  isFde: boolean;
  canInspect: boolean;
}
const C = createContext<Ctx | null>(null);
export const POD_KEY = 'ats_pod_filter';
export const useApp = (): Ctx => {
  const c = useContext(C);
  if (!c) throw new Error('AppProvider missing');
  return c;
};

export function AppProvider({ cfg, session: s0, children }: { cfg: TenantConfig; session: Session; children: ReactNode }) {
  const [session, setSession] = useState(s0);
  const [health, setHealth] = useState<Health | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [aiOverride, setAiOverride] = useState<boolean | null>(null);
  const [inspectorOpen, setIO] = useState(false);
  const [allowance, setAllowance] = useState<Allowance | null>(null);
  const [kw, setKw] = useState<KwInfo | null>(null);
  const [requestOpen, setRequestOpen] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const seq = useRef(0);
  const lang = useLang();
  const [podPick, setPodPick] = useState<string | null>(() => { try { return localStorage.getItem(POD_KEY); } catch { return null; } });
  const setPodFilter = useCallback((p: string | null) => {
    setPodPick(p);
    try { if (p) localStorage.setItem(POD_KEY, p); else localStorage.removeItem(POD_KEY); } catch { /* storage blocked */ }
  }, []);

  const dismissToast = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const toast = useCallback((msg: string, kind: 'ok' | 'err' = 'ok') => {
    const id = ++seq.current;
    setToasts((t) => [...t.filter((x) => x.kind !== 'ok' || kind !== 'ok').slice(-2), { id, msg, kind }]); // one status line: a new ok toast replaces the old one
    if (kind === 'ok') setTimeout(() => dismissToast(id), 5000);
  }, [dismissToast]);

  const refresh = useRef<() => void>(() => undefined);
  useEffect(() => {
    if (session.pilot && session.role === 'guest') return;
    let live = true;
    const tick = () => Promise.all([
      api.health().then((h) => { if (live) { setHealth(h); setAiOverride(null); } }).catch(() => undefined),
      !location.pathname.startsWith('/g/') && (session.role === 'admin' || session.role === 'fde') ? api.allowance().then((a) => live && setAllowance(a)).catch(() => undefined) : null,
      !location.pathname.startsWith('/g/') ? api.metrics().then((m) => live && setMetrics(m)).catch(() => undefined) : null, // guests never call staff endpoints
    ]);
    refresh.current = () => void tick();
    const stop = poll(tick, 10_000);
    return () => { live = false; stop(); };
  }, [session.pilot, session.role]);

  const refreshAllowance = useCallback(() => { api.allowance().then(setAllowance).catch(() => undefined); }, []);
  const setRole = useCallback(async (role: string, pod?: string) => {
    if (s0.pilot) return;
    const r = await api.setRole(role, pod);
    setSession(r);
  }, [s0.pilot]);
  const setInspectorOpen = useCallback((v: boolean) => { setIO(v); fire('inspector.toggled', { open: v }); }, []);

  const value = useMemo<Ctx>(() => {
    const healthOff = health ? health.ai_mode === 'off' || health.ai_on === false || health.degraded?.cause === 'kill_switch' : false;
    const aiOff = aiOverride !== null ? !aiOverride : healthOff;
    const role = session.role;
    const podScoped = (session.pod_roles ?? []).includes(role);
    const podFilter = !session.pilot && !podScoped && podPick && (session.pods ?? []).some((p) => p.id === podPick) ? podPick : null;
    const persona: Persona = role === 'fde' ? 'fde' : role === 'admin' ? 'admin' : 'recruiter';
    return {
      degraded: health?.degraded ?? (aiOff ? { cause: 'kill_switch' as const, since: '', ticket: null } : null), allowance: role === 'admin' || role === 'fde' ? allowance : null, persona, kw, setKw, refreshAllowance, requestOpen, setRequestOpen,
      cfg, session, health, aiOff, metrics,
      budgetHeld: !!metrics && metrics.budget.cap_usd > 0 && metrics.budget.spent_usd >= metrics.budget.cap_usd,
      podFilter, setPodFilter,
      inspectorOpen, setInspectorOpen, setRole, setAiOn: (v) => { setAiOverride(v); setTimeout(() => refresh.current(), 300); }, toast, toasts, dismissToast,
      lang,
      term: (k, f) => (lang === 'vi' ? TERMS_VI[cfg.tenant_mode]?.[k] : undefined) ?? cfg.ui.terminology[k] ?? f,
      isFde: role === 'fde',
      canInspect: role === 'fde' || role === 'admin' || role === 'viewer',
    };
  }, [lang, cfg, session, health, aiOverride, metrics, allowance, kw, requestOpen, refreshAllowance, inspectorOpen, setInspectorOpen, setRole, toast, toasts, dismissToast, podPick, setPodFilter]);

  return <C.Provider value={value}>{children}</C.Provider>;
}
