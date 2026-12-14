import { describe, expect, it } from 'vitest';
import { bandFromScore, countdown, spanLabel, pct, usd } from './util';

describe('util', () => {
  it('maps score to band per D1', () => {
    expect([100, 80, 79, 55, 54, 30, 29, 0].map(bandFromScore)).toEqual(['A', 'A', 'B', 'B', 'C', 'C', 'D', 'D']);
  });
  it('formats span labels', () => { expect(spanLabel('p2.L14')).toBe('p.2 · L14'); expect(spanLabel('x')).toBe('x'); });
  it('formats money, percent, countdown', () => {
    expect(usd(0)).toBe('$0.00'); expect(pct(0.92)).toBe('92%');
    expect(countdown(new Date(Date.now() + 71 * 3_600_000 + 30 * 60_000).toISOString())).toMatch(/^71h/);
    expect(countdown(new Date(Date.now() - 1000).toISOString())).toBe('expired');
  });
});
