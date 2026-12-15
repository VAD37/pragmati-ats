// Types for group I (Inspector, Shared core). The shape of GET /api/core/manifest (scripts/shared_core.py report).
export interface CoreReport {
  method?: string;
  axes: { axis: string; capabilities?: number; core_pct: number; adapter_pct: number; config_pct: number; carbon_pct?: number; silico_pct?: number }[];
  total_capabilities?: number;
  total_core_pct: number; total_adapter_pct?: number; total_config_pct?: number; total_carbon_pct?: number; total_silico_pct?: number;
  capabilities?: { id: string; name: string; axis: string; class: 'core' | 'adapter' | 'config'; tenant: string | null; evidence: string[] }[];
  loc_view?: { axes: { axis: string; loc: number; core_pct: number; adapter_pct: number; config_pct: number }[]; total_loc: number; total_core_pct: number };
  target?: { low: number; high: number; in_range: boolean };
}
