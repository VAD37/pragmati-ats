// API calls of the Import CVs drawer. Shapes: docs/ux/v2-api.md "Imports".
import { get, post } from './api';
import type { Batch, ImportKey, ImportSource, ImportStarted } from './types.imports';

const j = (id: string) => `/api/jobs/${encodeURIComponent(id)}`;
export const importsApi = {
  sources: (id: string) => get<ImportSource[]>(`${j(id)}/import-sources`),
  start: (id: string, source: ImportKey, limit?: number) => post<ImportStarted>(`${j(id)}/import`, { source, ...(limit ? { limit } : {}) }),
  batches: (id: string) => get<Batch[]>(`${j(id)}/batches`),
};
