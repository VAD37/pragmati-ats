import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../App';
import { api } from '../api';

const mount = (path = '/pool') => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const rowOf = (ref: string) => screen.getByText(ref).closest('[data-testid="row"]') as HTMLElement;

describe('talent pool screen (mock api)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'silico'); await api.setRole('recruiter'); });
  afterEach(cleanup);

  it('Silico: nav item, title, facts, five tiles, one line per engineer, no primary', async () => {
    mount();
    await screen.findByText('Engineer #01', {}, { timeout: 3000 });
    expect(screen.getByTestId('page-title').textContent).toBe('Unified Talent Pool');
    expect(document.querySelector('.page-meta')!.textContent).toContain('48 engineers');
    expect(document.querySelector('.page-meta')!.textContent).toContain('6 pods');
    const nav = screen.getAllByText('Unified Talent Pool').map((e) => e.closest('a')).find(Boolean) as HTMLAnchorElement;
    expect(nav.getAttribute('href')).toBe('/pool');
    expect(document.querySelectorAll('[data-primary]').length).toBe(0);
    expect(screen.getAllByTestId('row').length).toBe(48);
    for (const r of screen.getAllByTestId('row')) {
      expect(within(r).queryAllByTestId('tag').length).toBeLessThanOrEqual(3);
      expect(within(r).queryAllByTestId('flag').length).toBeLessThanOrEqual(1);
      expect(within(r).queryAllByTestId('band-chip').length).toBeLessThanOrEqual(3);
    }
    expect(within(rowOf('Engineer #02')).getByTestId('flag').textContent).toBe('Locked · finalist'); // contract S2: never the other pod
    fireEvent.click(rowOf('Engineer #02'));
    const line = await screen.findByTestId('stage-line');
    expect(line.textContent).toContain('Submitted');
    expect(line.textContent).toContain('Finalist');
    expect(within(rowOf('Engineer #01')).getAllByTestId('tag').map((t) => t.textContent)).toContain('Bench · 28 Dec');
    expect(/\bjobs?\b|Pragmati|HCM|\$/i.test(document.querySelector('.page')!.textContent ?? '')).toBe(false);
  });

  it('a tile filters by status and toggles off again', async () => {
    mount();
    await screen.findByText('Engineer #01', {}, { timeout: 3000 });
    fireEvent.click(screen.getByText('Finalist'));
    await waitFor(() => expect(screen.getAllByTestId('row').length).toBe(4));
    expect(document.querySelector('.pool-stats')!.getAttribute('data-on')).toBe('soft_locked');
    fireEvent.click(screen.getByText('Finalist'));
    await waitFor(() => expect(screen.getAllByTestId('row').length).toBe(48));
  });

  it('a deep link with a status keeps the whole-pool count in the facts line', async () => {
    mount('/pool?status=hard_locked');
    await waitFor(() => expect(screen.getAllByTestId('row').length).toBe(2), { timeout: 3000 });
    expect(document.querySelector('.page-meta')!.textContent).toContain('48 engineers');
  });

  it('pod menu and search narrow the list; no match shows Clear', async () => {
    mount();
    await screen.findByText('Engineer #01', {}, { timeout: 3000 });
    fireEvent.click(within(screen.getByTestId('filters')).getByText('All pods'));
    fireEvent.click(screen.getByText(/^Nordic Gaming Pod · \d+$/));
    await waitFor(() => expect(screen.getAllByTestId('row').length).toBeLessThan(48));
    expect(within(screen.getByTestId('filters')).getByText('Nordic Gaming Pod')).toBeTruthy();
    fireEvent.change(screen.getByPlaceholderText('Role or skill'), { target: { value: 'zzz' } });
    await screen.findByText('No engineers match', {}, { timeout: 2000 });
    fireEvent.click(screen.getByText('Clear'));
    await waitFor(() => expect(screen.getAllByTestId('row').length).toBe(48));
  });

  it('a row opens the slide-over: lock, since, agency, and each demand links to its list', async () => {
    mount();
    await screen.findByText('Engineer #04', {}, { timeout: 3000 });
    fireEvent.click(screen.getByText('Engineer #04'));
    const pane = await screen.findByTestId('evidence');
    expect(pane.querySelector('.pool-lock')!.textContent).toBe('Placed · EU Retail Pod');
    expect(within(pane).getByText('Agency-owned until')).toBeTruthy();
    const links = within(pane).getAllByRole('link');
    expect(links.length).toBeGreaterThan(0);
    for (const a of links) expect(a.getAttribute('href')).toMatch(/^\/jobs\/[^?]+$/);
  });

  it('Carbon: same page at /pool, names, no pod menu, no nav item', async () => {
    localStorage.setItem('mock_tenant', 'default');
    mount();
    await screen.findByText('Nguyen Thi Lan', {}, { timeout: 3000 });
    expect(screen.getByTestId('page-title').textContent).toBe('Talent pool');
    expect(screen.getAllByTestId('row').length).toBe(24);
    expect(within(screen.getByTestId('filters')).queryByText('All pods')).toBeNull();
    expect(document.querySelector('a[href="/pool"]')).toBeNull();
  });
});
