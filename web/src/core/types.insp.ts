// Types for group I (Inspector, Shared core). The shape of GET /api/core/manifest (scripts/shared_core.py report).
export interface CoreReport {
  method?: string;
  /** Each axis also carries one `<tenant>_pct` per tenant the manifest names. */
  axes: { axis: string; capabilities?: number; core_pct: number; adapter_pct: number; config_pct: number; [tenantPct: `${string}_pct`]: number | undefined }[];
  total_capabilities?: number;
  /** Plus one `total_<tenant>_pct` per tenant the manifest names. */
  total_core_pct: number; total_adapter_pct?: number; total_config_pct?: number; [totalTenantPct: `total_${string}_pct`]: number | undefined;
  capabilities?: { id: string; name: string; axis: string; class: 'core' | 'adapter' | 'config'; tenant: string | null; evidence: string[] }[];
  loc_view?: { axes: { axis: string; loc: number; core_pct: number; adapter_pct: number; config_pct: number }[]; total_loc: number; total_core_pct: number };
  target?: { low: number; high: number; in_range: boolean };
}
