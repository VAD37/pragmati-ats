import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import { cleanup } from '@testing-library/react';
import { api, linkBlock } from '../core/api';

describe('second check (mock api)', () => {
  beforeEach(async () => { localStorage.setItem('mock_tenant', 'default'); await api.setRole('fde'); await api.reset(); });
  afterEach(cleanup);

  it('ranked rows carry second_pass; dry run estimates without starting; viewer-like role is refused', async () => {
    const r = await api.ranked('job-1');
    expect(r.rows.find((x) => x.cv_id === 'cv-01')?.second_pass).toMatchObject({ status: 'done', score: 78, disagrees: true });
    expect(r.rows.find((x) => x.cv_id === 'cv-03')?.second_pass?.status).toBe('none');
    const est = await api.secondPass('job-1', ['cv-01', 'cv-03', 'cv-04'], true);
    expect(est).toMatchObject({ n: 2, already_done: 1 });
    expect(est.estimate_usd).toBeGreaterThan(0);
    expect((await api.ranked('job-1')).rows.find((x) => x.cv_id === 'cv-03')?.second_pass?.status).toBe('none');
    await api.setRole('branch_manager');
    await expect(api.secondPass('job-1', ['cv-03'])).rejects.toMatchObject({ status: 403 });
  });

  it('the second check never changes the sort order', async () => {
    const before = (await api.ranked('job-1')).rows.map((x) => x.cv_id);
    await api.secondPass('job-1', ['cv-03', 'cv-04', 'cv-06']);
    await new Promise((r) => setTimeout(r, 700));
    const after = await api.ranked('job-1');
    expect(after.rows.map((x) => x.cv_id)).toEqual(before);
    expect(after.rows.find((x) => x.cv_id === 'cv-03')?.second_pass?.status).toBe('done');
  });

  it('the link answers 409 needs_review for a flagged CV; clear unblocks; confirmed + remove unblocks', async () => {
    const sl = await api.createShortlist('job-1', ['cv-01', 'cv-05']);
    const get = await api.shortlist(sl.id);
    expect(get.check?.status).toBe('failed');
    expect(get.check?.reasons[0]).toMatchObject({ cv_id: 'cv-05', source: 'first_pass' });
    const e = await api.createLink(sl.id, 72, false).catch((x) => x);
    expect(linkBlock(e)).toMatchObject({ needs_review: true, check: { status: 'failed' } });
    await api.reviewIntegrity('cv-05', 'confirmed', '');
    expect((await api.shortlist(sl.id)).check?.status).toBe('failed');
    await api.removeFromShortlist(sl.id, 'cv-05');
    expect((await api.shortlist(sl.id)).check?.status).toBe('passed');
    expect((await api.createLink(sl.id, 72, false)).status).toBe('active');
    const sl2 = await api.createShortlist('job-1', ['cv-05']);
    const scope = (await api.evidence('cv-05', 'job-1')).integrity?.review_scope;
    await api.reviewIntegrity('cv-05', 'cleared', '', scope);
    expect((await api.shortlist(sl2.id)).check?.status).toBe('passed');
  });

  it('pending answers 409 pending; unavailable answers 409 needs_confirm_unchecked until confirm_unchecked', async () => {
    const p = await api.createShortlist('job-1', ['cv-03']);
    expect(p.second_pass?.pending).toBe(1);
    expect(linkBlock(await api.createLink(p.id, 72, false).catch((x) => x))).toMatchObject({ pending: true });
    const u = await api.createShortlist('job-1', ['cv-01', 'cv-09'], { 'cv-09': 'Equivalent experience verified by the panel' });
    expect(linkBlock(await api.createLink(u.id, 72, false).catch((x) => x))).toMatchObject({ needs_confirm_unchecked: true, n: 1 });
    expect((await api.createLink(u.id, 72, false, false, true)).status).toBe('active');
  });

  // The pane and send-modal walks that lived here asserted pre-v2 copy. Components: core/screens/ListParts.test.tsx; the flows belong to the evidence group.
});
