// Language store for the EN | VI toggle (DS 3.1). Tiny on purpose: one value, localStorage, a window event.
import { useSyncExternalStore } from 'react';

export type Lang = 'en' | 'vi';
const KEY = 'ats_lang';
const EVT = 'ats-lang';
let current: Lang = (() => { try { return localStorage.getItem(KEY) === 'vi' ? 'vi' : 'en'; } catch { return 'en'; } })();

export const getLang = (): Lang => current;
export function setLang(l: Lang): void {
  if (l === current) return;
  current = l;
  try { localStorage.setItem(KEY, l); } catch { /* storage blocked */ }
  document.documentElement.lang = l;
  window.dispatchEvent(new Event(EVT));
}
const subscribe = (cb: () => void) => { window.addEventListener(EVT, cb); return () => window.removeEventListener(EVT, cb); };
/** Re-renders the caller when the language changes. App calls it once, so every screen re-renders. */
export const useLang = (): Lang => useSyncExternalStore(subscribe, getLang, () => 'en');

/** A read-through view of the current language's table: S.key always answers in the language chosen now. */
export function byLang<T extends object>(en: T, vi: T): T {
  return new Proxy(en, { get: (t, k) => Reflect.get(current === 'vi' ? vi : t, k) });
}
