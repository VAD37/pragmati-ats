import { describe, expect, it, afterEach } from 'vitest';
import { render, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ApprovalGraph, type ApprovalState } from './ui';

describe('ApprovalGraph (DS 5.3.5)', () => {
  afterEach(cleanup);
  it('renders the two SLA states as real members, each with its own tone class and icon', () => {
    const states: ApprovalState[] = ['Pending', 'SLA Escalated', 'Auto-Reminder Sent'];
    const { container } = render(<MemoryRouter><ApprovalGraph nodes={states.map((s, i) => ({ label: `R${i}`, state: s }))} /></MemoryRouter>);
    const nodes = [...container.querySelectorAll('.approval-node')];
    expect(nodes.map((n) => n.className)).toEqual(['approval-node approval-pending', 'approval-node approval-sla-escalated', 'approval-node approval-auto-reminder-sent']);
    expect(nodes.map((n) => n.textContent)).toEqual(['R0Pending', 'R1SLA Escalated', 'R2Auto-Reminder Sent']);
    const paths = nodes.map((n) => n.querySelector('path')?.getAttribute('d'));
    expect(new Set(paths).size).toBe(3);
  });
  it('shows no SLA state when the data carries none', () => {
    const { container } = render(<MemoryRouter><ApprovalGraph nodes={[{ label: 'A', state: 'Approved' }, { label: 'B', state: 'Pending' }]} /></MemoryRouter>);
    expect(container.textContent).not.toMatch(/SLA Escalated|Auto-Reminder Sent/);
  });
});
