import { expect, type APIRequestContext, type Page } from '@playwright/test';

export const norm = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').replace(/[đĐ]/g, 'd').replace(/\s+/g, ' ').trim().toLowerCase();
export const EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}/;
export const PHONE = /(\+?\d[\d\s().-]{8,}\d)/;

export type Row = {
  cv_id: string; candidate_id?: string; display_name: string; score: number; band: string; bucket: string; reason: string;
  screened_by: string; flags: string[]; lock?: { status: string; message: string }; must_haves?: string[];
};

export async function getJson<T = any>(req: APIRequestContext, path: string, expect_status = 200): Promise<T> {
  const r = await req.get(path);
  if (r.status() !== expect_status) throw new Error(`GET ${path} -> ${r.status()} (wanted ${expect_status}): ${(await r.text()).slice(0, 200)}`);
  return r.json() as Promise<T>;
}
export async function postJson<T = any>(req: APIRequestContext, path: string, data?: unknown): Promise<T> {
  const r = await req.post(path, data === undefined ? { timeout: 120_000 } : { data, timeout: 120_000 });
  if (!r.ok()) throw new Error(`POST ${path} -> ${r.status()}: ${(await r.text()).slice(0, 200)}`);
  return r.json().catch(() => ({})) as Promise<T>;
}

/** POST /api/admin/reset returns 202 at once; poll until the background reset has finished. */
export async function resetDemo(req: APIRequestContext): Promise<void> {
  await postJson(req, '/api/admin/reset');
  for (let i = 0; i < 240; i++) {
    const r = await req.get('/api/admin/reset');
    if (r.ok() && !(await r.json()).running) return;
    await new Promise((res) => setTimeout(res, 500));
  }
  throw new Error('reset did not finish in 120 s');
}

export async function ranked(req: APIRequestContext, job: string, qs = ''): Promise<{ rows: Row[]; cost_usd: number; weights: any }> {
  return getJson(req, `/api/jobs/${job}/ranked${qs}`);
}
export function rowBy(rows: Row[], needle: string) {
  const n = norm(needle);
  const r = rows.find((x) => norm(x.display_name).includes(n));
  if (!r) throw new Error(`no row matching "${needle}" in: ${rows.map((x) => x.display_name).join('; ')}`);
  return r;
}
export const uiRow = (page: Page, r: Row) => page.locator('tbody tr', { hasText: r.display_name }).first();

/** Ops roles are rate limited (10 per minute per IP): skip a no-op switch and wait out a 429. */
const lastRole = new WeakMap<object, string>();
export async function setRole(page: Page, role: string) {
  const req = page.context().request;
  if (lastRole.get(page.context()) === role) return;
  for (let i = 0; i < 10; i++) {
    const r = await req.post('/api/session', { data: { role, ops_code: process.env.E2E_OPS_CODE ?? 'e2e-ops' }, timeout: 120_000 });
    if (r.ok()) { lastRole.set(page.context(), role); return; }
    if (r.status() !== 429) throw new Error(`POST /api/session -> ${r.status()}: ${(await r.text()).slice(0, 200)}`);
    await new Promise((res) => setTimeout(res, 8000));
  }
  throw new Error('POST /api/session kept returning 429');
}

export async function openInspector(page: Page, tab?: 'Events' | 'Runs & cost' | 'Controls') {
  const aside = page.getByRole('complementary', { name: 'FDE Inspector' });
  if (!(await aside.isVisible())) await page.getByRole('button', { name: 'FDE Inspector', exact: true }).click();
  await expect(aside).toBeVisible();
  if (tab) await aside.getByRole('tab', { name: tab }).click();
  return aside;
}
export async function closeInspector(page: Page) {
  const aside = page.getByRole('complementary', { name: 'FDE Inspector' });
  if (await aside.isVisible()) await aside.getByRole('button', { name: 'Close' }).click();
}

/** Wait for a run to finish through the API (never a fixed sleep). */
export async function waitRun(req: APIRequestContext, runId: string, timeoutMs = 240_000) {
  await expect.poll(async () => (await getJson(req, `/api/runs/${runId}`)).status, { timeout: timeoutMs, intervals: [500, 1000, 2000] }).toMatch(/done|partial/);
  return getJson(req, `/api/runs/${runId}`);
}
export async function bodyText(page: Page) { return page.evaluate(() => document.body.innerText); }
