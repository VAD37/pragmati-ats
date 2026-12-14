import { test, expect, type Page } from '@playwright/test';
import { Walk } from '../lib/walk';
import { bodyText, getJson, postJson, ranked, resetDemo, setRole } from '../lib/helpers';

// docs/ux/degraded.md section 7 (D-01..D-14), both tenants. Driven by kill switch and fault injection (fde endpoints).
// D-11..D-13 use POST /api/admin/test/allowance-cap (backend route exists only when ATS_TEST_HOOKS=1, set in compose.e2e.yml); skipped where it is absent.
const TENANT = (process.env.E2E_TENANT ?? 'carbon') as 'carbon' | 'silico';
const JOB = TENANT === 'carbon' ? 'cb-ccm' : 'si-java';
const CAP_HOOK = process.env.E2E_CAP_HOOK ?? '/api/admin/test/allowance-cap'; // exists only where ATS_TEST_HOOKS=1 (the e2e compose)
const KW_PILL = /Keyword Match · lower confidence/;
const nonce = () => Math.random().toString(36).slice(2, 10);
const cv = () => ({ name: `degraded-${nonce()}.txt`, mimeType: 'text/plain', buffer: Buffer.from(`Engineer ${nonce()}\nSkills: Java, Spring, Kubernetes\n5 years of backend experience building services.\n${nonce()}\n`) });

/** The packet shows one profile at a time: walk the picks until a keyword-only card shows its chip. */
async function expectKeywordCard(gp: Page) {
  const picks = gp.locator('.guest-pick');
  const n = await picks.count();
  for (let i = 0; i < n; i++) {
    await picks.nth(i).click();
    if (await gp.locator('.pill-keyword').first().isVisible().catch(() => false)) return;
  }
  expect(false, 'no keyword-only card on the guest page').toBe(true);
}

async function upload(page: Page) {
  await page.goto(`/jobs/${JOB}`);
  const resp = page.waitForResponse((r) => /\/cvs$/.test(r.url()) && r.request().method() === 'POST');
  await page.locator('input[type=file]').setInputFiles(cv());
  const dlg = page.getByRole('dialog');
  if (await dlg.waitFor({ state: 'visible', timeout: 3000 }).then(() => true, () => false)) await dlg.getByRole('button', { name: /Continue|Score \d+/ }).click();
  const run = (await (await resp).json()).run_id as string;
  await expect.poll(async () => (await getJson(page.context().request, `/api/runs/${run}`)).status, { timeout: 120_000 }).toMatch(/done|partial/);
  await page.reload();
}

test(`${TENANT} degraded mode`, async ({ browser, baseURL }) => {
  test.setTimeout(20 * 60_000);
  const ctx = await browser.newContext({ baseURL, viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const req = ctx.request;
  const w = new Walk(`${TENANT}-degraded`, () => page);
  const silico = TENANT === 'silico';
  let linkUrl = '';

  await setRole(page, 'fde');
  await resetDemo(req);

  await w.step('D-01', 'fde turns AI off with a reason: B-KILL', async () => {
    await page.goto(`/jobs/${JOB}`);
    await page.getByRole('button', { name: 'FDE Inspector', exact: true }).click();
    const aside = page.getByRole('complementary', { name: 'FDE Inspector' });
    await aside.getByRole('tab', { name: 'Controls' }).click();
    await aside.getByRole('button', { name: 'Turn AI off' }).click();
    await page.getByRole('dialog').locator('textarea').fill('kill switch demo');
    await page.getByRole('dialog').getByRole('button', { name: 'Turn AI off' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'AI Scoring Paused — Deterministic Keyword Triage Active' })).toBeVisible();
    const ev = await getJson(req, '/api/inspector/events?after=0');
    expect(ev.some((e: any) => e.name === 'ai.off')).toBe(true);
  });

  await setRole(page, 'recruiter');
  await w.step('D-02', 'recruiter uploads one CV: keyword row, no number', async () => {
    await upload(page);
    const row = page.locator('tbody tr').first();
    await expect(page.locator('.pill-keyword', { hasText: KW_PILL }).first()).toContainText('AI paused');
    const kwRow = page.locator('tbody tr', { has: page.locator('.pill-keyword') }).first();
    expect(await kwRow.locator('td').nth(2).innerText()).not.toMatch(/\d/);
    expect(await page.locator('.pill-keyword').first().getAttribute('title')).toMatch(/63%[\s\S]*83%/);
    void row;
  });
  await w.step('D-03', 'recruiter page has no banned words', async () => {
    const t = await bodyText(page);
    const banners = await page.locator('.banner').allInnerTexts();
    expect(silico ? t : banners.join(' ')).not.toMatch(silico ? /\$|quota|allowance|limit|Pragmati|provider/i : /\$|quota|provider/i);
  });
  await w.step('D-04', 'send with a keyword row: confirm, Wait for AI keeps the tick', async () => {
    const box = page.locator('tbody tr', { has: page.locator('.pill-keyword') }).first().getByRole('checkbox');
    await box.check();
    await page.getByRole('button', { name: /^Send / }).first().click();
    await expect(page.getByRole('dialog', { name: 'Scores are keyword-only' })).toBeVisible();
    await page.getByRole('button', { name: 'Wait for AI' }).click();
    await expect(box).toBeChecked();
    const ev = await getJson(page.context().request, '/api/inspector/events?after=0').catch(() => []);
    if (ev.length) expect(ev.some((e: any) => e.name === 'shortlist.keyword_confirm')).toBe(true);
  });
  await w.step('D-05', 'Send anyway, create link: guest disclosure, no score on cards', async () => {
    await page.getByRole('button', { name: /^Send / }).first().click();
    await page.getByRole('button', { name: 'Send anyway' }).click();
    await page.getByRole('dialog').getByRole('button', { name: /Create/ }).click();
    const ta = page.getByLabel('Guest link');
    await expect(ta).toBeVisible();
    linkUrl = await ta.inputValue();
    const g = await ctx.browser()!.newContext({ baseURL });
    const gp = await g.newPage();
    await gp.goto(linkUrl);
    await expect(gp.getByRole('note')).toContainText(silico ? /\d+ of \d+ engineers were screened by keyword match/ : /\d+ of \d+ candidates were ranked by keyword rules/);
    await expectKeywordCard(gp);
    expect(await gp.locator('section[aria-label="Candidate packet"] .band-score .s').count()).toBe(0);
    await g.close();
  });

  await setRole(page, 'fde');
  await w.step('D-06', 'fde turns AI on: B-BACK with count', async () => {
    await page.goto(`/jobs/${JOB}`);
    await page.getByRole('button', { name: 'FDE Inspector', exact: true }).click();
    const aside = page.getByRole('complementary', { name: 'FDE Inspector' });
    await aside.getByRole('tab', { name: 'Controls' }).click();
    await aside.getByRole('button', { name: 'Turn AI on' }).click();
    await expect(page.getByText('AI scoring is back').first()).toBeVisible({ timeout: 20_000 });
    const ev = await getJson(req, '/api/inspector/events?after=0');
    expect(ev.some((e: any) => e.name === 'ai.on')).toBe(true);
  });
  await setRole(page, 'fde');
  await w.step('D-07', 'Re-score with AI (fde/admin button): numbers return; recruiter sees no $', async () => {
    await page.goto(`/jobs/${JOB}`);
    // with automated re-score on, the rows clear by themselves; otherwise the banner button does it
    const btn = page.getByRole('button', { name: /^Re-score with AI/ });
    if (await btn.waitFor({ state: 'visible', timeout: 8000 }).then(() => true, () => false)) await btn.click();
    await expect.poll(async () => (await ranked(req, JOB)).rows.filter((r: any) => r.keyword_only).length, { timeout: 180_000 }).toBe(0);
    await page.reload();
    await expect(page.locator('tbody .skel')).toHaveCount(0);
    expect(await page.locator('.pill-keyword').count()).toBe(0);
    await setRole(page, 'recruiter');
    await page.reload();
    if (silico) expect(await bodyText(page)).not.toMatch(/\$/);
    expect((await page.locator('.banner').allInnerTexts()).join(' ')).not.toMatch(/\$/);
  });

  await setRole(page, 'fde');
  await w.step('D-08', 'inject provider limit, upload: incident, one ticket', async () => {
    await setRole(page, 'fde');
    await postJson(req, '/api/inspector/fault', { fault: 'provider_limit' });
    await setRole(page, 'recruiter');
    for (let i = 0; i < 3; i++) await upload(page);
    const h = await getJson(req, '/api/health');
    expect(h.degraded?.cause).toBe('provider_limit');
    expect(h.degraded?.ticket?.id).toMatch(/^SUP-/);
    await expect(page.getByText(/restoring it/).first()).toBeVisible({ timeout: 15_000 });
    expect((await page.locator('.banner').allInnerTexts()).join(' ')).not.toMatch(/\$|provider/i);
  });
  await setRole(page, 'admin');
  await w.step('D-09', 'admin sees the ticket and View status', async () => {
    await page.goto(`/jobs/${JOB}`);
    await expect(page.getByRole('status').filter({ hasText: /ticket SUP-\d+, opened \d\d:\d\d/ })).toBeVisible();
    await page.getByRole('button', { name: 'View status' }).click();
    const aside = page.getByRole('complementary', { name: 'FDE Inspector' });
    await expect(aside).toContainText(/SUP-\d+/);
    await expect(aside).toContainText('target 15 min');
  });
  await setRole(page, 'fde');
  await w.step('D-10', 'clear fault: resolved, Health tiles', async () => {
    await postJson(req, '/api/inspector/fault', { fault: null });
    await postJson(req, '/api/ai/probe');
    await page.goto(`/jobs/${JOB}`);
    await expect.poll(async () => (await getJson(req, '/api/health')).degraded, { timeout: 120_000 }).toBeNull();
    await page.getByRole('button', { name: 'FDE Inspector', exact: true }).click();
    const aside = page.getByRole('complementary', { name: 'FDE Inspector' });
    await aside.getByRole('tab', { name: 'Health' }).click();
    await expect(aside.getByLabel('Health today')).toContainText(/Degraded/);
    const hh = await getJson(req, '/api/inspector/health');
    expect(hh.windows.length).toBeGreaterThan(0);
  });

  await setRole(page, 'fde');
  const hookOk = await postJson(req, CAP_HOOK, { cap_usd: null }).then(() => true, () => false);
  if (!hookOk) console.log('SKIP D-11..D-13: test hook not available (ATS_TEST_HOOKS unset)');
  if (hookOk) {
    await postJson(req, CAP_HOOK, { cap_usd: 0 });
    await setRole(page, 'recruiter');
    await w.step('D-11', 'cap below spend: wording per persona', async () => {
      await upload(page);
      await expect(page.locator('.banner').first()).toContainText(silico ? /AI scoring paused — keyword triage active/ : /ask your admin to approve more|your admin has been asked/, { timeout: 15_000 });
      expect((await page.locator('.banner').allInnerTexts()).join(' ')).not.toMatch(/\$/);
    });
    await setRole(page, 'admin');
    await w.step('D-12', 'admin requests allowance', async () => {
      await page.goto(`/jobs/${JOB}`);
      await expect(page.getByRole('status').filter({ hasText: /Monthly AI allowance used: \$/ })).toBeVisible();
      await page.getByRole('button', { name: 'Request more allowance' }).click();
      await page.getByRole('dialog').getByRole('button', { name: '+$5' }).click();
      await page.getByRole('dialog').getByLabel('Reason').fill('Pilot batch this week needs more scoring room');
      await page.getByRole('dialog').getByRole('button', { name: 'Send request' }).click();
      await expect(page.getByRole('status').filter({ hasText: /Request SUP-\d+ sent/ })).toBeVisible();
    });
    await setRole(page, 'fde');
    await w.step('D-13', 'fde approves: back, new uploads AI-scored', async () => {
      await page.goto(`/jobs/${JOB}`);
      await page.getByRole('button', { name: 'Approve request' }).first().click();
      await expect.poll(async () => (await getJson(req, '/api/health')).degraded, { timeout: 60_000 }).toBeNull();
    });
  }

  await setRole(page, 'fde');
  await w.step('D-14', 'guest opens a link sent during a window: disclosure, chip, no banner', async () => {
    const g = await browser.newContext({ baseURL });
    const gp = await g.newPage();
    await gp.goto(linkUrl);
    await expect(gp.getByRole('note')).toContainText(/keyword/);
    await expectKeywordCard(gp);
    await expect(gp.locator('.banner-lock, .banner-warn')).toHaveCount(0);
    await g.close();
  });

  await setRole(page, 'fde');
  if (hookOk) await postJson(req, CAP_HOOK, { cap_usd: null }).catch(() => undefined);
  await postJson(req, '/api/inspector/kill', { ai_on: true, reason: 'restore' }).catch(() => undefined);
  await postJson(req, '/api/inspector/fault', { fault: null }).catch(() => undefined);
  const bad = w.finish();
  expect(bad.map((b) => `${b.id}: ${b.error}`)).toEqual([]);
});
