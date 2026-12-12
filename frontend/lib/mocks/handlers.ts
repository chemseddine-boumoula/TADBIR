/**
 * Illustrative mock layer used only when NEXT_PUBLIC_USE_MOCKS=true.
 * Fixtures are real responses captured from the TADBIR backend's seeded demo
 * dataset (SIMULATED values). They are NOT measurements. Mock mode never
 * computes water quantities: it returns captured responses unchanged.
 */
import { ApiError } from '../api'
import type {
  AiModel,
  AllocationComparison,
  AllocationInput,
  AssetList,
  Decision,
  DecisionInput,
  DecisionList,
  Demand,
  DatasetImportResult,
  DatasetStage,
  DatasetUpload,
  ObservationList,
  Overview,
  OverviewLayer,
  Scenario,
  ScenarioInput,
  WilayaList,
  WilayaProfile,
} from '../types'
import raw from './fixtures.json'

const fx = raw as unknown as {
  wilayas: WilayaList
  profiles: Record<string, WilayaProfile>
  demand: Record<string, Demand>
  assets: AssetList
  overview: Record<OverviewLayer, Overview>
  observations: ObservationList
  aiModel: AiModel
  scenarioRun: Scenario
  allocation: AllocationComparison
  allocationMissing: AllocationComparison
  decision: Decision
  upload: DatasetUpload
  stage: DatasetStage
  import: DatasetImportResult
}

const delay = (ms = 250) => new Promise((r) => setTimeout(r, ms))

const scenarios = new Map<number, Scenario>()
let scenarioSeq = 1
const decisions: Decision[] = [fx.decision]
let decisionSeq = 2

export async function getWilayas() {
  await delay()
  return fx.wilayas
}

export async function getOverview(layer: OverviewLayer) {
  await delay()
  return fx.overview[layer]
}

export async function getWilaya(code: string) {
  await delay()
  const p = fx.profiles[code]
  if (!p) throw new ApiError(404, 'NOT_FOUND', `Wilaya ${code} not found`)
  return p
}

export async function getAssets(wilaya?: string): Promise<AssetList> {
  await delay()
  const items = wilaya
    ? fx.assets.items.filter((a) => a.host_wilaya_code === wilaya || a.service_shares.some((s) => s.wilaya_code === wilaya))
    : fx.assets.items
  return { total: items.length, wilaya: wilaya ?? null, role: null, items }
}

export async function getDemand(wilaya: string): Promise<Demand> {
  await delay()
  return (
    fx.demand[wilaya] ?? {
      wilaya_code: wilaya,
      period_from: null,
      period_to: null,
      unit: 'Mm3',
      total_mm3: null,
      sector_totals: { industry: null, services: null, agriculture: null },
      months_count: 0,
      missing_months_count: 0,
      status_badges: [],
      items: [],
    }
  )
}

export async function getObservations(assetId: number, variable?: string): Promise<ObservationList> {
  await delay()
  const items = fx.observations.items.filter((o) => o.asset_id === assetId && (!variable || o.variable === variable))
  return { total: items.length, asset_id: assetId, variable: variable ?? null, items }
}

export async function createScenario(input: ScenarioInput): Promise<Scenario> {
  await delay()
  const id = scenarioSeq++
  const now = new Date().toISOString()
  const s: Scenario = {
    id,
    name: input.name,
    description: input.description ?? null,
    scope_type: input.scope_type,
    scope_wilayas: input.wilaya_codes,
    period_from: input.period_from,
    period_to: input.period_to,
    inflow_case: input.inflow_case,
    sector_demand_pct_changes: input.sector_demand_pct_changes,
    loss_fraction: input.loss_fraction,
    extra_supply_mm3: input.extra_supply_mm3,
    supply_cut_mm3: input.supply_cut_mm3,
    dataset_file_id: input.dataset_file_id ?? null,
    ai_inference_id: input.ai_inference_id ?? null,
    run_status: 'DRAFT',
    created_at: now,
    updated_at: null,
    results: null,
  }
  scenarios.set(id, s)
  return s
}

export async function runScenario(id: number): Promise<Scenario> {
  await delay(900)
  const s = scenarios.get(id)
  if (!s) throw new ApiError(404, 'NOT_FOUND', `Scenario ${id} not found`)
  const ran: Scenario = { ...s, run_status: 'COMPLETED', updated_at: new Date().toISOString(), results: fx.scenarioRun.results }
  scenarios.set(id, ran)
  return ran
}

export async function getScenario(id: number): Promise<Scenario> {
  await delay()
  const s = scenarios.get(id)
  if (!s) throw new ApiError(404, 'NOT_FOUND', `Scenario ${id} not found`)
  return s
}

export async function compareAllocations(input: AllocationInput): Promise<AllocationComparison> {
  await delay(600)
  const profile = fx.profiles[input.wilaya_code]
  if (!profile) throw new ApiError(404, 'NOT_FOUND', `Wilaya ${input.wilaya_code} not found`)
  const hasData = fx.wilayas.items.find((w) => w.code === input.wilaya_code)?.data_available
  if (!hasData) return { ...fx.allocationMissing, wilaya_code: input.wilaya_code, scenario_id: input.scenario_id ?? null }
  return { ...fx.allocation, wilaya_code: input.wilaya_code, scenario_id: input.scenario_id ?? null }
}

export async function recordDecision(input: DecisionInput): Promise<Decision> {
  await delay(500)
  const d: Decision = {
    id: decisionSeq++,
    wilaya_code: input.wilaya_code,
    scenario_id: input.scenario_id ?? null,
    allocation_run_id: input.allocation_run_id ?? null,
    title: input.title,
    chosen_method: input.chosen_method ?? null,
    rationale: input.rationale,
    decided_by: input.decided_by,
    decision_status: input.decision_status,
    effective_period_from: input.effective_period_from ?? null,
    effective_period_to: input.effective_period_to ?? null,
    effective_period_start: input.effective_period_from ? `${input.effective_period_from}-01` : null,
    effective_period_end: null,
    created_at: new Date().toISOString(),
  }
  decisions.unshift(d)
  return d
}

export async function getDecisions(wilaya?: string): Promise<DecisionList> {
  await delay()
  const items = wilaya ? decisions.filter((d) => d.wilaya_code === wilaya) : decisions
  return { total: items.length, items }
}

export async function getAiModel() {
  await delay()
  return fx.aiModel
}

export async function uploadDataset(file: File, onProgress?: (pct: number) => void): Promise<DatasetUpload> {
  for (const p of [20, 55, 85, 100]) {
    await delay(120)
    onProgress?.(p)
  }
  return { ...fx.upload, original_filename: file.name, size_bytes: file.size }
}

export async function stageDataset(_id: number, _mapping?: Record<string, string>): Promise<DatasetStage> {
  await delay(500)
  return fx.stage
}

export async function importDataset(_id: number): Promise<DatasetImportResult> {
  await delay(500)
  return fx.import
}
