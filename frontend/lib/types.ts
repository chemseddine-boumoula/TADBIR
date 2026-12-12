// Types mirror the real FastAPI responses (contracts/openapi.json in the TADBIR repository).

export type Sector = 'industry' | 'services' | 'agriculture'
export const SECTORS: Sector[] = ['industry', 'services', 'agriculture']

export type DataStatus = 'OBSERVED' | 'ESTIMATED' | 'SIMULATED' | 'FORECAST'
export type DataQuality = 'high' | 'medium' | 'low' | 'unknown'

export type SectorMap = Record<Sector, number | null>

export interface ApiErrorBody {
  error: { code: string; message: string; details?: { field?: string; issue?: string }[] }
}

export interface NationalSummary {
  unique_asset_count: number
  total_hosted_capacity_mm3: number | null
  total_hosted_storage_mm3: number | null
  total_served_volume_mm3: number | null
  total_latest_demand_mm3: number | null
  national_coverage_pct: number | null
  total_transfer_gross_mm3: number | null
  total_transfer_loss_mm3: number | null
  wilayas_total: number
  wilayas_with_data: number
  wilayas_missing_data: number
}

export interface WilayaListItem {
  code: string
  name_en: string
  name_fr: string
  region: string | null
  hosted_asset_count: number
  served_asset_count: number
  hosted_capacity_mm3: number | null
  hosted_storage_mm3: number | null
  served_volume_mm3: number | null
  latest_demand_mm3: number | null
  coverage_pct: number | null
  status_badges: DataStatus[]
  data_available: boolean
}

export interface WilayaList {
  total: number
  items: WilayaListItem[]
}

export type OverviewLayer = 'coverage' | 'storage' | 'demand' | 'assets'

export interface OverviewWilaya {
  code: string
  name_en: string
  name_fr: string
  region: string | null
  layer_value: number | null
  coverage_pct: number | null
  hosted_storage_mm3: number | null
  served_volume_mm3: number | null
  demand_mm3: number | null
  hosted_asset_count: number
  served_asset_count: number
  status_badges: DataStatus[]
  missing: boolean
}

export interface Overview {
  layer: OverviewLayer
  unit: string
  national: NationalSummary
  status_badges: DataStatus[]
  wilayas: OverviewWilaya[]
}

export interface ServiceShare {
  wilaya_code: string
  period_start: string
  period_end: string
  service_share: number
  status: DataStatus
  quality: DataQuality
}

export interface Asset {
  id: number
  code: string
  name: string
  asset_type: string
  host_wilaya_code: string
  latitude: number | null
  longitude: number | null
  design_capacity_mm3: number | null
  unit: string
  operational_status: string
  status: DataStatus
  quality: DataQuality
  source_id: number | null
  latest_storage_mm3: number | null
  latest_production_mm3: number | null
  latest_release_mm3: number | null
  reservoir: {
    total_capacity_mm3: number | null
    dead_storage_mm3: number | null
    usable_capacity_mm3: number | null
    initial_storage_mm3: number | null
    evaporation_rate_monthly: number | null
  } | null
  service_shares: ServiceShare[]
}

export interface ServedAsset {
  asset_id: number
  code: string
  name: string
  asset_type: string
  host_wilaya_code: string
  service_share: number
  served_volume_mm3: number | null
  unit: string
  status: DataStatus
  quality: DataQuality
}

export interface Transfer {
  [key: string]: unknown
}

export interface WilayaProfile {
  code: string
  name_en: string
  name_fr: string
  name_ar: string | null
  region: string | null
  area_km2: number | null
  population: number | null
  centroid_lat: number | null
  centroid_lon: number | null
  geometry_status: string
  resources: {
    hosted_asset_count: number
    served_asset_count: number
    hosted_capacity_mm3: number | null
    hosted_storage_mm3: number | null
    served_volume_mm3: number | null
    transfer_in_mm3: number | null
    transfer_out_mm3: number | null
    net_transfer_mm3: number | null
    effective_available_supply_mm3: number | null
    unit: string
  }
  latest_demand: {
    period_start: string
    period_end: string
    total_mm3: number | null
    unit: string
    by_sector: SectorMap
    status: DataStatus
    quality: DataQuality
  } | null
  coverage_pct: number | null
  hosted_assets: Asset[]
  served_assets: ServedAsset[]
  transfers: Transfer[]
  status_badges: DataStatus[]
}

export interface AssetList {
  total: number
  wilaya: string | null
  role: string | null
  items: Asset[]
}

export interface DemandItem {
  period: string
  period_start: string
  period_end: string
  total_mm3: number | null
  unit: string
  by_sector: SectorMap
  status: DataStatus
  quality: DataQuality
  source_ids: number[]
  missing: boolean
}

export interface Demand {
  wilaya_code: string
  period_from: string | null
  period_to: string | null
  unit: string
  total_mm3: number | null
  sector_totals: SectorMap
  months_count: number
  missing_months_count: number
  status_badges: DataStatus[]
  items: DemandItem[]
}

export interface Observation {
  id: number
  asset_id: number
  asset_code: string
  variable: string
  period_start: string
  period_end: string
  value: number | null
  unit: string
  original_value: number | null
  original_unit: string | null
  status: DataStatus
  quality: DataQuality
  source_id: number | null
  source_name: string | null
  source_note: string | null
}

export interface ObservationList {
  total: number
  asset_id: number | null
  variable: string | null
  items: Observation[]
}

export type InflowCase = 'low' | 'central' | 'high'
export type ScopeType = 'wilaya' | 'group' | 'national'

export interface ScenarioInput {
  name: string
  description?: string | null
  scope_type: ScopeType
  wilaya_codes: string[]
  period_from: string
  period_to: string
  inflow_case: InflowCase
  sector_demand_pct_changes: Partial<Record<Sector, number>>
  loss_fraction: number
  extra_supply_mm3: number
  supply_cut_mm3: number
  dataset_file_id?: number | null
  ai_inference_id?: number | null
}

export interface ScenarioTotals {
  total_supply_mm3: number | null
  total_demand_mm3: number | null
  total_shortage_mm3: number | null
  end_storage_mm3: number | null
  coverage_pct: number | null
}

export interface ScenarioMonthly {
  period: string
  period_start: string
  period_end: string
  baseline_supply_mm3: number | null
  baseline_demand_mm3: number | null
  baseline_storage_mm3: number | null
  scenario_supply_mm3: number | null
  scenario_demand_mm3: number | null
  scenario_storage_mm3: number | null
  storage_low_mm3: number | null
  storage_central_mm3: number | null
  storage_high_mm3: number | null
  shortage_mm3: number | null
  coverage_pct: number | null
  industry_demand_mm3: number | null
  services_demand_mm3: number | null
  agriculture_demand_mm3: number | null
}

export interface ScenarioResults {
  unit: string
  baseline: ScenarioTotals
  scenario: ScenarioTotals
  storage_range: { low_end_mm3: number | null; central_end_mm3: number | null; high_end_mm3: number | null }
  shortage: { total_shortage_mm3: number | null; baseline_shortage_mm3: number | null; delta_shortage_mm3: number | null }
  sector_effects: Record<Sector, { baseline_mm3: number | null; scenario_mm3: number | null; delta_mm3: number | null; pct_change: number | null }>
  depletion_window: { months: number | null; calculable: boolean }
  data_provenance: {
    source_ids: number[]
    dataset_file_id: number | null
    ai_inference_id: number | null
    wilayas_covered: string[]
    wilayas_missing_data: string[]
    note: string | null
  }
  status_badges: DataStatus[]
  monthly: ScenarioMonthly[]
}

export type RunStatus = 'DRAFT' | 'RUNNING' | 'COMPLETED' | 'FAILED' | string

export interface Scenario {
  id: number
  name: string
  description: string | null
  scope_type: ScopeType
  scope_wilayas: string[]
  period_from: string
  period_to: string
  inflow_case: InflowCase
  sector_demand_pct_changes: Partial<Record<Sector, number>>
  loss_fraction: number
  extra_supply_mm3: number
  supply_cut_mm3: number
  dataset_file_id: number | null
  ai_inference_id: number | null
  run_status: RunStatus
  created_at: string
  updated_at: string | null
  results: ScenarioResults | null
}

export type AllocationMethod = 'proportional' | 'strict_priority' | 'optimized'

export interface SectorAllocation {
  sector: Sector
  demand_mm3: number | null
  delivered_mm3: number | null
  unmet_mm3: number | null
  coverage_pct: number | null
}

export interface AllocationResult {
  method: AllocationMethod
  feasible: boolean
  supply_total_mm3: number | null
  total_demand_mm3: number | null
  total_delivered_mm3: number | null
  total_unmet_mm3: number | null
  worst_served_coverage_pct: number | null
  binding_constraints: string[]
  simulation_status: DataStatus
  sectors: Record<Sector, SectorAllocation>
}

export interface AllocationComparison {
  allocation_run_id: number | null
  wilaya_code: string | null
  scenario_id: number | null
  period_from: string | null
  period_to: string | null
  unit: string
  available_supply_mm3: number | null
  demands_mm3: SectorMap | null
  missing_data: boolean
  missing_fields: string[]
  methods_compared: AllocationMethod[]
  status_badges: DataStatus[]
  results: AllocationResult[]
  created_at: string | null
}

export interface AllocationInput {
  wilaya_code: string
  scenario_id?: number | null
  period_from?: string | null
  period_to?: string | null
  methods?: AllocationMethod[]
  priority_order?: Sector[] | null
}

export type DecisionStatus = 'DRAFT' | 'APPROVED' | 'REJECTED' | string

export interface DecisionInput {
  wilaya_code: string
  scenario_id?: number | null
  allocation_run_id?: number | null
  title: string
  chosen_method?: AllocationMethod | null
  rationale: string
  decided_by: string
  decision_status: DecisionStatus
  effective_period_from?: string | null
  effective_period_to?: string | null
}

export interface Decision {
  id: number
  wilaya_code: string
  scenario_id: number | null
  allocation_run_id: number | null
  title: string
  chosen_method: AllocationMethod | null
  rationale: string
  decided_by: string
  decision_status: DecisionStatus
  effective_period_from: string | null
  effective_period_to: string | null
  effective_period_start: string | null
  effective_period_end: string | null
  created_at: string
}

export interface DecisionList {
  total: number
  items: Decision[]
}

export interface AiModel {
  model_name: string
  model_version: string
  adapter_type: string
  available: boolean
  status: string
  description: string
  supported_targets: string[]
  unit: string
  min_samples_required: number
  scope_note: string
}

export interface DatasetRow {
  id: number
  row_number: number
  wilaya_code: string | null
  asset_code: string | null
  period_raw: string | null
  period_start: string | null
  period_end: string | null
  variable: string | null
  original_variable: string | null
  value_canonical: number | null
  unit_canonical: string | null
  original_value: number | null
  original_unit: string | null
  status: DataStatus | null
  source_note: string | null
  is_valid: boolean
  validation_error: string | null
  is_duplicate: boolean
  is_imported: boolean
}

export interface DatasetUpload {
  id: number
  filename: string
  original_filename: string
  category: string
  sha256: string
  size_bytes: number
  encoding: string
  delimiter: string
  upload_status: string
  source_id: number | null
  row_count: number
  detected_headers: string[]
  required_fields: string[]
  optional_fields: string[]
  suggested_mapping: Record<string, string>
  created_at: string
}

export interface DatasetStage {
  id: number
  category: string
  upload_status: string
  row_count: number
  valid_row_count: number
  error_row_count: number
  duplicate_row_count: number
  importable_row_count: number
  column_mappings: { canonical_field: string; source_column: string }[]
  rows: DatasetRow[]
}

export interface DatasetImportResult {
  id: number
  category: string
  upload_status: string
  source_id: number | null
  imported_count: number
  skipped_duplicate_count: number
  skipped_invalid_count: number
  imported_at: string
}

export type DatasetCategory = 'sector_demand' | 'observations' | string
