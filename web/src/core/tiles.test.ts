import { describe, expect, it } from 'vitest';
import { costTile, ttsTile } from './tiles';

describe('inspector tiles', () => {
  it('shows a cache-replay run as free and keeps the measured cold cost', () => {
    const t = costTile({ cost_per_run_usd: 0, cost_per_cv_cold_usd: null, cost_per_cv_measured_usd: 0.000553 });
    expect(t.value).toBe('$0.00 (from cache)');
    expect(t.note).toContain('$0.00055');
  });
  it('prefers the measured cold cost of this deployment when it has one', () => {
    expect(costTile({ cost_per_run_usd: 0.0312, cost_per_cv_cold_usd: 0.0005, cost_per_cv_measured_usd: 0.00055 }).note).toContain('$0.00050');
  });
  it('does not invent a time to shortlist', () => {
    const t = ttsTile({ time_to_shortlist_s: null });
    expect(t.value).toBe('not measured yet');
    expect(t.note).toMatch(/Send one/);
    expect(ttsTile({ time_to_shortlist_s: 113 }).value).toBe('1 min 53 s');
  });
});
