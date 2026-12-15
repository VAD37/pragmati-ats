import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, within, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../App';
import { api } from '../api';

const mount = (path = '/handoffs') => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

describe('hand-off screen (mock api, contract U)', () => {
  afterEach(cleanup);

  for (const [tenant, title, system, who] of [['default', 'Payroll Handoff', 'VN-PaySync', 'Lê Thu Hà'], ['silico', 'ERP Webhooks', 'Bench ERP', 'Engineer #31']] as const) {
    describe(tenant, () => {
      beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', tenant); await api.setRole('recruiter'); await api.reset().catch(() => undefined); });

      it('nav item opens it; title, facts, one row per placed person, failed shows Failed and Retry sends', async () => {
        mount();
        await screen.findByText(who, {}, { timeout: 3000 });
        expect(screen.getByTestId('page-title').textContent).toBe(title);
        const nav = screen.getAllByText(title).map((e) => e.closest('a')).find(Boolean) as HTMLAnchorElement;
        expect(nav.getAttribute('href')).toBe('/handoffs');
        const meta = document.querySelector('.page-meta')!.textContent ?? '';
        expect(meta).toContain(system);
        expect(meta).toContain('1 failed');
        for (const r of screen.getAllByTestId('row')) {
          expect(within(r).queryAllByTestId('tag').length).toBeLessThanOrEqual(3);
          expect(within(r).queryAllByTestId('flag').length).toBeLessThanOrEqual(1);
        }
        const failed = screen.getByText(who).closest('[data-testid="row"]') as HTMLElement;
        expect(within(failed).getByTestId('flag').textContent).toBe('Failed');
        expect(document.querySelectorAll('[data-primary]').length).toBe(1);
        fireEvent.click(within(failed).getByText('Retry'));
        await waitFor(() => expect(within(screen.getByText(who).closest('[data-testid="row"]') as HTMLElement).queryByTestId('flag')).toBeNull());
        expect(document.querySelectorAll('[data-primary]').length).toBe(0);
        if (tenant === 'silico') expect(/Pragmati|\$|₫/.test(document.querySelector('.page')!.textContent ?? '')).toBe(false);
      });
    });
  }
});
