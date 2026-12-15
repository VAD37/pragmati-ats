import { beforeEach, describe, expect, it } from 'vitest';
import { jobsApi } from '../core/api.jobs';
import { draftFrom } from './jobs';
import { resetJobSource } from './jobSource';

describe('job source (mock)', () => {
  beforeEach(() => { localStorage.setItem('mock_tenant', 'default'); resetJobSource(); });
  it('lists open requisitions with one already imported, and imports a ref once', async () => {
    const l = await jobsApi.source();
    expect(l.name).toBe('PeopleCore');
    expect(l.items.length).toBeGreaterThanOrEqual(6);
    expect(l.items.filter((i) => i.imported_job_id).length).toBe(1);
    const ref = l.items[0].ref;
    const it = await jobsApi.sourceItem(ref);
    expect(it.budget?.currency).toBe('VND');
    const criteria = { ...draftFrom(it.text, true).criteria, title: it.title };
    const job = await jobsApi.create({ title: it.title, unit: it.unit, criteria, source_ref: ref });
    expect(job.source_ref).toBe(ref);
    await expect(jobsApi.create({ title: it.title, criteria, source_ref: ref })).rejects.toMatchObject({ status: 409 });
    expect((await jobsApi.source()).items.find((i) => i.ref === ref)?.imported_job_id).toBe(job.id);
  });
  it('silico: demands with a start date, no budget', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    const l = await jobsApi.source();
    expect(l.name).toBe('Bench ERP');
    expect(l.items.every((i) => !i.budget && i.start_date)).toBe(true);
  });
});
