import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';

function mount(path: string) {
  return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
}

describe('screens (mock api)', () => {
  beforeEach(() => { localStorage.setItem('mock_tenant', 'default'); });
  afterEach(cleanup);

  it('renders the ranked list and opens the evidence pane', async () => {
    mount('/jobs/job-1');
    await waitFor(() => expect(screen.getByText('Nguyen Thi Lan')).toBeTruthy(), { timeout: 3000 });
    expect(screen.getByText(/Cached \(\$0\.00\)/)).toBeTruthy();
    fireEvent.click(screen.getByText('Nguyen Thi Lan'));
    const pane = await screen.findByTestId('evidence');
    await within(pane).findByText('Strong Criteria Match');
    expect(within(pane).getByText('PII Redacted Pre-Inference')).toBeTruthy();
    expect(within(pane).getAllByTestId('musthave').length).toBe(5);
    fireEvent.click(within(pane).getByText('Masked CV'));
    expect(within(pane).getByText('5 details masked')).toBeTruthy();
  });

  it('shows manual review for scanned CVs', async () => {
    mount('/jobs/job-1');
    await waitFor(() => expect(screen.getByText('No text').getAttribute('aria-label')).toMatch(/Manual Review Required/), { timeout: 3000 });
  });

  it('renders the shared-core panel', async () => {
    mount('/core');
    await waitFor(() => expect(screen.getByTestId('core-pct')).toBeTruthy(), { timeout: 3000 });
    expect(screen.getByText('target 60–75%')).toBeTruthy();
    expect(screen.getByText('shared-core.json · checked in CI')).toBeTruthy();
  });

  it('uses the topnav shell without HCM chrome for the standalone tenant', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    await api.setRole('recruiter');
    mount('/jobs/job-1');
    await waitFor(() => expect(screen.getAllByText('Active Demands').length).toBeGreaterThan(0), { timeout: 3000 });
    expect(screen.queryByText('PeopleCore')).toBeNull();
    expect(screen.queryByText(/Cached \(\$/)).toBeNull();
  });
});
