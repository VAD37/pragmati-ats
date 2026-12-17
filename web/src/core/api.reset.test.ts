import { afterEach, expect, it, vi } from 'vitest';

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

async function setup(status: () => object) {
  vi.stubEnv('VITE_MOCK', '0');
  vi.resetModules();
  const { api } = await import('./api');
  const fetchStatus = vi.fn(async () => ({ ok: true, text: async () => JSON.stringify(status()) }));
  vi.stubGlobal('fetch', fetchStatus);
  return api;
}

it('waits beyond one minute for a complete PDF replay', async () => {
  let running = true;
  const api = await setup(() => ({ running, ok: !running }));
  vi.useFakeTimers();
  const finished = vi.fn();
  const reset = api.reset().then(finished);
  await vi.advanceTimersByTimeAsync(90_000);
  expect(finished).not.toHaveBeenCalled();
  running = false;
  await vi.advanceTimersByTimeAsync(1000);
  await reset;
  expect(finished).toHaveBeenCalledWith({ ok: true });
});

it('does not report a failed background replay as a completed reset', async () => {
  let first = true;
  const api = await setup(() => {
    const running = first;
    first = false;
    return { running, ok: running };
  });
  await expect(api.reset()).rejects.toMatchObject({ status: 500 });
});
