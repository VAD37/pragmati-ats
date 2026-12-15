import { beforeEach, describe, expect, it } from 'vitest';
import { importsApi } from '../core/api.imports';

describe('imports (mock api)', () => {
  beforeEach(() => localStorage.setItem('mock_tenant', 'silico'));
  it('lists the sources by config, imports once, and the batch reads back', async () => {
    const s = await importsApi.sources('job-1');
    expect(s.map((x) => x.key)).toEqual(['upload', 'agency', 'mailbox']); // silico mock: no feed
    expect(s.find((x) => x.key === 'agency')?.waiting).toBe(30);
    const r = await importsApi.start('job-1', 'agency');
    expect(r.n).toBe(30);
    expect((await importsApi.start('job-1', 'agency')).batch_id).toBeNull();
    expect((await importsApi.sources('job-1')).find((x) => x.key === 'agency')?.waiting).toBe(0);
    const b = await importsApi.batches('job-1');
    expect(b[0].id).toBe(r.batch_id);
    expect(b.filter((x) => !x.finished_at).length).toBeGreaterThanOrEqual(1); // the seeded running batch
  });
});
