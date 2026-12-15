import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';
import { jobsApi, placeReason, refusal } from '../core/api.jobs';
import { homeStats, needsYou, newestFirst } from '../core/screens/Home';
import type { JobSummary } from '../core/types';

const job = (id: string, p: Partial<JobSummary> = {}): JobSummary => ({ id, title: id, unit: 'u', cv_count: 5, band_counts: { A: 0, B: 2, C: 2, D: 1 }, flagged_open: 0, sent: 0, answered: 0, pool_ranked: true, ...p });

describe('Home rules (contract E as amended)', () => {
  it('gives one line per job, its first rule, sorted by rule then newest', () => {
    const jobs = [
      job('rank', { cv_count: 0, band_counts: { A: 0, B: 0, C: 0, D: 0 }, created_at: '2026-12-01T00:00:00Z' }),
      job('send', { band_counts: { A: 2, B: 1, C: 1, D: 1 }, created_at: '2026-12-02T00:00:00Z' }),
      job('answers', { sent: 3, answered: 2, band_counts: { A: 2, B: 1, C: 1, D: 1 }, created_at: '2026-12-03T00:00:00Z' }),
      job('flag-old', { flagged_open: 1, answered: 4, created_at: '2026-12-04T00:00:00Z' }),
      job('flag-new', { flagged_open: 3, created_at: '2026-12-09T00:00:00Z' }),
      job('next', { sent: 2, answered: 2, decided: 1, placed: 1, created_at: '2026-12-05T00:00:00Z' }),
      job('waiting', { sent: 2, band_counts: { A: 2, B: 1, C: 1, D: 1 }, created_at: '2026-12-06T00:00:00Z' }),
    ];
    const lines = needsYou(jobs);
    expect(lines.map((l) => `${l.job.id}:${l.kind}:${l.n}`)).toEqual(['flag-new:review:3', 'flag-old:review:1', 'answers:answers:2', 'next:next:1', 'send:send:2']);
  });
  it('shows at most five lines and treats missing fields as 0', () => {
    expect(needsYou(Array.from({ length: 8 }, (_, i) => job(`j${i}`, { flagged_open: 1 }))).length).toBe(5);
    const bare: JobSummary = { id: 'bare', title: 'Bare', unit: 'u', cv_count: 4, band_counts: { A: 0, B: 4, C: 0, D: 0 } };
    expect(needsYou([bare])).toEqual([]);
    expect(homeStats([bare])).toEqual({ open: 1, cvs: 4, flagged: null, awaiting: null });
  });
  it('sums the tiles and orders jobs newest first', () => {
    const jobs = [job('a', { sent: 3, answered: 1, flagged_open: 2, created_at: '2026-12-01T00:00:00Z' }), job('b', { sent: 1, answered: 1, created_at: '2026-12-09T00:00:00Z' })];
    expect(homeStats(jobs)).toEqual({ open: 2, cvs: 10, flagged: 2, awaiting: 2 });
    expect(newestFirst(jobs).map((j) => j.id)).toEqual(['b', 'a']);
  });
});

describe('jobs api (mock)', () => {
  beforeEach(async () => { localStorage.setItem('mock_tenant', 'default'); await api.reset(); await api.setRole('recruiter'); });

  it('first visit is the recruiter and the session carries no ops code', async () => {
    const s = await api.session();
    expect(s.role).toBe('recruiter');
    expect(s.ops_roles).toEqual([]);
    expect('ops_configured' in s).toBe(false);
  });
  it('lists several jobs with the v2 fields, enough to show every Home rule', async () => {
    for (const tenant of ['default', 'silico']) {
      localStorage.setItem('mock_tenant', tenant);
      const jobs = await api.jobs();
      expect(jobs.length).toBeGreaterThanOrEqual(3);
      expect(jobs[0].id).toBe('job-1');
      for (const j of jobs) expect(j).toMatchObject({ created_at: expect.any(String), flagged_open: expect.any(Number), sent: expect.any(Number), answered: expect.any(Number), pool_ranked: expect.any(Boolean) });
      expect(new Set(needsYou(jobs).map((l) => l.kind))).toEqual(new Set(['review', 'answers', 'next', 'send', 'rank']));
      expect(new Set(jobs.map((j) => JSON.stringify(j.band_counts))).size).toBeGreaterThanOrEqual(3);
    }
  });
  it('drafts from the sample, with 15 must-haves for a long text and a keyword draft when AI is off', async () => {
    const sample = await jobsApi.sampleJd();
    const d = await jobsApi.draft(sample.text);
    expect(d).toMatchObject({ title: sample.title, unit: sample.unit, source: 'ai', fallback_reason: null });
    expect(d.criteria.must_haves.length).toBe(6);
    expect(d.criteria.must_haves[0]).toMatchObject({ id: 'm1', keywords: expect.any(Array) });
    expect(d.criteria.nice_to_haves.length).toBe(2);
    expect(d.criteria.required_years).toBe(5);
    const long = `Risk Lead\n\nRequirements\n${Array.from({ length: 18 }, (_, i) => `- Requirement number ${i + 1} for the role`).join('\n')}`;
    expect((await jobsApi.draft(long)).criteria.must_haves.length).toBe(15);
    await api.kill(false, 'test');
    expect(await jobsApi.draft(sample.text)).toMatchObject({ source: 'keywords', fallback_reason: 'ai_off', cost_usd: 0 });
    await api.kill(true, 'test');
    await expect(jobsApi.draft('too short')).rejects.toMatchObject({ status: 400 });
  });
  it('refuses a protected attribute with 422 and names the line', async () => {
    const d = await jobsApi.draft((await jobsApi.sampleJd()).text);
    d.criteria.must_haves[1].text = 'Male, under 30';
    const e = await jobsApi.create({ title: d.title, unit: d.unit, criteria: d.criteria }).catch((x: unknown) => x);
    const no = refusal(e);
    expect(no?.detail).toBe('criteria refused');
    expect(placeReason(no!.reasons[0])).toMatchObject({ slot: { list: 'must_haves', index: 1 } });
    expect(placeReason(no!.reasons[0]).text).toMatch(/^"Male, under 30" refers to gender/);
    expect(refusal(new Error('boom'))).toBeNull();
  });
  it('creates a job that lists, ranks the pool, and opens with rows only once ranked', async () => {
    const d = await jobsApi.draft((await jobsApi.sampleJd()).text);
    const made = await jobsApi.create({ title: d.title, unit: d.unit, criteria: d.criteria, jd_text: 'x' });
    expect(made).toMatchObject({ id: 'sme-relationship-manager', title: 'SME Relationship Manager' });
    expect((await jobsApi.create({ title: d.title, criteria: d.criteria })).id).toBe('sme-relationship-manager-2');
    let mine = (await api.jobs()).find((j) => j.id === made.id)!;
    expect(mine).toMatchObject({ cv_count: 0, pool_ranked: false, created_by: 'recruiter' });
    expect((await api.ranked(made.id)).rows).toEqual([]);
    expect((await api.job(made.id)).criteria.must_haves?.length).toBe(6);
    const run = await jobsApi.scorePool(made.id);
    expect(run.n).toBeGreaterThan(0);
    await waitFor(async () => expect((await api.run(String(run.run_id))).status).toBe('done'), { timeout: 8000, interval: 300 });
    expect((await api.ranked(made.id)).rows.length).toBe(run.n);
    mine = (await api.jobs()).find((j) => j.id === made.id)!;
    expect(mine).toMatchObject({ cv_count: run.n, pool_ranked: true });
    expect(await jobsApi.scorePool(made.id)).toMatchObject({ run_id: null, n: 0 });
    await api.reset();
    expect((await api.jobs()).some((j) => j.id === made.id)).toBe(false);
  }, 15000);
});

function Where() { const l = useLocation(); return <output data-testid="where">{l.pathname + l.search}</output>; }
const mount = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /><Where /></MemoryRouter>);

describe('Home and New job screens (mock api)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); await api.reset(); await api.setRole('recruiter'); });
  afterEach(cleanup);

  it('an unknown job id shows the not-found state with a link to Jobs (contract W2)', async () => {
    mount('/jobs/nope');
    const gone = await screen.findByTestId('job-gone', undefined, { timeout: 3000 });  // first mount of the file: slow when the whole suite runs
    expect(gone.textContent).toContain('Job not found');
    expect(gone.querySelector('a')?.getAttribute('href')).toBe('/');
  });

  it('Home shows the tiles, a line per rule with one button, and the jobs table', async () => {
    mount('/');
    await waitFor(() => expect(screen.getByTestId('needs-you')).toBeTruthy(), { timeout: 3000 });
    expect(screen.getByText('Open jobs')).toBeTruthy();
    expect(screen.getByText('Awaiting answer')).toBeTruthy();
    const needs = screen.getByTestId('needs-you');
    expect(needs.querySelectorAll('[data-testid="row"]').length).toBe(5);
    expect((screen.getByText('Review 1').closest('a') as HTMLAnchorElement).getAttribute('href')).toBe('/jobs/job-1?flagged=1');
    expect((screen.getByText('Read 2 answers').closest('a') as HTMLAnchorElement).getAttribute('href')).toBe('/shortlist?job=cb-ccm');
    expect((screen.getAllByText('Send to Risk').map((x) => x.closest('a')).find((a) => a?.getAttribute('href')?.includes('send=1')) as HTMLAnchorElement).getAttribute('href')).toBe('/jobs/cb-teller?send=1');
    expect(screen.getByText('Set next step')).toBeTruthy();
    const rows = screen.getByTestId('list').querySelectorAll('[data-testid="row"]');
    expect(rows.length).toBe(5);
    expect(rows[0].getAttribute('href')).toBe('/jobs/job-1');
    expect(document.querySelectorAll('[data-primary]').length).toBe(1);
  });
  it('Silico Home says demand, never job', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    mount('/');
    await waitFor(() => expect(screen.getByTestId('needs-you')).toBeTruthy(), { timeout: 3000 });
    expect(screen.getByText('Open demands')).toBeTruthy();
    expect(screen.getByText('New demand')).toBeTruthy();
    expect(/\bjobs?\b|Pragmati|HCM|\$/i.test(document.querySelector('.page')!.textContent ?? '')).toBe(false);
  });
  it('New job: sample, draft, a refused line, then create and rank lands on the job with its run', async () => {
    mount('/jobs/new');
    await waitFor(() => expect(screen.getByText('Use sample')).toBeTruthy(), { timeout: 3000 });
    const primary = () => document.querySelector('[data-primary]') as HTMLButtonElement;
    expect(primary().disabled).toBe(true);
    expect(screen.getByText('40+ characters')).toBeTruthy();
    expect((screen.getByLabelText('Pasted text') as HTMLInputElement).checked).toBe(true);
    fireEvent.click(screen.getByText('Use sample'));
    await waitFor(() => expect(primary().disabled).toBe(false));
    expect(screen.queryByText('40+ characters')).toBeNull();
    fireEvent.click(primary());
    await waitFor(() => expect(screen.getByText('AI draft')).toBeTruthy());
    expect((screen.getByLabelText('Must-haves 1') as HTMLInputElement).value).toMatch(/5\+ years/);
    expect(screen.getByText('Create only')).toBeTruthy();
    expect(screen.getByTestId('pool-fact').textContent).toBe(`${(await api.ranked('job-1')).rows.length} CVs in pool`);
    expect(screen.queryByText('Keywords')).toBeNull();
    fireEvent.focus(screen.getByLabelText('Must-haves 1'));
    expect(screen.getByText('Keywords')).toBeTruthy();
    fireEvent.blur(screen.getByLabelText('Must-haves 1'));
    expect(screen.queryByText('Keywords')).toBeNull();
    fireEvent.change(screen.getByLabelText('Add a line: Must-haves'), { target: { value: 'the and for' } });
    fireEvent.keyDown(screen.getByLabelText('Add a line: Must-haves'), { key: 'Enter' });
    expect(screen.getAllByText('No keywords').length).toBe(1);
    fireEvent.click(screen.getByLabelText('Remove 7'));
    expect(screen.queryByText('No keywords')).toBeNull();
    fireEvent.change(screen.getByLabelText('Must-haves 2'), { target: { value: 'Male, under 30' } });
    fireEvent.click(primary());
    await waitFor(() => expect(screen.getByText('Fix 1 line')).toBeTruthy());
    const refused = screen.getByText('Not job-related · gender');
    expect(refused.closest('li')?.querySelector('input')?.value).toBe('Male, under 30');
    expect(refused.getAttribute('title')).toMatch(/refers to gender/);
    fireEvent.change(screen.getByLabelText('Must-haves 2'), { target: { value: 'Credit analysis' } });
    expect(screen.queryByText('Fix 1 line')).toBeNull();
    fireEvent.click(primary());
    await waitFor(() => expect(screen.getByTestId('where').textContent).toMatch(/^\/jobs\/sme-relationship-manager\?run=run-\d+$/), { timeout: 3000 });
    expect(JSON.parse(localStorage.getItem('ats_guide_v2_default') ?? '{}').done).toContain('newjob');
  });
  it('New job: 15 must-haves stay editable lines, and Create only lands on the job', async () => {
    mount('/jobs/new');
    await waitFor(() => expect(screen.getByText('Use sample')).toBeTruthy(), { timeout: 3000 });
    const long = `Risk Lead\nHead Office\n\nRequirements\n${Array.from({ length: 16 }, (_, i) => `- Requirement number ${i + 1} for the role`).join('\n')}`;
    fireEvent.change(document.querySelector('textarea')!, { target: { value: long } });
    fireEvent.click(document.querySelector('[data-primary]')!);
    await waitFor(() => expect(screen.getByLabelText('Must-haves 15')).toBeTruthy());
    expect(screen.getByTestId('list').querySelectorAll('[data-testid="row"]').length).toBe(15);
    fireEvent.click(screen.getByLabelText('Remove 15'));
    expect(screen.queryByLabelText('Must-haves 15')).toBeNull();
    fireEvent.click(screen.getByText('Create only'));
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/jobs/risk-lead'), { timeout: 3000 });
  });
});
