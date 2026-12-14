import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import type { Page } from '@playwright/test';

export type StepResult = { id: string; title: string; ok: boolean; attempts: number; error?: string; shot?: string };

export class Walk {
  results: StepResult[] = [];
  dir: string;
  constructor(public tenant: string, public page: () => Page) {
    this.dir = join(process.cwd(), 'out', tenant);
    mkdirSync(this.dir, { recursive: true });
  }
  shotPath(name: string) { return join(this.dir, `${name}.png`); }
  async shot(name: string, page?: Page) {
    try { await (page ?? this.page()).screenshot({ path: this.shotPath(name), fullPage: false }); } catch { /* page may be gone */ }
  }
  /** Run a step; retry once; always screenshot; never throw (the walk keeps going). */
  async step(id: string, title: string, fn: () => Promise<void>) {
    let err: unknown; let attempts = 0; let first = '';
    for (attempts = 1; attempts <= 2; attempts++) {
      try { await fn(); err = undefined; break; } catch (e) { err = e; if (!first) first = String((e as Error).message ?? e).split('\n').slice(0, 4).join(' | ').slice(0, 400); }
    }
    attempts = Math.min(attempts, 2);
    const ok = !err;
    const shot = ok ? id : `${id}-FAIL`;
    await this.shot(shot);
    const r: StepResult = { id, title, ok, attempts, shot: this.shotPath(shot) };
    if (first && attempts > 1) console.log(`     attempt 1 error: ${first}`);
    if (err) r.error = String((err as Error).message ?? err).split('\n').slice(0, 6).join(' | ').slice(0, 700);
    this.results.push(r);
    console.log(`${ok ? 'PASS' : 'FAIL'} ${this.tenant} ${id} ${title}${ok && attempts > 1 ? ' (passed on retry)' : ''}${r.error ? '\n     ' + r.error : ''}`);
  }
  finish() {
    writeFileSync(join(this.dir, 'results.json'), JSON.stringify(this.results, null, 2));
    const bad = this.results.filter((r) => !r.ok);
    console.log(`\n== ${this.tenant}: ${this.results.length - bad.length}/${this.results.length} steps passed ==`);
    return bad;
  }
}
