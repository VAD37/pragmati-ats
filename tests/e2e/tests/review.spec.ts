import { expect, test, type Browser, type BrowserContext, type Page } from '@playwright/test';

const tenant = process.env.E2E_TENANT;

const viewport = tenant === 'carbon' ? { width: 1366, height: 768 } : { width: 1440, height: 900 };
test.use({ viewport });

async function capture(page: Page, name: string) {
  // Only synthetic, loopback UI. No address bar, clipboard contents, traces or guest URLs.
  if (process.env.E2E_SCREENSHOTS === '1') {
    await page.screenshot({ path: test.info().outputPath(`${tenant}-${name}.png`), animations: 'disabled' });
  }
}

const carbon = {
  id: 'cb-ccm',
  title: 'Corporate Credit Manager',
  name: 'Hoàng Gia Bảo',
  send: 'Send to Risk',
  audiences: ['Branch Manager', 'Risk Committee'],
};

const silico = {
  id: 'si-java',
  title: 'Senior Backend Engineer (Java/Spring)',
  name: 'Nguyễn Đức Anh',
  send: 'Send blind shortlist',
  audiences: ['Client lead'],
};

async function keepRequestsLocal(context: BrowserContext, origin: string) {
  await context.route(/^https?:\/\//, (route) =>
    new URL(route.request().url()).origin === origin ? route.continue() : route.abort('blockedbyclient'));
}

test.beforeEach(async ({ baseURL, context, request }) => {
  if (!baseURL || (tenant !== 'carbon' && tenant !== 'silico')) {
    throw new Error('Set E2E_BASE_URL and E2E_TENANT to a seeded local Carbon or Silico stack.');
  }
  const base = new URL(baseURL);
  if (!['localhost', '127.0.0.1', '[::1]'].includes(base.hostname)) {
    throw new Error('The review walks write data and require a loopback host.');
  }

  const health = await request.get('/api/health', { maxRedirects: 0 });
  expect(health.ok()).toBe(true);
  expect(await health.json()).toMatchObject({ ok: true, ai_mode: 'mock', ai_on: true });

  const config = await request.get('/api/tenant', { maxRedirects: 0 });
  expect(config.ok()).toBe(true);
  expect(await config.json()).toMatchObject({
    tenant_mode: tenant === 'carbon' ? 'with_hcm' : 'standalone',
    adapters: expect.arrayContaining(['mail_mock']),
  });
  await keepRequestsLocal(context, base.origin);
});

async function sendOne(page: Page, job: typeof carbon | typeof silico) {
  await page.goto('/');
  await expect(page.getByTestId('role-switch').getByRole('button', { name: /Recruiter$/ })).toBeVisible();
  await expect(page.getByTestId('list').getByTestId('row').first()).toBeVisible();
  await capture(page, 'home');
  const ranked = page.waitForResponse((response) => new URL(response.url()).pathname === `/api/jobs/${job.id}/ranked`);
  await page.getByTestId('list').getByTestId('row').filter({ hasText: job.title }).click();
  await expect(page.getByTestId('page-title')).toHaveText(job.title);

  const ranking = await ranked;
  expect(ranking.ok()).toBe(true);
  const { rows }: { rows: { display_name: string; alias?: string | null }[] } = await ranking.json();
  const candidate = rows.find((row) => row.display_name === job.name);
  expect(candidate).toBeDefined();
  const rowName = candidate?.alias ?? job.name;
  const list = page.getByTestId('list');
  await expect(list.getByRole('checkbox', { name: `Shortlist ${rowName}`, exact: true })).toBeVisible();
  await capture(page, 'ranked');
  const preselected = list.getByRole('checkbox', { checked: true });
  for (let remaining = await preselected.count(); remaining > 0; remaining--) {
    await preselected.first().uncheck();
  }

  await page.getByRole('textbox', { name: 'Name', exact: true }).fill(job.name);
  const row = list.getByTestId('row');
  await expect(row).toHaveCount(1);
  await expect(row).toContainText(rowName);
  await row.getByRole('checkbox').check();
  await expect(list.getByRole('checkbox', { checked: true })).toHaveCount(1);
  await capture(page, 'selected');
  await page.getByRole('button', { name: `${job.send} (1)`, exact: true }).click();

  const modal = page.getByRole('dialog');
  const sent = page.waitForResponse((response) => response.request().method() === 'POST'
    && /^\/api\/shortlists\/\d+\/links$/.test(new URL(response.url()).pathname));
  await modal.getByRole('button', { name: 'Create links', exact: true }).click();
  const response = await sent;
  expect(response.status()).toBe(200);
  expect(await response.json()).toMatchObject({
    check: { status: 'passed' },
    links: job.audiences.map((audience) => ({ audience, delivery: { status: 'sent' } })),
  });

  const receipts = modal.getByTestId('sent-line');
  await expect(receipts).toHaveCount(job.audiences.length);
  await capture(page, 'links');
  const links = new Map<string, string>();
  for (const audience of job.audiences) {
    const receipt = receipts.filter({ hasText: audience });
    const expected = audience === 'Risk Committee' ? 'Answer as Risk' : audience === 'Client lead' ? 'Answer as client' : 'Open as guest';
    const action = receipt.getByRole('link', { name: expected, exact: true });
    if (expected !== 'Open as guest') await expect(action).toHaveAttribute('data-primary', '');
    const href = await action.getAttribute('href');
    const link = new URL(href ?? '', page.url());
    expect(link.origin).toBe(new URL(page.url()).origin);
    expect(link.pathname).toMatch(/^\/g\/[^/]+$/);
    links.set(audience, link.href);
  }
  await modal.getByTestId('answers-in').getByRole('link').click();
  await expect(page).toHaveURL(new RegExp(`/shortlist\\?job=${job.id}$`));
  return { links, rowName };
}

async function withGuest(browser: Browser, link: string, audience: string, review: (page: Page) => Promise<void>) {
  const url = new URL(link);
  const context = await browser.newContext({ viewport });
  try {
    await keepRequestsLocal(context, url.origin);
    expect(await context.cookies()).toHaveLength(0);
    const page = await context.newPage();
    await page.goto(link);
    await expect(page.getByTestId('page-title')).toContainText(audience);
    await expect(page.getByTestId('shell-nav')).toHaveCount(0);
    await expect(page.getByTestId('musthaves')).toBeVisible();
    await expect(page.getByText('0 of 1 answered', { exact: true })).toBeVisible();
    await capture(page, audience.toLowerCase().replace(/ /g, '-'));
    await review(page);
  } finally {
    await context.close();
  }
}

async function answer(page: Page, action: string) {
  await page.getByRole('button', { name: action, exact: true }).click();
  await expect(page.getByText('All 1 answered', { exact: true })).toBeVisible();
}

test.describe('Carbon', () => {
  test.skip(tenant === 'silico', 'Runs against the Carbon stack.');

  test('two packet reviewers answer independently before the recruiter can set an interview', async ({ browser, page }) => {
    const { links } = await sendOne(page, carbon);
    expect(new Set(links.values()).size).toBe(2);

    await withGuest(browser, links.get('Branch Manager')!, 'Branch Manager', async (guest) => {
      await expect(guest.getByRole('heading', { name: 'Redacted CV' })).toBeVisible();
      await answer(guest, 'Approve Candidate');
    });

    await page.reload();
    const person = page.getByTestId('person').filter({ hasText: carbon.name });
    const branch = person.getByTestId('decision').filter({ hasText: 'Branch Manager' });
    const risk = person.getByTestId('decision').filter({ hasText: 'Risk Committee' });
    await expect(branch.getByText('Approved', { exact: true })).toBeVisible();
    await expect(risk.getByText('Pending', { exact: true })).toBeVisible();
    await expect(person.getByTestId('waiting')).toHaveText('Waiting: Risk Committee');
    await expect(person.getByTestId('step')).toHaveCount(0);
    await capture(page, 'pending');

    await withGuest(browser, links.get('Risk Committee')!, 'Risk Committee', async (guest) => {
      await answer(guest, 'Approve Candidate');
    });

    await page.reload();
    await expect(branch.getByText('Approved', { exact: true })).toBeVisible();
    await expect(risk.getByText('Approved', { exact: true })).toBeVisible();
    await expect(person.getByTestId('step').getByRole('button', { name: 'Set interview' })).toBeEnabled();
    await capture(page, 'approved');
  });
});

test.describe('Silico', () => {
  test.skip(tenant === 'carbon', 'Runs against the Silico stack.');

  test('the client reviews a blind profile, then the recruiter books and withdraws the submission', async ({ browser, page, request }) => {
    const { links, rowName } = await sendOne(page, silico);
    const link = links.get('Client lead')!;
    const guestPath = `/api${new URL(link).pathname.replace('/g/', '/guest/')}`;
    const response = await request.get(guestPath, { maxRedirects: 0 });
    expect(response.status()).toBe(200);
    const payload = await response.json();
    expect(payload).toMatchObject({ blind: true, audience: 'Client lead', profiles: [{ ref: rowName, residual_pii_scan: 'PASS', answer: null }] });
    expect(JSON.stringify(payload)).not.toContain(silico.name);
    expect(payload.profiles[0]).not.toHaveProperty('display_name');

    await withGuest(browser, link, 'Client lead', async (guest) => {
      const profile = guest.getByTestId('guest-body');
      await expect(profile.getByTestId('list').getByTestId('row')).toContainText(rowName);
      await profile.getByRole('button', { name: 'Blind profile' }).click();
      await expect(profile).not.toContainText(silico.name);
      await answer(guest, 'Request Interview');
    });

    await page.reload();
    const person = page.getByTestId('person').filter({ hasText: rowName });
    const decision = person.getByTestId('decision').filter({ hasText: 'Client lead' });
    await expect(decision.getByText('Interview requested', { exact: true })).toBeVisible();
    const stage = person.getByTestId('stage');
    await expect(stage).toContainText('Submitted');
    await capture(page, 'interview-request');
    const interview = person.getByTestId('step');
    await interview.getByRole('textbox', { name: 'Place or link' }).fill('Local rehearsal room');
    await interview.getByRole('button', { name: 'Book final interview' }).click();
    await expect(stage).toContainText('Finalist');
    await expect(person.getByText('Reserved for this pod', { exact: true })).toBeVisible();
    await expect(person.getByTestId('step-facts')).toContainText('Local rehearsal room');

    await capture(page, 'reserved');
    await person.getByRole('button', { name: 'Withdraw…', exact: true }).click();
    const withdrawal = person.getByTestId('withdraw');
    await expect(withdrawal).toContainText('Closes submission and releases this hold');
    const reason = 'The engineer withdrew from this role.';
    await withdrawal.getByRole('textbox', { name: 'Reason, one line' }).fill(reason);
    const closed = page.waitForResponse((reply) => reply.request().method() === 'POST'
      && /^\/api\/submittals\/\d+\/status$/.test(new URL(reply.url()).pathname));
    await withdrawal.getByRole('button', { name: 'Withdraw submission' }).click();
    const closedReply = await closed;
    expect(closedReply.ok()).toBe(true);
    expect(await closedReply.json()).toMatchObject({ status: 'WITHDRAWN', global_lock_status: 'AVAILABLE' });

    await page.reload();
    await expect(stage).toContainText('Withdrawn');
    await expect(person.getByTestId('exit-line')).toContainText(reason);
    await expect(person.getByText('Reserved for this pod', { exact: true })).toHaveCount(0);
    await capture(page, 'released');
    const withdrawnGuest = await request.get(guestPath, { maxRedirects: 0 });
    expect(withdrawnGuest.ok()).toBe(true);
    expect((await withdrawnGuest.json()).profiles).toEqual([{ ref: rowName, withdrawn: true }]);
  });
});
