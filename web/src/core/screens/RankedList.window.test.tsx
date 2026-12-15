// DS 4.3: the ranked list keeps at most 50 rows in the DOM however long the list is (windowing in util.list useWindow).
import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../App';
import { api } from '../api';

describe('ranked list, long list', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); await api.setRole('fde'); await api.reset(); });
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });

  it('120 rows from the api: at most 50 rows in the DOM', async () => {
    const real = api.ranked.bind(api);
    vi.spyOn(api, 'ranked').mockImplementation(async (id, q) => {
      const r = await real(id, q);
      const base = r.rows[0];
      const rows = Array.from({ length: 120 }, (_, i) => ({ ...base, cv_id: `cv-long-${i}`, display_name: `Long Row ${i}` }));
      return { ...r, rows };
    });
    render(<MemoryRouter initialEntries={['/jobs/job-1']}><App /></MemoryRouter>);
    await screen.findByText('Long Row 0', {}, { timeout: 3000 });
    const n = screen.getAllByTestId('row').length;
    expect(n).toBeGreaterThan(0);
    expect(n).toBeLessThanOrEqual(50);
    expect(screen.queryByText('Long Row 119')).toBeNull();
  });
});
