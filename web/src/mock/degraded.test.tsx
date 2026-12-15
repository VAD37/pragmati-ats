import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';

const mount = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

describe('degraded mode (mock api)', () => {
  beforeEach(() => { localStorage.setItem('mock_tenant', 'silico'); sessionStorage.clear(); });
  afterEach(async () => { cleanup(); await api.kill(true, 'restore'); await api.fault(null); });

  it('Silico recruiter: kill switch shows keyword rows, score shown, no banned words', async () => {
    await api.kill(false, 'kill switch demo');
    await api.setRole('recruiter');
    mount('/jobs/job-1');
    await waitFor(() => expect(screen.getAllByText(/Keyword/).length).toBeGreaterThan(0), { timeout: 3000 });
    await waitFor(() => expect(screen.getByText(/AI Scoring Paused/)).toBeTruthy());
    const t = document.body.innerText ?? document.body.textContent ?? '';
    expect(t).not.toMatch(/\$|quota|allowance|limit|Pragmati|provider/i);
    expect(document.querySelectorAll('.band-score .s').length).toBeGreaterThan(0); // recruiter list shows the keyword score; guest cards never do
  });

  it('provider limit: one banner line for every role, no $ or provider', async () => {
    await api.setRole('recruiter');
    await api.fault('provider_limit');
    mount('/jobs/job-1');
    await waitFor(() => expect(screen.getByText(/AI budget reached — Keyword Triage Active/)).toBeTruthy(), { timeout: 3000 });
    expect(document.body.textContent).not.toMatch(/\$|provider|quota/i);
    cleanup();
    await api.setRole('admin');
    mount('/jobs/job-1');
    await waitFor(() => expect(screen.getByText(/AI budget reached — Keyword Triage Active/)).toBeTruthy(), { timeout: 3000 });
  });

  it('sending keyword-only people asks first', async () => {
    await api.kill(false, 'x');
    await api.setRole('recruiter');
    mount('/jobs/job-1');
    await waitFor(() => screen.getAllByLabelText(/^Select /), { timeout: 3000 });
    fireEvent.click(screen.getAllByLabelText(/^Select /)[0]);
    fireEvent.click(screen.getByRole('button', { name: /Send blind shortlist \(1\)/ }));
    await waitFor(() => expect(screen.getByRole('dialog', { name: 'Scores are keyword-only' })).toBeTruthy());
    fireEvent.click(screen.getByText('Wait for AI'));
    await waitFor(() => expect((screen.getAllByLabelText(/^Select /)[0] as HTMLInputElement).checked).toBe(true));
  });
});
