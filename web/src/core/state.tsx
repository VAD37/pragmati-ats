import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { api, fire } from './api';
import type { Health, Metrics, Session, TenantConfig } from './types';

export interface Toast { id: number; msg: string; kind: 'ok' | 'err' }
export interface Ctx {
  cfg: TenantConfig;
  session: Session;
  health: Health | null;
  aiOff: boolean;
  budgetHeld: boolean;
  metrics: Metrics | null;
  inspectorOpen: boolean;
  setInspectorOpen: (v: boolean) => void;
  setRole: (r: string) => Promise<void>;
  setAiOn: (v: boolean) => void;
  toast: (msg: string, kind?: 'ok' | 'err') => void;
  toasts: Toast[];
  dismissToast: (id: number) => void;
  term: (key: string, fallback: string) => string;
  isFde: boolean;
  canInspect: boolean;
  showCost: boolean;
}
const C = createContext<Ctx | null>(null);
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
  const [toasts, setToasts] = useState<Toast[]>([]);
  const seq = useRef(0);

  const dismissToast = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const toast = useCallback((msg: string, kind: 'ok' | 'err' = 'ok') => {
    const id = ++seq.current;
    setToasts((t) => [...t.filter((x) => x.kind !== 'ok' || kind !== 'ok').slice(-2), { id, msg, kind }]); // one status line: a new ok toast replaces the old one
    if (kind === 'ok') setTimeout(() => dismissToast(id), 5000);
  }, [dismissToast]);

  const refresh = useRef<() => void>(() => undefined);
  useEffect(() => {
    let live = true;
    const tick = () => {
      api.health().then((h) => { if (live) { setHealth(h); setAiOverride(null); } }).catch(() => undefined);
      if (!location.pathname.startsWith('/g/')) api.metrics().then((m) => live && setMetrics(m)).catch(() => undefined); // guests never call staff endpoints
    };
    refresh.current = tick;
    tick();
    const t = setInterval(tick, 4000);
    return () => { live = false; clearInterval(t); };
  }, [session.role]);

  const setRole = useCallback(async (role: string) => {
    const r = await api.setRole(role);
    setSession(r);
  }, []);
  const setInspectorOpen = useCallback((v: boolean) => { setIO(v); fire('inspector.toggled', { open: v }); }, []);

  const value = useMemo<Ctx>(() => {
    const healthOff = health ? health.ai_mode === 'off' || health.ai_on === false : false;
    const aiOff = aiOverride !== null ? !aiOverride : healthOff;
    const role = session.role;
    return {
      cfg, session, health, aiOff, metrics,
      budgetHeld: !!metrics && metrics.budget.cap_usd > 0 && metrics.budget.spent_usd >= metrics.budget.cap_usd,
      inspectorOpen, setInspectorOpen, setRole, setAiOn: (v) => { setAiOverride(v); setTimeout(() => refresh.current(), 300); }, toast, toasts, dismissToast,
      term: (k, f) => cfg.ui.terminology[k] ?? f,
      isFde: role === 'fde',
      canInspect: role === 'fde' || role === 'admin',
      showCost: cfg.ui.showRecruiterFinOpsPopups || (cfg.permissions.show_cost ?? []).includes(role),
    };
  }, [cfg, session, health, aiOverride, metrics, inspectorOpen, setInspectorOpen, setRole, toast, toasts, dismissToast]);

  return <C.Provider value={value}>{children}</C.Provider>;
}
