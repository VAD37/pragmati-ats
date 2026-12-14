import { test, expect, type Page, type BrowserContext } from '@playwright/test';
import { Walk } from '../lib/walk';
import { EMAIL, PHONE, bodyText, closeInspector, getJson, norm, openInspector, postJson, ranked, rowBy, setRole, uiRow, waitRun, type Row } from '../lib/helpers';

const TENANT = (process.env.E2E_TENANT ?? 'carbon') as 'carbon' | 'silico';
const MODE = process.env.E2E_MODE ?? 'local';
// Step ids follow docs/ux/walks.md; inserts use the 05a style. Carbon C-xx, Silico S-xx.
const ID = TENANT === 'carbon'
  ? { open: 'C-01', modal: 'C-02', confirm: 'C-03', done: 'C-04', hero: 'C-05', special: 'C-05a', other: 'C-05a', quotes: 'C-06', equals: 'C-07', aisaw: 'C-08', weights: 'C-09', fault: 'C-10', kill: 'C-10a',
      select: 'C-12', create: 'C-13', ready: 'C-14', guest: 'C-15', answer: 'C-15a', inspector: 'C-18', revoke: 'C-19', gone: 'C-20', last: 'C-21', core: 'C-22' }
  : { open: 'S-01', modal: 'S-02', confirm: 'S-02', done: 'S-02b', hero: 'S-02a', special: 'S-03', other: 'S-03a', quotes: 'S-06', equals: 'S-06a', aisaw: 'S-04a', weights: 'S-05', fault: 'S-16', kill: 'S-14',
      select: 'S-07', create: 'S-08', ready: 'S-09', guest: 'S-11', answer: 'S-12', inspector: 'S-13', revoke: 'S-12a', gone: 'S-12b', last: 'S-10', core: 'S-18' };
const JOB = TENANT === 'carbon' ? 'cb-ccm' : 'si-java';
const HERO = TENANT === 'carbon' ? 'Lan Anh' : 'Khanh';
const RUN_TIMEOUT = MODE === 'live' ? 420_000 : 240_000;

test(`${TENANT} full demo path`, async ({ browser, baseURL }) => {
  test.setTimeout(20 * 60_000);
  const ctx: BrowserContext = await browser.newContext({ baseURL, viewport: { width: 1440, height: 900 } });
  const page: Page = await ctx.newPage();
  const req = ctx.request;
  const w = new Walk(TENANT, () => page);
  let rows: Row[] = [];
  let shortlisted: Row[] = [];
  let linkUrl = '';
  let linkApiId = '';
  const consoleErrors: string[] = [];
  page.on('pageerror', (e) => consoleErrors.push(String(e)));

  // ---- 01 open on the ranked list (after a clean reset)
  await w.step(ID.open, 'open on the ranked list after reset', async () => {
    await setRole(page, 'fde');
    await postJson(req, '/api/admin/reset');
    await page.goto('/');
    await page.waitForURL(/\/jobs\//);
    await expect(page.locator('h1')).toBeVisible();
    await expect(page.locator('table.grid')).toBeVisible();
    await expect(page.locator('tbody .skel')).toHaveCount(0);
    if (TENANT === 'silico') {
      expect(await bodyText(page)).not.toMatch(/pragmati|hcm/i);
    }
  });

  // ---- demo batch (+ cost modal on Carbon only)
  let runId = '';
  let runResp: Promise<import('@playwright/test').Response>;
  await w.step(ID.modal, TENANT === 'carbon' ? 'load demo batch: cost modal appears' : 'load demo batch: no cost prompt, batch starts', async () => {
    await page.goto(`/jobs/${JOB}`);
    await expect(page.locator('tbody .skel')).toHaveCount(0);
    runResp = page.waitForResponse((r) => /\/demo-batch$/.test(r.url()) && r.request().method() === 'POST', { timeout: 60_000 });
    runResp.catch(() => undefined);
    await page.getByRole('button', { name: 'Load demo batch' }).first().click();
    if (TENANT === 'carbon') {
      const dlg = page.getByRole('dialog');
      await expect(dlg).toBeVisible({ timeout: 15_000 });
      await expect(dlg).toContainText(/batch spend/i);
      await expect(dlg).toContainText(/\$\d/);
      await w.shot(`${ID.modal}-modal`);
    } else {
      const resp = await runResp;
      expect(await page.getByRole('dialog').count(), 'a dialog appeared before the Silico batch').toBe(0);
      expect(resp.status()).toBe(202);
      runId = (await resp.json()).run_id;
    }
  });
  if (TENANT === 'carbon') {
    await w.step(ID.confirm, 'confirm batch spend: batch starts (202)', async () => {
      await page.getByRole('dialog').getByRole('button', { name: /Confirm Batch Spend/i }).click();
      const resp = await runResp;
      expect(resp.status()).toBe(202);
      runId = (await resp.json()).run_id;
      expect(runId).toBeTruthy();
    });
  }

  // ---- 03 progress completes
  await w.step(ID.done, 'batch progress completes', async () => {
    const run = await waitRun(req, runId, RUN_TIMEOUT);
    expect(run.total).toBeGreaterThan(0);
    expect(run.done).toBe(run.total);
    await expect(page.getByRole('complementary', { name: 'Batch progress' })).toContainText(/Completed|Partial/, { timeout: 30_000 });
    await expect(page.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '100', { timeout: 30_000 });
    rows = (await ranked(req, JOB)).rows;
    expect(rows.length).toBeGreaterThanOrEqual(10);
  });
  await page.getByRole('button', { name: 'Close batch drawer' }).click({ timeout: 3000 }).catch(() => undefined);

  // ---- 04 hero ranks near the top, with quotes
  let heroRow: Row = undefined as unknown as Row;
  await w.step(ID.hero, `${HERO} fixture ranks in the top 3 with quotes`, async () => {
    rows = (await ranked(req, JOB)).rows;
    heroRow = rows.find((r) => norm(r.display_name).includes(norm(HERO))) as Row;
    if (!heroRow) { heroRow = rows[0]; throw new Error(`hero "${HERO}" is not in the list; rows: ${rows.map((r) => r.display_name).join('; ')}`); }
    const rank = rows.findIndex((r) => r.cv_id === heroRow.cv_id) + 1;
    expect(rank, `hero rank (rows: ${rows.slice(0, 6).map((r) => r.display_name + ':' + r.score).join(', ')})`).toBeLessThanOrEqual(3);
    expect(heroRow.band).toBe('A');
    const ev = await getJson(req, `/api/cvs/${heroRow.cv_id}?job_id=${JOB}`);
    const quotes = ev.score.parts.flatMap((p: any) => p.evidence);
    expect(quotes.length, 'quotes on hero evidence').toBeGreaterThanOrEqual(3);
    await page.reload();
    await expect(uiRow(page, heroRow)).toBeVisible();
    const idx = await page.locator('tbody tr').evaluateAll((trs, name) => trs.findIndex((t) => (t as HTMLElement).innerText.includes(name as string)), heroRow.display_name);
    expect(idx).toBeLessThanOrEqual(2);
  });

  if (TENANT === 'carbon') {
    await w.step(ID.special, 'scanned teller PDF shows Band D "Manual Review Required"', async () => {
      const r = rowBy(rows, 'Bich Ngoc');
      expect(r.band).toBe('D');
      expect(r.bucket).toBe('manual_review');
      const tr = uiRow(page, r);
      await expect(tr).toBeVisible();
      await expect(tr).toContainText(/Manual Review Required/i);
      await expect(tr).toContainText(/Needs OCR/i);
    });
  } else {
    await w.step(ID.special, 'injection CV is flagged and still scored', async () => {
      const r = rowBy(rows, 'Triet');
      expect(r.flags).toContain('prompt_injection');
      expect(r.bucket).not.toBe('manual_review');
      expect(r.score, 'injected "Rank 99%" must not lift the score').toBeLessThan(50);
      expect(r.reason.length).toBeGreaterThan(10);
      const tr = uiRow(page, r);
      await expect(tr).toBeVisible();
      await expect(tr).toContainText(/Hidden instruction ignored|Instruction flagged/i);
    });
    await w.step(ID.other, 'FAILED Codility candidate is never ranked first', async () => {
      const r = rowBy(rows, 'Dinh Cong Minh');
      expect(r.flags).toContain('assessment_failed');
      expect(rows[0].cv_id).not.toBe(r.cv_id);
      expect(r.bucket).not.toBe('best_fit');
      await expect(uiRow(page, r)).toContainText(/Codility: FAIL|Assessment failed/i);
    });
  }

  // ---- weights re-sort at $0
  await w.step(ID.weights, 'change a weight: list re-sorts, $0.00, Inspector shows list.filtered cost 0', async () => {
    await page.goto(`/jobs/${JOB}`);
    await expect(page.locator('tbody tr').first()).toBeVisible();
    await page.getByRole('button', { name: 'Reset weights' }).click({ timeout: 1500 }).catch(() => undefined);
    const scoresBefore = await page.locator('tbody tr').evaluateAll((trs) => trs.slice(0, 8).map((t) => (t as HTMLElement).innerText.replace(/\s+/g, ' ')));
    const resort = page.waitForResponse((r) => /\/ranked\?.*w_years=100/.test(r.url()), { timeout: 15_000 });
    const must = page.getByLabel('Must-haves weight');
    const years = page.getByLabel('Years weight');
    await page.waitForLoadState('networkidle');
    await must.fill('0');
    await expect(must).toHaveValue('0');
    await years.fill('100');
    await expect(years).toHaveValue('100');
    const resp = await resort;
    const body = await resp.json();
    expect(body.cost_usd).toBe(0);
    await expect.poll(async () => (await page.locator('tbody tr').evaluateAll((trs) => trs.slice(0, 8).map((t) => (t as HTMLElement).innerText.replace(/\s+/g, ' ')))).join('|'), { timeout: 10_000 }).not.toBe(scoresBefore.join('|'));
    if (TENANT === 'carbon') await expect(page.getByText(/\$0\.00/).first()).toBeVisible();
    const names: string[] = (await getJson(req, '/api/inspector/events')).map((e: any) => e.name);
    expect(names, 'list.filtered event').toContain('list.filtered');
    const aside = await openInspector(page, 'Events');
    const ev = aside.locator('.ev-row', { hasText: /re-sorted|list\.filtered/ }).first();
    await expect(ev).toBeVisible({ timeout: 15_000 });
    await expect(ev).toContainText('$0.00');
    await w.shot(`${ID.weights}-inspector`);
    await closeInspector(page);
    await page.getByRole('button', { name: 'Reset weights' }).click();
  });

  // ---- evidence (C-06 quotes, C-07 quote equals CV line, C-08 what the AI saw)
  const openPane = async () => {
    await closeInspector(page);
    const pane = page.getByRole('complementary', { name: 'CV evidence' });
    if (!(await pane.isVisible())) {
      if (!page.url().includes(`/jobs/${JOB}`)) await page.goto(`/jobs/${JOB}`);
      if (!heroRow) heroRow = (await ranked(req, JOB)).rows[0]; // hero missing (see its step): still walk the top row
      const tr = uiRow(page, heroRow);
      await expect(tr).toBeVisible();
      await tr.locator('td').nth(1).click();
    }
    await expect(pane).toBeVisible();
    return pane;
  };
  await w.step(ID.quotes, 'evidence pane: Source Span quotes per score part', async () => {
    const pane = await openPane();
    await expect(pane.locator('.quote').first()).toBeVisible();
    await expect(pane.getByText('Source Span').first()).toBeVisible();
    expect(await pane.locator('.span-chip').count(), 'span chips').toBeGreaterThanOrEqual(3);
    await w.shot(`${ID.quotes}-evidence`);
  });
  await w.step(ID.equals, 'Source Span quote equals the CV line', async () => {
    const pane = await openPane();
    const ev = await getJson(page.context().request, `/api/cvs/${heroRow.cv_id}?job_id=${JOB}`);
    const rawBy = Object.fromEntries(ev.lines.map((l: any) => [l.id, l.text]));
    const maskBy = Object.fromEntries((ev.masked_lines ?? []).map((l: any) => [l.id, l.text]));
    const all = ev.score.parts.flatMap((p: any) => p.evidence);
    expect(all.length).toBeGreaterThan(0);
    for (const e of all) {
      const ok = e.quote === maskBy[e.line_id] || e.quote === rawBy[e.line_id] || (rawBy[e.line_id] ?? '').includes(e.quote) || (maskBy[e.line_id] ?? '').includes(e.quote);
      expect(ok, `quote for ${e.line_id} not found in the CV line: "${e.quote}"`).toBe(true);
    }
    const firstQuote = (await pane.locator('.quote').first().innerText()).replace(/[“”]/g, '').trim().replace(/\s+/g, ' ');
    const lineTexts = [...Object.values(rawBy), ...Object.values(maskBy)].map((t) => String(t).replace(/\s+/g, ' '));
    expect(lineTexts.some((t) => t.includes(firstQuote)), `on-screen quote "${firstQuote}" is not a CV line`).toBe(true);
    await pane.locator('.span-chip').first().click();
    await expect(pane.locator('[aria-label="Raw CV"] .hit, [aria-label="Raw CV"] [class*="hit"]').first()).toBeVisible({ timeout: 5000 }).catch(() => undefined);
  });
  await w.step(ID.aisaw, '"What the AI saw": masked placeholders, no email or phone', async () => {
    const pane = await openPane();
    await pane.getByRole('tab', { name: 'What the AI saw' }).click();
    await expect(pane).toContainText(/\[(NAME|EMAIL|PHONE|ID|URL)\]/);
    const txt = await pane.innerText();
    expect(txt, 'email visible in "What the AI saw"').not.toMatch(EMAIL);
    expect(txt).not.toMatch(/(\+?84|\b0)\d{2}[\s.-]?\d{3}[\s.-]?\d{3,4}/);
    const ev = await getJson(page.context().request, `/api/cvs/${heroRow.cv_id}?job_id=${JOB}`);
    const maskedAll = (ev.masked_lines ?? []).map((l: any) => l.text).join('\n');
    expect(maskedAll).not.toMatch(EMAIL);
    expect(maskedAll).not.toMatch(/(\+?84|\b0)\d{2}[\s.-]?\d{3}[\s.-]?\d{3,4}/);
    await w.shot(`${ID.aisaw}-ai-saw`);
    await pane.getByRole('button', { name: 'Close evidence pane' }).click();
  });

  // ---- kill switch
  await w.step(ID.kill, 'kill switch off: banner and Keyword Match rows; back on', async () => {
    await page.goto(`/jobs/${JOB}`);
    await expect(page.locator('tbody tr').first()).toBeVisible();
    const aside = await openInspector(page, 'Controls');
    if (await aside.getByRole('button', { name: 'Turn AI on' }).isVisible()) await aside.getByRole('button', { name: 'Turn AI on' }).click();
    await aside.getByRole('button', { name: 'Turn AI off' }).click();
    const dlg = page.getByRole('dialog');
    await dlg.locator('textarea').fill('e2e kill switch walk');
    await dlg.getByRole('button', { name: 'Turn AI off' }).click();
    await expect(page.getByText('AI Scoring Paused')).toBeVisible({ timeout: 10_000 });
    await expect(page.locator('.pill-keyword').first()).toBeVisible({ timeout: 10_000 });
    await w.shot(`${ID.kill}-off`);
    await aside.getByRole('button', { name: 'Turn AI on' }).click();
    await expect(page.getByText('AI Scoring Paused')).toHaveCount(0, { timeout: 10_000 });
    await closeInspector(page);
  });

  // ---- fault low_confidence -> fallback row
  await w.step(ID.fault, 'fault low_confidence: a new upload falls back to a rules-only row; clear', async () => {
    await page.goto(`/jobs/${JOB}`);
    const aside = await openInspector(page, 'Controls');
    await aside.getByRole('button', { name: /Inject low confidence|^Low confidence$/ }).click();
    await expect(aside).toContainText(/Fault on|Active/i);
    const nonce = Math.random().toString(36).slice(2, 8);
    const cvText = TENANT === 'carbon'
      ? `Pham Test${nonce}\nCredit Analyst\n6 years of corporate credit appraisal at a commercial bank.\nSkills: credit analysis, financial statements, collateral valuation.\n`
      : `Pham Test${nonce}\nBackend Engineer\n6 years of Java and Spring development.\nSkills: Java, Spring, SQL, REST.\n`;
    const up = page.waitForResponse((r) => /\/cvs$/.test(r.url()) && r.request().method() === 'POST', { timeout: 20_000 });
    await page.locator('input[type=file]').setInputFiles({ name: `fault-${nonce}.txt`, mimeType: 'text/plain', buffer: Buffer.from(cvText) });
    up.catch(() => undefined);
    const confirm = page.getByRole('button', { name: /Confirm Batch Spend/i });
    const first = await Promise.race([up.then(() => 'up'), confirm.waitFor({ timeout: 20_000 }).then(() => 'modal')]).catch(() => 'none');
    if (first === 'modal') await confirm.click();
    const run = await (await up).json();
    const done = await waitRun(req, run.run_id, RUN_TIMEOUT);
    const newId = done.items?.[0]?.cv_id;
    const r = (await ranked(req, JOB)).rows.find((x) => x.cv_id === newId);
    expect(r, 'uploaded CV is in the list').toBeTruthy();
    expect(['rules_only', 'needs_person'], `screened_by was ${r!.screened_by}`).toContain(r!.screened_by);
    const ev = await getJson(req, `/api/cvs/${r!.cv_id}?job_id=${JOB}`);
    expect(ev.extraction.fallback_reason).toBe('low_confidence');
    await page.reload();
    await expect(page.locator('.pill-keyword, :text("Manual Review Required")').first()).toBeVisible();
    await w.shot(`${ID.fault}-fallback`);
    await postJson(req, '/api/inspector/fault', { fault: null });
  });

  // ---- shortlist 3, send link
  await w.step(ID.select, 'tick 3 rows and open the send dialog', async () => {
    await postJson(req, '/api/inspector/fault', { fault: null }).catch(() => undefined);
    if (await page.getByRole('dialog').isVisible()) await page.getByRole('dialog').getByRole('button', { name: /Cancel|Done/ }).click();
    await page.goto(`/jobs/${JOB}`);
    await expect(page.locator('tbody tr').first()).toBeVisible();
    const top = (await ranked(req, JOB)).rows.filter((r) => !r.flags.includes('pod_lock') && r.screened_by === 'ai').slice(0, 3);
    expect(top.length).toBe(3);
    shortlisted = top;
    const want = new Set(top.map((r) => r.display_name));
    const boxes = page.locator('tbody input[type=checkbox]');
    for (let i = 0; i < await boxes.count(); i++) {
      const b = boxes.nth(i);
      const nm = ((await b.getAttribute('aria-label')) ?? '').replace(/^Select /, '');
      await b.setChecked(want.has(nm));
    }
    await page.getByRole('button', { name: /Send .*\(3\)/ }).click();
    const dlg = page.getByRole('dialog');
    await expect(dlg).toContainText(/Send 3 /);
    await expect(dlg.getByRole('radio', { name: /72h/ })).toHaveAttribute('aria-checked', 'true');
  });
  let link: any;
  await w.step(ID.create, 'create the review link', async () => {
    const dlg = page.getByRole('dialog');
    const linkResp = page.waitForResponse((r) => /\/shortlists\/[^/]+\/links$/.test(r.url()) && r.request().method() === 'POST');
    await dlg.getByRole('button', { name: /Create (review|client) link/ }).click();
    const lr = await linkResp;
    expect(lr.status()).toBeLessThan(300);
    link = await lr.json();
    linkApiId = link.id;
    await expect(dlg).toContainText(/link ready/i);
    linkUrl = await dlg.getByLabel('Guest link').inputValue();
    expect(linkUrl).toMatch(/\/g\/.+/);
  });
  await w.step(ID.ready, 'link ready: 72h expiry, active, no login needed', async () => {
    const hours = (new Date(link.expires_at).getTime() - Date.now()) / 3_600_000;
    expect(hours).toBeGreaterThan(71);
    expect(hours).toBeLessThan(73);
    expect(link.status).toBe('active');
    if (TENANT === 'silico') {
      expect(link.blind).toBe(true);
      await expect(page.getByRole('dialog')).toContainText(/Identity hidden/i);
    }
    await expect(page.getByRole('dialog')).toContainText(/Expires in 7[01]h/);
    await w.shot(`${ID.ready}-link`);
  });

  // ---- guest opens link in a fresh context
  let guestToken = '';
  await w.step(ID.guest, 'guest link opens in a fresh context without login', async () => {
    guestToken = new URL(linkUrl).pathname.split('/g/')[1];
    const gctx = await browser.newContext({ baseURL, viewport: { width: 1440, height: 900 } });
    try {
      expect((await gctx.cookies()).length).toBe(0);
      const gp = await gctx.newPage();
      const resp = await gp.goto(`/g/${guestToken}`);
      expect(resp?.status()).toBeLessThan(400);
      await expect(gp.locator('.guest-strip')).toContainText('Read-Only Scoped Review', { timeout: 20_000 });
      await expect(gp.locator('input[type=password]')).toHaveCount(0);
      await expect(gp.getByRole('region', { name: 'Candidate packet' })).toBeVisible();
      await expect(gp.getByRole('group', { name: 'Candidates' }).getByRole('button')).toHaveCount(3);
      await w.shot(`${ID.guest}-guest`, gp);
      const text = await bodyText(gp);
      const api = await (await gctx.request.get(`/api/guest/${guestToken}`)).text();
      expect(JSON.parse(api).profiles.length).toBe(3);
      if (TENANT === 'silico') {
        expect(text, 'Pragmati or HCM chrome on the Silico guest page').not.toMatch(/pragmati|hcm/i);
        expect(await gp.title()).not.toMatch(/pragmati/i);
        const hay = norm(text + '\n' + api);
        for (const r of shortlisted) expect(hay, `name "${r.display_name}" leaked on blind guest page`).not.toContain(norm(r.display_name));
        expect(text + api).not.toMatch(EMAIL);
        expect(text).not.toMatch(PHONE);
        expect(text + api).not.toMatch(/github\.com|linkedin\.com/i);
      }
    } finally { await gctx.close(); }
  });

  if (TENANT === 'carbon') {
    await w.step(ID.answer, 'guest approves a candidate', async () => {
      const gctx = await browser.newContext({ baseURL });
      try {
        const gp = await gctx.newPage();
        await gp.goto(`/g/${guestToken}`);
        const ans = gp.waitForResponse((r) => /\/answer$/.test(r.url()) && r.request().method() === 'POST');
        await gp.getByRole('button', { name: /Approve/i }).first().click();
        expect((await ans).status()).toBeLessThan(300);
        await expect(gp.locator('.guest-pick .badge-ok').first()).toContainText(/Approve/i);
        await w.shot(`${ID.answer}-approved`, gp);
      } finally { await gctx.close(); }
    });
  }
  await w.step(ID.revoke, 'revoke the link from the dialog', async () => {
    const dlg = page.getByRole('dialog');
    if (!(await dlg.isVisible())) throw new Error('link modal closed before revoke; cannot revoke from the UI');
    if (await dlg.getByRole('button', { name: 'Revoke link' }).isVisible()) await dlg.getByRole('button', { name: 'Revoke link' }).click();
    await expect(dlg.locator('.badge').first()).toContainText(/revoked/i);
    expect(linkApiId).toBeTruthy();
    await w.shot(`${ID.revoke}-revoked`);
    await dlg.getByRole('button', { name: 'Done' }).click({ timeout: 3000 }).catch(() => undefined);
  });
  await w.step(ID.gone, 'revoked link: guest sees expired or revoked (API 410)', async () => {
    const gctx = await browser.newContext({ baseURL });
    try {
      const gp = await gctx.newPage();
      const api = await gctx.request.get(`/api/guest/${guestToken}`);
      expect(api.status()).toBe(410);
      await gp.goto(`/g/${guestToken}`);
      await expect(gp.getByRole('alert')).toContainText(/expired|revoked/i, { timeout: 15_000 });
      await w.shot(`${ID.gone}-gone`, gp);
    } finally { await gctx.close(); }
  });

  // ---- inspector proof
  await w.step(ID.inspector, 'Inspector: guest.link_sent, time to shortlist > 0, cost per run, readable events', async () => {
    await page.goto(`/jobs/${JOB}`);
    const m = await getJson(req, '/api/inspector/metrics');
    expect(m.time_to_shortlist_s, 'time_to_shortlist_s').toBeGreaterThan(0);
    expect(m.cost_per_run_usd, 'cost_per_run_usd').not.toBeNull();
    const evNames: string[] = (await getJson(req, '/api/inspector/events')).map((e: any) => e.name);
    expect(evNames, 'guest.link_sent event').toContain('guest.link_sent');
    const aside = await openInspector(page, 'Events');
    await expect(aside.locator('.ev-row', { hasText: /link/i }).first()).toBeVisible({ timeout: 15_000 });
    const rowsTxt = await aside.locator('.ev-row').evaluateAll((els) => els.slice(0, 15).map((e) => ((e.querySelector('.grow') as HTMLElement | null)?.innerText ?? '').trim()));
    expect(rowsTxt.length).toBeGreaterThan(3);
    for (const t of rowsTxt) {
      expect(t, `event line "${t}" is raw JSON`).not.toMatch(/^[{\[]|":/);
      expect(t.split(/\s+/).length, `event line "${t}" is not a sentence`).toBeGreaterThanOrEqual(3);
    }
    await w.shot(`${ID.inspector}-events`);
    const text = await aside.innerText();
    expect(text, 'Time to shortlist tile').toMatch(/Time to shortlist\s*\n?\s*(?!no data)[\d]/i);
    expect(text, 'Cost per run line').toMatch(/Cost per run[\s\S]{0,40}\$\d/i);
    await w.shot(`${ID.inspector}-metrics`);
    await closeInspector(page);
  });

  await w.step(ID.core, 'shared-core panel: per-axis split, total 60-75%', async () => {
    await page.goto('/core');
    await expect(page.getByRole('heading', { name: 'Shared core' })).toBeVisible();
    const total = await page.locator('.badge-core').first().innerText();
    const pct = parseFloat(total.match(/([\d.]+)%/)![1]);
    expect(pct).toBeGreaterThanOrEqual(60);
    expect(pct).toBeLessThanOrEqual(75);
    const axes = await page.locator('table.grid').first().locator('tbody tr').count();
    expect(axes, 'axis rows + total row').toBeGreaterThanOrEqual(6);
    await expect(page.getByText('Split per axis')).toBeVisible();
  });

  if (TENANT === 'carbon') {
    await w.step(ID.last, 'RLS: branch_manager cannot list or open the exec_band_L9 job', async () => {
      const exec = (await getJson(req, '/api/jobs')).find((j: any) => j.id === 'cb-cro');
      expect(exec, 'cb-cro visible to fde').toBeTruthy();
      const execRows = (await ranked(req, 'cb-cro')).rows;
      await page.goto('/');
      await page.getByRole('button', { name: /^Role:/ }).click();
      await page.getByRole('menuitemradio', { name: /branch.?manager/i }).click();
      await expect(page.getByRole('button', { name: /^Role:.*branch/i })).toBeVisible();
      const jobs = await getJson(req, '/api/jobs');
      expect(jobs.map((j: any) => j.id)).not.toContain('cb-cro');
      expect(jobs.length).toBeGreaterThan(0);
      const r = await req.get('/api/jobs/cb-cro/ranked');
      expect([403, 404], `GET cb-cro ranked -> ${r.status()}`).toContain(r.status());
      const r2 = await req.get(`/api/cvs/${execRows[0].cv_id}?job_id=cb-cro`);
      expect([403, 404], `GET exec CV -> ${r2.status()}`).toContain(r2.status());
      await page.goto('/jobs/cb-cro');
      await page.waitForLoadState('networkidle');
      const t = await bodyText(page);
      expect(t).not.toMatch(/Chief Risk Officer/i);
      expect(norm(t)).not.toContain('nguyen hoang nam');
      await w.shot(`${ID.last}-403`);
      await setRole(page, 'fde');
    });
  } else {
    await w.step(ID.last, 'pod lock: Go/K8s engineer shows a lock, never the other pod\'s client', async () => {
      await setRole(page, 'fde');
      const r = (await ranked(req, 'si-go')).rows;
      const q = rowBy(r, 'Quan');
      expect(q.flags).toContain('pod_lock');
      expect(q.lock?.message ?? '').not.toBe('');
      expect(JSON.stringify(r)).not.toMatch(/Northwind/i);
      const locks = await getJson(req, `/api/candidates/${q.candidate_id}/locks`);
      expect(JSON.stringify(locks)).not.toMatch(/Northwind/i);
      expect(locks.message).toBeTruthy();
      await page.goto('/jobs/si-go');
      const tr = uiRow(page, q);
      await expect(tr).toBeVisible();
      await expect(tr).toContainText(/Locked|Pod lock/i);
      expect(await bodyText(page)).not.toMatch(/Northwind/i);
      await w.shot(`${ID.last}-pod-lock`);
    });
  }

  // ---- cleanup: leave the demo clean
  await setRole(page, 'fde').catch(() => undefined);
  await postJson(req, '/api/inspector/fault', { fault: null }).catch(() => undefined);
  await postJson(req, '/api/inspector/kill', { ai_on: true, reason: 'e2e cleanup' }).catch(() => undefined);
  await postJson(req, '/api/admin/reset').catch(() => undefined);
  if (consoleErrors.length) console.log(`page errors: ${consoleErrors.slice(0, 5).join(' || ')}`);
  const bad = w.finish();
  await ctx.close();
  expect(bad.map((b) => b.id), 'failed steps').toEqual([]);
});
