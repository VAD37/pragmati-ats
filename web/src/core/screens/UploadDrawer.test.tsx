import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../App';
import { api } from '../api';
import { importsApi } from '../api.imports';

beforeEach(async () => {
  localStorage.clear();
  localStorage.setItem('mock_tenant', 'default');
  await api.setRole('recruiter');
  await api.reset();
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

async function open() {
  render(<MemoryRouter initialEntries={['/jobs/job-1']}><App /></MemoryRouter>);
  fireEvent.click(await screen.findByRole('button', { name: 'Import CVs' }, { timeout: 3000 }));
  return within(await screen.findByTestId('drawer'));
}
const drop = () => fireEvent.drop(screen.getByTestId('dropzone'), { dataTransfer: { files: [new File(['fixture'], 'batch.zip')] } });

it('shows expanded counts and keeps repeated names separate', async () => {
  vi.spyOn(api, 'previewUpload').mockResolvedValue({ confirmation: "preview-id", n_files: 150, cold_files: 148, cached_files: 1, manual_files: 1,
    skipped: [{ file: 'other', reason: 'unsupported' }], est_cost_usd: 0.0814, run_limit_usd: 0.099, cold: true, modal: true });
  const upload = vi.spyOn(api, 'upload').mockResolvedValue({ run_id: 'sample' });
  vi.spyOn(api, 'run').mockResolvedValue({ id: 'sample', total: 150, done: 1, status: 'running', cost_usd: 0,
    items: [{ item_id: 1, cv_id: 'a', filename: 'cv.pdf', stage: 'scored', ingest: 'complete' },
      { item_id: 2, cv_id: 'b', filename: 'cv.pdf', stage: 'queued', ingest: 'partial' }] });
  const drawer = await open();
  expect(drawer.getByText('200 CVs · 50 MiB total')).toBeTruthy();
  drop();
  const gate = await screen.findByTestId('cost-gate');
  expect(screen.getByText('Import 150 CVs?')).toBeTruthy();
  for (const fact of ['Fresh148', 'Cached1', 'Manual review1', 'Skipped1', '$0.0814', '$0.099']) expect(gate.textContent).toContain(fact);
  expect(upload).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText('Confirm Batch Spend'));
  expect((await screen.findAllByTestId('run-file')).map((x) => x.textContent)).toEqual(['#1 · cv.pdfScored', '#2 · cv.pdfQueued']);
  expect(upload).toHaveBeenCalledTimes(1);
  expect(upload.mock.calls[0][3]).toBe('preview-id');
});

it('requires a successful preview after failure and respects cancel', async () => {
  const preview = vi.spyOn(api, 'previewUpload').mockRejectedValueOnce(new Error('unavailable'));
  const upload = vi.spyOn(api, 'upload');
  await open();
  drop();
  fireEvent.click(await screen.findByText('Retry'));
  fireEvent.click(await screen.findByText('Cancel'));
  expect(preview).toHaveBeenCalledTimes(2);
  expect(upload).not.toHaveBeenCalled();
});

it('does not poll when another recruiter already imported the last application', async () => {
  vi.spyOn(api, 'pullIntake').mockResolvedValue({ run_id: null, received: 0, already_ingested: 10 });
  const poll = vi.spyOn(api, 'run');
  const drawer = await open();
  const source = (await drawer.findByText('VietJobs board')).closest('[data-testid="import-source"]') as HTMLElement;
  fireEvent.click(within(source).getByText('Import'));
  expect(await drawer.findByText('No new applications')).toBeTruthy();
  expect(poll).not.toHaveBeenCalled();
});

it('opens a partial manual receipt, distinguishes no text, and names the failed file', async () => {
  const drawer = await open();
  const batch = (await drawer.findByText('Partial Failure')).closest('[data-testid="import-batch"]') as HTMLElement;
  expect(batch.textContent).toContain('1 failed');
  expect(batch.textContent).toContain('22 scored');
  fireEvent.click(within(batch).getByText('View files'));
  expect(await drawer.findByText('Re-upload failed files only')).toBeTruthy();
  expect(drawer.getByTestId('run-count').textContent).toBe('22 scored · 1 no text · 1 failed');
  const files = drawer.getAllByTestId('run-file');
  expect(files[0].textContent).toBe('cv_1.pdfFailed');
  expect(files[1].textContent).toBe('cv_2.pdfNo text');
  fireEvent.click(drawer.getByText('Recent imports'));
  expect(await drawer.findByTestId('recent-imports')).toBeTruthy();
});

it('counts only stored CVs in the source receipt and preserves duplicate ordinals', async () => {
  vi.spyOn(importsApi, 'start').mockResolvedValue({ batch_id: 'example', n: 2, source: 'agency' });
  vi.spyOn(api, 'run').mockResolvedValue({ id: 'example', status: 'partial', done: 2, total: 2, cost_usd: 0,
    items: [{ item_id: 14, cv_id: '1', filename: 'cv.pdf', stage: 'scored', ingest: 'complete' },
      { item_id: 15, cv_id: '', filename: 'cv.pdf', stage: 'failed', ingest: 'failed' }] });
  const drawer = await open();
  const agency = (await within(await drawer.findByTestId('import-sources')).findByText(/Agency portal/)).closest('[data-testid="import-source"]') as HTMLElement;
  fireEvent.click(within(agency).getByText('Import'));
  expect((await drawer.findByTestId('pull-result')).textContent).toContain('1 new');
  expect(drawer.getAllByTestId('run-file')[1].textContent).toBe('#2 · cv.pdfFailed');
  expect(drawer.getByText('Import again from this source')).toBeTruthy();
});

it('offers receipt lookup instead of retrying a lost upload response', async () => {
  vi.spyOn(api, 'previewUpload').mockResolvedValue({ cold: false, modal: false, est_cost_usd: 0 });
  const upload = vi.spyOn(api, 'upload').mockRejectedValue(new TypeError('network'));
  const drawer = await open();
  drop();
  expect(await drawer.findByText(/Upload unconfirmed/)).toBeTruthy();
  expect(drawer.queryByText('Retry')).toBeNull();
  fireEvent.click((await drawer.findAllByText('View files'))[2]);
  expect(await drawer.findByText('Re-upload failed files only')).toBeTruthy();
  expect(upload).toHaveBeenCalledTimes(1);
});
