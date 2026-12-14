// Node 26 ships a partial localStorage global; use a plain in-memory one so tests are stable.
const store = new Map<string, string>();
const mem: Storage = {
  get length() { return store.size; },
  clear: () => store.clear(),
  getItem: (k) => store.get(k) ?? null,
  key: (i) => [...store.keys()][i] ?? null,
  removeItem: (k) => { store.delete(k); },
  setItem: (k, v) => { store.set(k, String(v)); },
};
Object.defineProperty(globalThis, 'localStorage', { value: mem, configurable: true });
Object.defineProperty(window, 'localStorage', { value: mem, configurable: true });
