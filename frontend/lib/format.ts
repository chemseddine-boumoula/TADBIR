import type { DataQuality, DataStatus, Sector } from './types'

export const NO_DATA = 'No data'

export const SECTOR_LABEL: Record<Sector, string> = {
  industry: 'Industry',
  services: 'Services',
  agriculture: 'Agriculture',
}

export const SECTOR_COLOR: Record<Sector, string> = {
  industry: '#1D4F91',
  services: '#5B8DC9',
  agriculture: '#8FA3B8',
}

export const STATUS_LABEL: Record<DataStatus, string> = {
  OBSERVED: 'Observed',
  ESTIMATED: 'Estimated',
  SIMULATED: 'Simulated',
  FORECAST: 'Forecast',
}

export const QUALITY_LABEL: Record<DataQuality, string> = {
  high: 'High',
  medium: 'Medium',
  low: 'Low',
  unknown: 'Unknown',
}

export const METHOD_LABEL: Record<string, string> = {
  proportional: 'Proportional',
  strict_priority: 'Strict priority',
  optimized: 'Optimized',
}

export const CONSTRAINT_LABEL: Record<string, string> = {
  available_supply_cap: 'Available supply is fully used',
  demand_fully_satisfied: 'All sector demand is met',
  infeasible_constraints: 'Constraints cannot be satisfied',
  zero_available_supply: 'No available supply',
  zero_total_demand: 'No reported demand',
  supply_exhausted_at_industry: 'Supply exhausted at Industry',
  supply_exhausted_at_services: 'Supply exhausted at Services',
  supply_exhausted_at_agriculture: 'Supply exhausted at Agriculture',
}

export function constraintLabel(code: string): string {
  return CONSTRAINT_LABEL[code] ?? code.replace(/_/g, ' ')
}

/** "1 row" / "2 rows" */
export function plural(n: number, word: string): string {
  return `${n} ${n === 1 ? word : `${word}s`}`
}

export function isNum(v: unknown): v is number {
  return typeof v === 'number' && Number.isFinite(v)
}

/** Numeric value or null -> display string. Null is never rendered as zero. */
export function fmtNum(v: number | null | undefined, digits = 1): string {
  if (!isNum(v)) return NO_DATA
  return new Intl.NumberFormat('en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v)
}

export function fmtMm3(v: number | null | undefined, digits = 1): string {
  return isNum(v) ? `${fmtNum(v, digits)} Mm³` : NO_DATA
}

export function fmtPct(v: number | null | undefined, digits = 1): string {
  return isNum(v) ? `${fmtNum(v, digits)} %` : NO_DATA
}

export function fmtPeriod(from?: string | null, to?: string | null): string {
  if (!from && !to) return NO_DATA
  if (from && to && from !== to) return `${from} to ${to}`
  return (from ?? to) as string
}

export function fmtDate(iso?: string | null): string {
  if (!iso) return NO_DATA
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' }).format(d)
}

export function monthOf(isoDate: string | null | undefined): string | null {
  return isoDate ? isoDate.slice(0, 7) : null
}

export function validWilayaCode(c: string | null | undefined): c is string {
  return !!c && /^(0[1-9]|[1-5][0-9]|6[0-9])$/.test(c) && Number(c) <= 69
}
