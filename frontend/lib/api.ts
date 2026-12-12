/**
 * The ONLY module that talks to the TADBIR backend.
 * - NEXT_PUBLIC_USE_MOCKS=true  -> illustrative fixtures (lib/mocks/handlers.ts)
 * - NEXT_PUBLIC_USE_MOCKS=false -> FastAPI at NEXT_PUBLIC_API_URL + /api/v1
 */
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
  ApiErrorBody,
} from './types'

export const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === 'true'
const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')
const BASE = `${API_URL}/api/v1`

export class ApiError extends Error {
  status: number
  code: string
  details: { field?: string; issue?: string }[]
  constructor(status: number, code: string, message: string, details: { field?: string; issue?: string }[] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

async function parseError(res: Response): Promise<ApiError> {
  let body: Partial<ApiErrorBody> & { detail?: unknown } = {}
  try {
    body = await res.json()
  } catch {
    /* non-JSON error body */
  }
  if (body.error) return new ApiError(res.status, body.error.code, body.error.message, body.error.details ?? [])
  const detail = typeof body.detail === 'string' ? body.detail : `Request failed (${res.status})`
  return new ApiError(res.status, 'HTTP_ERROR', detail)
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...(init?.body && !(init.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
    })
  } catch {
    throw new ApiError(0, 'NETWORK', `The TADBIR service at ${API_URL} could not be reached.`)
  }
  if (!res.ok) throw await parseError(res)
  return (await res.json()) as T
}

function qs(params: Record<string, string | number | null | undefined>): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== '') p.set(k, String(v))
  const s = p.toString()
  return s ? `?${s}` : ''
}

async function mocks() {
  return import('./mocks/handlers')
}

export const api = {
  async getWilayas(): Promise<WilayaList> {
    if (USE_MOCKS) return (await mocks()).getWilayas()
    return request('/wilayas')
  },
  async getOverview(layer: OverviewLayer): Promise<Overview> {
    if (USE_MOCKS) return (await mocks()).getOverview(layer)
    return request(`/overview${qs({ layer })}`)
  },
  async getWilaya(code: string): Promise<WilayaProfile> {
    if (USE_MOCKS) return (await mocks()).getWilaya(code)
    return request(`/wilayas/${code}`)
  },
  async getAssets(wilaya?: string, role?: 'hosted' | 'serving'): Promise<AssetList> {
    if (USE_MOCKS) return (await mocks()).getAssets(wilaya)
    return request(`/assets${qs({ wilaya, role })}`)
  },
  async getDemand(wilaya: string, from?: string, to?: string): Promise<Demand> {
    if (USE_MOCKS) return (await mocks()).getDemand(wilaya)
    return request(`/demand${qs({ wilaya, from, to })}`)
  },
  async getObservations(assetId: number, variable?: string): Promise<ObservationList> {
    if (USE_MOCKS) return (await mocks()).getObservations(assetId, variable)
    return request(`/observations${qs({ asset_id: assetId, variable })}`)
  },
  async createScenario(input: ScenarioInput): Promise<Scenario> {
    if (USE_MOCKS) return (await mocks()).createScenario(input)
    return request('/scenarios', { method: 'POST', body: JSON.stringify(input) })
  },
  async runScenario(id: number): Promise<Scenario> {
    if (USE_MOCKS) return (await mocks()).runScenario(id)
    return request(`/scenarios/${id}/run`, { method: 'POST' })
  },
  async getScenario(id: number): Promise<Scenario> {
    if (USE_MOCKS) return (await mocks()).getScenario(id)
    return request(`/scenarios/${id}`)
  },
  async compareAllocations(input: AllocationInput): Promise<AllocationComparison> {
    if (USE_MOCKS) return (await mocks()).compareAllocations(input)
    return request('/allocations/compare', { method: 'POST', body: JSON.stringify(input) })
  },
  async recordDecision(input: DecisionInput): Promise<Decision> {
    if (USE_MOCKS) return (await mocks()).recordDecision(input)
    return request('/decisions', { method: 'POST', body: JSON.stringify(input) })
  },
  async getDecisions(wilaya?: string): Promise<DecisionList> {
    if (USE_MOCKS) return (await mocks()).getDecisions(wilaya)
    return request(`/decisions${qs({ wilaya })}`)
  },
  async getAiModel(): Promise<AiModel> {
    if (USE_MOCKS) return (await mocks()).getAiModel()
    return request('/ai/model')
  },

  /** Multipart upload with progress (XHR is used because fetch has no upload progress). */
  uploadDataset(file: File, category: string, onProgress?: (pct: number) => void): Promise<DatasetUpload> {
    if (USE_MOCKS) return mocks().then((m) => m.uploadDataset(file, onProgress))
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${BASE}/datasets/upload`)
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) onProgress?.(Math.round((e.loaded / e.total) * 100))
      }
      xhr.onerror = () => reject(new ApiError(0, 'NETWORK', `The TADBIR service at ${API_URL} could not be reached.`))
      xhr.onload = () => {
        let body: unknown = null
        try {
          body = JSON.parse(xhr.responseText)
        } catch {
          /* ignore */
        }
        if (xhr.status >= 200 && xhr.status < 300) return resolve(body as DatasetUpload)
        const e = (body as Partial<ApiErrorBody> | null)?.error
        reject(new ApiError(xhr.status, e?.code ?? 'HTTP_ERROR', e?.message ?? `Upload failed (${xhr.status})`, e?.details ?? []))
      }
      const form = new FormData()
      form.append('file', file)
      form.append('category', category)
      xhr.send(form)
    })
  },
  async stageDataset(id: number, columnMapping?: Record<string, string>): Promise<DatasetStage> {
    if (USE_MOCKS) return (await mocks()).stageDataset(id, columnMapping)
    return request(`/datasets/${id}/stage`, { method: 'POST', body: JSON.stringify(columnMapping ? { column_mapping: columnMapping } : {}) })
  },
  async importDataset(id: number, opts: { import_valid_only: boolean; skip_duplicates: boolean }): Promise<DatasetImportResult> {
    if (USE_MOCKS) return (await mocks()).importDataset(id)
    return request(`/datasets/${id}/import`, { method: 'POST', body: JSON.stringify(opts) })
  },
}
