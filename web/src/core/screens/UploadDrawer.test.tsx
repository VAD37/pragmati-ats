import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../App';
import { api } from '../api';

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
  vi.spyOn(api, 'previewUpload').mockResolvedValue({ n_files: 150, cold_files: 148, cached_files: 1, manual_files: 1,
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
