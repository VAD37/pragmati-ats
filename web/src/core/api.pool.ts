// API calls owned by the pool group: the shared talent pool, who exists, where they were ranked, who is locked.
import { get } from './api';
import type { PoolPage, PoolQuery } from './types.pool';

export const poolApi = {
  /** GET /api/pool?q=&pod=&status=&limit=&offset= */
  list: (query: PoolQuery = {}) => {
    const p = new URLSearchParams();
    Object.entries(query).forEach(([k, v]) => { if (v !== undefined && v !== '' && v !== null) p.set(k, String(v)); });
    const s = p.toString();
    return get<PoolPage>(`/api/pool${s ? `?${s}` : ''}`);
  },
};
