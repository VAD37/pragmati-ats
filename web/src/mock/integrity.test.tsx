import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';


describe('automated intake (mock api + screens)', () => {
  beforeEach(async () => { localStorage.setItem('mock_tenant', 'default'); await api.setRole('fde'); await api.reset(); });
  afterEach(cleanup);

  it('pull gives 10 new, 6 flagged; second pull gives none; viewer gets 403', async () => {
    const r = await api.pullIntake('job-1');
    expect(r.received).toBe(10);
    expect((await api.integrity('job-1')).flagged.length).toBe(7); // 6 from the feed + the seeded cv-05
    expect((await api.pullIntake('job-1')).received).toBe(0);
    await api.setRole('branch_manager');
    await expect(api.pullIntake('job-1')).rejects.toMatchObject({ status: 403 });
  });

  it('benign lookalike is clear', async () => {
    await api.pullIntake('job-1');
    const ev = await api.evidence('feed-05', 'job-1');
    expect(ev.integrity?.status).toBe('clear');
  });

  it('hides the pull button when the tenant has intake disabled', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    render(<MemoryRouter initialEntries={['/jobs/job-1']}><App /></MemoryRouter>);
    await screen.findAllByText('Active Demands', {}, { timeout: 3000 });
    fireEvent.click(await screen.findByRole('button', { name: 'Import CVs' }, { timeout: 3000 }));
    const drawer = await screen.findByTestId('drawer');
    await waitFor(() => expect(within(drawer).getAllByTestId('import-source').length).toBeGreaterThan(0), { timeout: 3000 });
    expect(within(drawer).queryByText('VietJobs board')).toBeNull(); // no feed row; the agency and mailbox rows are their own adapters
  });
});
