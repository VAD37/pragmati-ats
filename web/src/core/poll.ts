/**
 * Repeat `fn` every `ms`, but never start a round while the last one is still running, wait longer when the server is
 * slow (4x the last round), and do nothing while the tab is hidden. A plain setInterval kept asking a slow server for
 * more than it could answer and took the live demo down (15 Dec 2026).
 * Returns the stop function. `fn` should return its promise; a plain function counts as done at once.
 */
export function poll(fn: () => unknown, ms: number): () => void {
  let live = true;
  let busy = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const round = async () => {
    if (!live || busy) return;
    busy = true;
    const t0 = Date.now();
    try { if (!document.hidden) await fn(); } catch { /* the next round tries again */ }
    busy = false;
    if (live) timer = setTimeout(round, Math.max(ms, (Date.now() - t0) * 4));
  };
  const wake = () => { if (live && !document.hidden && !busy) { clearTimeout(timer); void round(); } };
  document.addEventListener('visibilitychange', wake);
  void round();
  return () => { live = false; clearTimeout(timer); document.removeEventListener('visibilitychange', wake); };
}
