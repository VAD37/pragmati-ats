import { beforeEach, describe, expect, it } from 'vitest';
import { api } from '../core/api';

describe('api (mock)', () => {
  beforeEach(() => localStorage.setItem('mock_tenant', 'default'));
  it('returns tenant config with flags', async () => {
    const t = await api.tenant();
    expect(t.ui.shellLayout).toBe('rail');
    expect(t.cost.cold_batch_modal_usd).toBe(0.25);
  });
  it('ranks by score descending and re-weights at $0', async () => {
    const a = await api.ranked('job-1');
    expect(a.cost_usd).toBe(0);
    const scores = a.rows.map((r) => r.score);
    expect([...scores].sort((x, y) => y - x)).toEqual(scores);
    const b = await api.ranked('job-1', { w_must: 0, w_years: 100, w_skills: 0, w_nice: 0 });
    expect(b.rows[0].cv_id).toBeTruthy();
  });
  it('estimates a cold batch as modal on carbon-style config', async () => {
    expect((await api.estimate('job-1', 120)).modal).toBe(true);
  });
  it('silico tenant has no cost modal and top nav', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    const t = await api.tenant();
    expect(t.ui.shellLayout).toBe('topnav');
    expect(t.cost.cold_batch_modal_usd).toBeNull();
    expect((await api.estimate('job-1', 120)).modal).toBe(false);
  });
  it('shortlist, link and guest round trip; revoke gives 410', async () => {
    const sl = await api.createShortlist('job-1', ['cv-01', 'cv-02']);
    const link = await api.createLink(sl.id, 72, true);
    const g = await api.guest(link.token);
    expect(g.profiles.length).toBe(2);
    await api.revokeLink(link.id);
    await expect(api.guest(link.token)).rejects.toMatchObject({ status: 410 });
  });
});
