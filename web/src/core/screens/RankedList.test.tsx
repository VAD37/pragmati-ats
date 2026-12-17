import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../App';
import { api } from '../api';
import { listApi } from '../api.list';
import type { ListRow } from '../types.list';
import { lockLabel, preTick, rowFlag, rowTags, windowOf } from '../util.list';

const mount = (path = '/jobs/job-1') => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const rowOf = (name: string) => screen.getByText(name).closest('[data-testid="row"]') as HTMLElement;

describe('ranked list (mock api)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); await api.setRole('fde'); await api.reset(); await api.kill(true, 'test'); });
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });

  it('row = tick, name, percent chip, at most 3 tags and 1 flag; ticked rows show in the head and the primary', async () => {
    mount();
    await screen.findByText('Nguyen Thi Lan', {}, { timeout: 3000 });
    const rows = screen.getAllByTestId('row');
    for (const r of rows) {
      expect(within(r).getAllByTestId('band-chip').length).toBe(1);
      expect(within(r).queryAllByTestId('tag').length).toBeLessThanOrEqual(3);
      expect(within(r).queryAllByTestId('flag').length).toBeLessThanOrEqual(1);
    }
    expect(within(rowOf('Nguyen Thi Lan')).getByTestId('band-chip').textContent).toBe('96%');
    expect(within(rowOf('Pham Thu Ha')).getAllByTestId('tag').map((t) => t.textContent)).toEqual(['5 yrs', 'Missing 3 must-haves', 'Agency-owned']);
    expect(within(rowOf('Do Quoc Bao')).getByTestId('flag').textContent).toBe('Possible manipulation');
    expect(within(rowOf('Scan_Teller_0412.pdf')).getByTestId('band-chip').textContent).toBe('No text');
    expect(screen.getByRole('button', { name: /^Send.*\(2\)$/ })).toBeTruthy();
    expect(screen.getByRole('button', { name: /^Send.*\(2\)$/ }).hasAttribute('data-primary')).toBe(true);
    fireEvent.click(screen.getByLabelText('Shortlist Le Hoang Nam'));
    expect(screen.getByRole('button', { name: /^Send.*\(3\)$/ })).toBeTruthy();
    expect(rowOf('Le Hoang Nam').className).toContain('ticked');
  });

  it('default checkboxes count for both actions, and zero leaves both actions visible and disabled', async () => {
    const second = vi.spyOn(api, 'secondPass');
    mount();
    fireEvent.click(await screen.findByRole('button', { name: 'Second AI check (2)' }));
    const confirm = within(await screen.findByRole('dialog', { name: 'Second AI check' }));
    expect(confirm.getByText('2 already checked · skipped')).toBeTruthy();
    expect(confirm.queryByRole('button', { name: 'Run' })).toBeNull();
    fireEvent.click(confirm.getByRole('button', { name: 'Done' }));
    expect(second.mock.calls).toEqual([['job-1', ['cv-01', 'cv-02'], true]]);
    for (const row of within(screen.getByTestId('list')).getAllByRole<HTMLInputElement>('checkbox', { checked: true })) fireEvent.click(row);
    expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Second AI check' }).disabled).toBe(true);
    expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Send to Risk' }).disabled).toBe(true);
  });

  it('search hides rows without changing the names authorized by the spend confirmation', async () => {
    const second = vi.spyOn(api, 'secondPass').mockResolvedValue({ n: 1, already_done: 1, estimate_usd: 0.3, todo_cv_ids: ['cv-03'] });
    mount();
    await screen.findByText('Nguyen Thi Lan');
    fireEvent.click(screen.getByLabelText('Shortlist Tran Minh Quan'));
    fireEvent.click(screen.getByLabelText('Shortlist Le Hoang Nam'));
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Nguyen' } });
    expect(screen.getAllByTestId('row')).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: 'Second AI check (2)' }));
    const confirm = within(await screen.findByRole('dialog', { name: 'Second AI check · 1 CV' }));
    const names = within(confirm.getByRole('list', { name: 'CVs to check' })).getAllByRole('listitem');
    expect(names.map((name) => name.textContent)).toEqual(['Le Hoang Nam']);
    expect(confirm.getByText('1 already checked · skipped')).toBeTruthy();
    expect(second.mock.calls).toEqual([['job-1', ['cv-01', 'cv-03'], true]]);
    fireEvent.click(confirm.getByRole('button', { name: 'Confirm Batch Spend' }));
    await waitFor(() => expect(second.mock.calls).toEqual([['job-1', ['cv-01', 'cv-03'], true], ['job-1', ['cv-03']]]));
    fireEvent.click(screen.getByRole('button', { name: 'Send to Risk (2)' }));
    const send = within(await screen.findByRole('dialog', { name: 'Send to Risk · 2' }));
    expect(send.getByText('Nguyen Thi Lan')).toBeTruthy();
    expect(send.getByText('Le Hoang Nam')).toBeTruthy();
  });

  it('band tabs and the Flagged tab filter the same rows', async () => {
    mount();
    await screen.findByText('Nguyen Thi Lan', {}, { timeout: 3000 });
    const filters = screen.getByTestId('filters');
    expect(within(filters).getByText('Band')).toBeTruthy();
    fireEvent.click(within(filters).getByTitle(/^Band A/));
    expect(screen.getAllByTestId('row').length).toBe(2);
    fireEvent.click(within(filters).getByTitle(/^Band A/));
    fireEvent.click(within(filters).getByText('Needs review'));
    expect(screen.getAllByTestId('row').length).toBe(1);
    expect(screen.getByTestId('flagged-panel').textContent).toContain('Flagged · 1');
    fireEvent.click(screen.getByText('All CVs'));
    expect(screen.getAllByTestId('row').length).toBe(9);
  });

  it('?flagged=1 opens the Flagged tab; a search with no hit offers Clear', async () => {
    mount('/jobs/job-1?flagged=1');
    await screen.findByTestId('flagged-panel', {}, { timeout: 3000 });
    expect(screen.getAllByTestId('row').length).toBe(1);
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'zzz' } });
    await screen.findByText('No match', {}, { timeout: 3000 });
    fireEvent.click(within(screen.getByTestId('list')).getByText('Clear'));
    await waitFor(() => expect(screen.getAllByTestId('row').length).toBe(9), { timeout: 3000 });
  });

  it('Add CVs › job board row: drawer runs, ends on the result and View ranked list; Show flagged lands on the tab', async () => {
    mount();
    fireEvent.click(await screen.findByRole('button', { name: 'Add CVs' }, { timeout: 3000 }));
    const drawer = await screen.findByTestId('drawer');
    const row = (await within(drawer).findByText('VietJobs board', {}, { timeout: 3000 })).closest('[data-testid="import-source"]') as HTMLElement;
    expect(row.textContent).toContain('11 waiting');
    fireEvent.click(within(row).getByText('Import'));
    const res = await within(drawer).findByTestId('pull-result', {}, { timeout: 9000 });
    expect(res.textContent).toContain('10 new · 6 needs review');
    expect(within(drawer).getByTestId('run-status').textContent).toBe('Completed');
    expect((within(drawer).getByText('View ranked list').closest('button') as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(within(res).getByText('Needs review'));
    await waitFor(() => expect(screen.getAllByTestId('row').length).toBe(7), { timeout: 3000 });
    expect(screen.queryByTestId('drawer')).toBeNull();
  }, 20000);

  it('Add CVs shows the drop target, the source, the source rows, recent imports and one primary', async () => {
    mount();
    fireEvent.click(await screen.findByRole('button', { name: 'Add CVs' }, { timeout: 3000 }));
    const drawer = await screen.findByTestId('drawer');
    expect(within(drawer).getByText('Drop files or a .zip')).toBeTruthy();
    expect(within(drawer).getByLabelText('Source')).toBeTruthy();
    await waitFor(() => expect(within(drawer).getAllByTestId('import-source').length).toBe(4), { timeout: 3000 }); // feed, agency, mailbox, demo batch
    const recent = within(drawer).getAllByTestId('import-batch');
    expect(recent.length).toBe(3);
    expect(recent[0].querySelector('[role="progressbar"]')).toBeTruthy(); // the running batch shows its progress
    expect(recent[1].textContent).toContain('29 scored');
    expect(recent[1].textContent).toContain('3 duplicates');
    expect(recent[1].textContent).toContain('1 no text');
    expect(drawer.querySelectorAll('[data-primary]').length).toBe(1);
  });

  it('a job with no ranked CVs offers Rank pool and shows the progress', async () => {
    vi.spyOn(api, 'ranked').mockResolvedValue({ rows: [], weights: { must_haves: 50, years: 20, skills: 20, nice: 10 }, cost_usd: 0, cached: true, rule_version: 'r1' });
    const pool = vi.spyOn(listApi, 'scorePool').mockResolvedValue({ run_id: 42, n: 18, already: 0, est_cost_usd: 0 });
    vi.spyOn(api, 'run').mockResolvedValue({ id: '42', status: 'running', total: 18, done: 5, cost_usd: 0, items: [] });
    mount();
    await screen.findByText('No CVs ranked yet', {}, { timeout: 3000 });
    fireEvent.click(screen.getByText('Rank pool'));
    await waitFor(() => expect(pool).toHaveBeenCalledWith('job-1'));
    await waitFor(() => expect(screen.getByTestId('rank-progress').textContent).toBe('5 / 18 ranked'), { timeout: 4000 });
  });

  it('keyword-scored rows read Keyword Match (BM25), are never pre-ticked, and sending them asks first', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    await api.kill(false, 'test'); await api.setRole('recruiter');
    mount();
    await waitFor(() => expect(screen.getAllByTitle(/Keyword Match \(BM25\)/).length).toBeGreaterThan(0), { timeout: 3000 });
    expect(screen.getByRole('button', { name: /^Send[^(]*$/ })).toBeTruthy();
    fireEvent.click(screen.getAllByLabelText(/^Shortlist /)[0]);
    fireEvent.click(screen.getByRole('button', { name: /^Send.*\(1\)$/ }));
    const dlg = await screen.findByRole('dialog', { name: 'Keyword scores only' });
    expect(dlg.textContent).toContain('Keyword only · 1 of 1');
    await api.kill(true, 'restore');
  });
});

describe('row rules', () => {
  const base = { cv_id: 'c', candidate_id: 'p', display_name: 'N', score: 90, band: 'A', bucket: 'ranked', reason: '90 · A · 5/5 must-haves · 9 years (7 asked)', must_haves: ['met', 'met'], screened_by: 'ai', flags: [], source_type: 'upload', ingest: 'complete' } as unknown as ListRow;
  it('pre-ticks Band A only when nothing blocks it', () => {
    expect(preTick(base)).toBe(true);
    expect(preTick({ ...base, keyword_only: true })).toBe(false);
    expect(preTick({ ...base, lock: { status: 'SOFT_LOCKED', message: '' } })).toBe(false);
    expect(preTick({ ...base, held: true })).toBe(false);
    expect(preTick({ ...base, integrity: { status: 'flagged', findings: [] } })).toBe(false);
    expect(preTick({ ...base, band: 'B' })).toBe(false);
  });
  it('orders tags and picks one flag', () => {
    const r = { ...base, must_haves: ['met', 'not_found', 'partial'], flags: ['assessment_failed', 'bench', 'duplicate'], ingest: 'partial' } as ListRow;
    expect(rowTags(r, true).map((t) => t.kind)).toEqual(['years', 'missing', 'codility']);
    expect(rowTags({ ...base, flags: ['bench'] } as ListRow, false).map((t) => t.kind)).toEqual(['years', 'internal']);
    expect(rowFlag(r)?.kind).toBe('partial');
    expect(rowFlag({ ...r, integrity: { status: 'flagged', findings: [] } })?.kind).toBe('manipulation');
    expect(rowFlag({ ...base, answer: { action: 'Request Interview', reason: null, at: '' } })?.kind).toBe('interview');
    expect(rowFlag(base)).toBeNull();
  });
  it('one lock chip of three words at most, never the pod; a blocking lock wins the tag slot', () => {
    expect(lockLabel({ status: 'SOFT_LOCKED', blocks: true })).toBe('Locked · finalist');
    expect(lockLabel({ status: 'SOFT_LOCKED', blocks: false })).toBe('Finalist elsewhere');
    expect(lockLabel({ status: 'HARD_LOCKED' })).toBe('Locked · offer');
    expect(lockLabel({ status: 'PLACED' })).toBe('Placed');
    const r = { ...base, flags: ['assessment_failed'], lock: { status: 'SOFT_LOCKED', message: 'm', blocks: true } } as ListRow;
    expect(rowTags(r, true).map((t) => t.kind)).toContain('locked');
    expect(rowTags({ ...r, lock: { ...r.lock!, blocks: false } }, true).map((t) => t.kind)).toContain('codility');
  });
  it('Silico: another pod\'s finalist carries the lock chip and cannot be ticked', async () => {
    localStorage.setItem('mock_tenant', 'silico'); await api.reset();
    mount();
    await screen.findByText('Engineer #02', {}, { timeout: 3000 });
    const row = rowOf('Engineer #02');
    expect(within(row).getAllByTestId('tag').map((t) => t.textContent)).toContain('Locked · finalist');
    const box = within(row).getByRole('checkbox') as HTMLInputElement;
    expect(box.disabled).toBe(true);
    expect(box.checked).toBe(false);
  });
  it('draws at most 50 rows of a long list', () => {
    expect(windowOf(9, 38, 0, 600)).toMatchObject({ start: 0, end: 9, padTop: 0 });
    const w = windowOf(400, 38, 3800, 600);
    expect(w.end - w.start).toBe(50);
    expect(w.start).toBeLessThanOrEqual(100);
    expect(w.end).toBeGreaterThanOrEqual(116);
    expect(w.padTop + w.padBottom + 50 * 38).toBe(400 * 38);
  });
});
