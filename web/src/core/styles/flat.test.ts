// DS §1 and §6.3: flat surfaces. No gradients and no `backdrop-filter` in any stylesheet under web/src (contract J464).
import { describe, expect, it } from 'vitest';
// @ts-ignore node builtin; the web package carries no @types/node (vitest runs this under Node)
import { readdirSync, readFileSync } from 'node:fs';

// Read from disk: the vitest config has `css: false`, so a `?raw` CSS import comes back empty.
declare const process: { cwd: () => string };
const SRC = `${process.cwd().replace(/\\/g, '/')}/src/`; // vitest runs from web/
const SHEETS: Record<string, string> = Object.fromEntries(
  (readdirSync(SRC, { recursive: true }) as string[]).map((f) => String(f).replace(/\\/g, '/')).filter((f) => f.endsWith('.css'))
    .map((f) => [`/src/${f}`, readFileSync(SRC + f, 'utf8') as string]),
);
const BANNED = /linear-gradient\(|radial-gradient\(|conic-gradient\(|backdrop-filter/;

/** One entry per allowed line, `file: exact line`, each with its reason. */
const ALLOW: Record<string, string> = {
  // A must-have dot that is half met: a hard stop at 50% draws two flat halves (fill | none), no colour blend, so it is not a gradient surface.
  '/src/core/styles/legacy.css: .mc.partial { background: linear-gradient(90deg, var(--prg-band-b-solid) 50%, transparent 50%); border-color: var(--prg-band-b-solid); }': 'half-filled dot',
};

describe('flat style lint', () => {
  it('finds the stylesheets', () => { expect(Object.keys(SHEETS).length).toBeGreaterThan(0); });
  it('no gradient or backdrop-filter outside the allowlist', () => {
    const hits = Object.entries(SHEETS).flatMap(([file, css]) => css.split(/\r?\n/).filter((l) => BANNED.test(l)).map((l) => `${file}: ${l.trim()}`));
    expect(hits.filter((h) => !(h in ALLOW))).toEqual([]);
  });
  it('every allowlist entry still matches a line (no stale exemptions)', () => {
    const lines = new Set(Object.entries(SHEETS).flatMap(([file, css]) => css.split(/\r?\n/).map((l) => `${file}: ${l.trim()}`)));
    expect(Object.keys(ALLOW).filter((k) => !lines.has(k))).toEqual([]);
  });
});
