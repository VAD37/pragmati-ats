import { beforeEach, describe, expect, it } from 'vitest';
import { api } from '../core/api';
import { poolApi } from '../core/api.pool';

describe('pool mock', () => {
  beforeEach(() => localStorage.setItem('mock_tenant', 'silico'));

  it('Silico: 48 engineers over 6 pods, the agreed lock mix', async () => {
    const p = await poolApi.list({ limit: 500 });
    expect(p.total).toBe(48);
    expect(p.items.length).toBe(48);
    expect(p.pods.map((x) => x.name)).toEqual(['US FinTech Pod', 'EU Retail Pod', 'US Health Pod', 'APAC Logistics Pod', 'Nordic Gaming Pod', 'UK Insurance Pod']);
    expect(p.counts).toEqual({ available: 40, soft_locked: 4, hard_locked: 2, placed: 2, bench: 6 });
    expect(p.items.filter((i) => i.agency_owned_until).length).toBe(3);
    expect(p.items.filter((i) => new Set(i.seen_in.map((s) => s.pod)).size >= 2).length).toBeGreaterThanOrEqual(5);
    for (const i of p.items) {
      expect(i.skills.length).toBeLessThanOrEqual(5);
      expect(i.seen_in.map((s) => s.score)).toEqual([...i.seen_in.map((s) => s.score)].sort((a, b) => b - a));
      if (i.lock.pod) expect(i.seen_in.some((s) => s.pod === i.lock.pod)).toBe(true);
    }
  });

  it('every demand a person was ranked for exists in the jobs list, under the same pod', async () => {
    const jobs = await api.jobs();
    const byId = Object.fromEntries(jobs.map((j) => [j.id, j]));
    const p = await poolApi.list({ limit: 500 });
    for (const s of p.items.flatMap((i) => i.seen_in)) expect(byId[s.job_id]?.unit).toBe(s.pod);
    for (const pod of p.pods) expect(pod.demands).toBe(jobs.filter((j) => j.unit === pod.name).length);
  });

  it('filters: status, pod and search; counts follow pod and search, not status', async () => {
    const soft = await poolApi.list({ status: 'soft_locked' });
    expect(soft.total).toBe(4);
    expect(soft.items.every((i) => i.lock.status === 'SOFT_LOCKED')).toBe(true);
    expect(soft.counts.available).toBe(40);
    const eu = await poolApi.list({ pod: 'eu-retail-pod' });
    expect(eu.total).toBeGreaterThan(0);
    expect(eu.items.every((i) => i.seen_in.some((s) => s.pod === 'EU Retail Pod') || i.lock.pod === 'EU Retail Pod')).toBe(true);
    const kafka = await poolApi.list({ q: 'kafka' });
    expect(kafka.items.every((i) => [i.role, ...i.skills].some((x) => /kafka/i.test(x)))).toBe(true);
    expect((await poolApi.list({ q: 'zzz' })).items).toEqual([]);
  });

  it('is deterministic', async () => {
    expect(JSON.stringify(await poolApi.list())).toBe(JSON.stringify(await poolApi.list()));
  });

  it('Carbon: its own named people, no pods', async () => {
    localStorage.setItem('mock_tenant', 'default');
    const p = await poolApi.list();
    expect(p.pods).toEqual([]);
    expect(p.total).toBe(24);
    expect(p.items[0].ref).toBe('Nguyen Thi Lan');
    expect(p.items.every((i) => i.seen_in.every((s) => s.pod === null))).toBe(true);
  });

  it('Silico jobs: 11 demands over the 6 pods, job-1 first', async () => {
    const jobs = await api.jobs();
    expect(jobs.length).toBe(11);
    expect(jobs[0].id).toBe('job-1');
    expect(new Set(jobs.map((j) => j.unit)).size).toBe(6);
  });
});
