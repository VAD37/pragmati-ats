import { describe, expect, it } from 'vitest';
import { yearsOf, yearsRe } from './util.list';
import type { ListRow } from './types.list';

const row = (reason: string) => ({ reason } as ListRow);

describe('years of experience: one figure', () => {
  it('reads the scorer\'s relevant years with one decimal, not a number inside a must-have text', () => {
    const reason = '87 · A · 2/3 must-haves (no 5 years of Java) · 16.4 years Credit risk (8 asked) · 4/5 skills · 1/2 nice-to-haves · claims 12 years, dated roles show 9';
    expect(yearsOf(row(reason))).toBe(16.4);
    expect(yearsOf(row('Needs OCR or human read'))).toBeNull();
  });
  it('reads the same figure from the part detail the evidence and reviewer pages use', () => {
    expect(yearsRe.exec('16.4 years (8 asked)')?.slice(1)).toEqual(['16.4', '8']);
  });
});
