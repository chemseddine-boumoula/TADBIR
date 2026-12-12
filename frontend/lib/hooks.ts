'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import type { AllocationInput, DecisionInput, OverviewLayer, ScenarioInput } from './types'

export const useWilayas = () => useQuery({ queryKey: ['wilayas'], queryFn: api.getWilayas, staleTime: 5 * 60_000 })

export const useOverview = (layer: OverviewLayer) =>
  useQuery({ queryKey: ['overview', layer], queryFn: () => api.getOverview(layer), staleTime: 60_000 })

export const useWilaya = (code: string | null) =>
  useQuery({ queryKey: ['wilaya', code], queryFn: () => api.getWilaya(code as string), enabled: !!code })

export const useAssets = (wilaya?: string) =>
  useQuery({ queryKey: ['assets', wilaya ?? 'all'], queryFn: () => api.getAssets(wilaya) })

export const useDemand = (wilaya: string | null) =>
  useQuery({ queryKey: ['demand', wilaya], queryFn: () => api.getDemand(wilaya as string), enabled: !!wilaya })

export const useObservations = (assetId: number | null, variable?: string) =>
  useQuery({
    queryKey: ['observations', assetId, variable ?? 'all'],
    queryFn: () => api.getObservations(assetId as number, variable),
    enabled: assetId !== null,
  })

export const useScenario = (id: number | null) =>
  useQuery({ queryKey: ['scenario', id], queryFn: () => api.getScenario(id as number), enabled: id !== null })

export const useCreateScenario = () => useMutation({ mutationFn: (input: ScenarioInput) => api.createScenario(input) })

export function useRunScenario() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api.runScenario(id),
    onSuccess: (s) => qc.setQueryData(['scenario', s.id], s),
  })
}

export const useCompareAllocations = () => useMutation({ mutationFn: (input: AllocationInput) => api.compareAllocations(input) })

export const useDecisions = (wilaya?: string) =>
  useQuery({ queryKey: ['decisions', wilaya ?? 'all'], queryFn: () => api.getDecisions(wilaya) })

export function useRecordDecision() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (input: DecisionInput) => api.recordDecision(input),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['decisions'] }),
  })
}

export const useAiModel = () => useQuery({ queryKey: ['ai-model'], queryFn: api.getAiModel, staleTime: 5 * 60_000 })

export const useUploadDataset = () =>
  useMutation({
    mutationFn: (v: { file: File; category: string; onProgress?: (pct: number) => void }) =>
      api.uploadDataset(v.file, v.category, v.onProgress),
  })

export const useStageDataset = () =>
  useMutation({ mutationFn: (v: { id: number; mapping?: Record<string, string> }) => api.stageDataset(v.id, v.mapping) })

export const useImportDataset = () =>
  useMutation({
    mutationFn: (v: { id: number; import_valid_only: boolean; skip_duplicates: boolean }) =>
      api.importDataset(v.id, { import_valid_only: v.import_valid_only, skip_duplicates: v.skip_duplicates }),
  })
