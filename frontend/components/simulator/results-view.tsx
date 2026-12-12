'use client'

import dynamic from 'next/dynamic'
import { BadgeRow } from '@/components/common/badges'
import { Notice, Panel, Skeleton, Stat } from '@/components/common/states'
import { fmtMm3, fmtNum, fmtPct, NO_DATA, SECTOR_LABEL } from '@/lib/format'
import { SECTORS } from '@/lib/types'
import type { ScenarioResults, ScenarioTotals } from '@/lib/types'

const MonthlyChart = dynamic(() => import('./monthly-chart').then((m) => m.MonthlyChart), { ssr: false, loading: () => <Skeleton className="h-72 w-full" /> })

function delta(a: number | null, b: number | null): string {
  if (a === null || b === null) return NO_DATA
  const d = b - a
  return `${d > 0 ? '+' : ''}${fmtNum(d, 1)}`
}

const ROWS: { key: keyof ScenarioTotals; label: string; unit: 'mm3' | 'pct' }[] = [
  { key: 'total_supply_mm3', label: 'Supply', unit: 'mm3' },
  { key: 'total_demand_mm3', label: 'Demand', unit: 'mm3' },
  { key: 'total_shortage_mm3', label: 'Shortage (unmet demand)', unit: 'mm3' },
  { key: 'coverage_pct', label: 'Coverage', unit: 'pct' },
  { key: 'end_storage_mm3', label: 'End storage', unit: 'mm3' },
]

export function ResultsView({ results, outdated }: { results: ScenarioResults; outdated: boolean }) {
  const p = results.data_provenance
  const dw = results.depletion_window
  return (
    <div className={outdated ? 'flex flex-col gap-5 opacity-60' : 'flex flex-col gap-5'} aria-live="polite">
      {outdated && (
        <Notice tone="caution" title="Results are outdated">
          Assumptions changed after this run. Run the simulation again before using these results.
        </Notice>
      )}

      <Panel title="Scenario vs baseline" action={<BadgeRow statuses={results.status_badges} />}>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Baseline and scenario totals</caption>
            <thead className="text-left text-xs uppercase tracking-wide text-muted-foreground">
              <tr className="border-b border-border">
                <th scope="col" className="py-2 pr-3">Indicator</th>
                <th scope="col" className="py-2 pr-3 text-right">Baseline</th>
                <th scope="col" className="py-2 pr-3 text-right">Scenario</th>
                <th scope="col" className="py-2 text-right">Change</th>
              </tr>
            </thead>
            <tbody>
              {ROWS.map((r) => {
                const b = results.baseline[r.key]
                const s = results.scenario[r.key]
                const f = r.unit === 'pct' ? fmtPct : fmtMm3
                return (
                  <tr key={r.key} className="border-b border-border last:border-0">
                    <th scope="row" className="py-2 pr-3 text-left font-medium">{r.label}</th>
                    <td className="tabular py-2 pr-3 text-right">{f(b)}</td>
                    <td className="tabular py-2 pr-3 text-right font-medium">{f(s)}</td>
                    <td className="tabular py-2 text-right text-muted-foreground">{delta(b, s)}{b !== null && s !== null ? (r.unit === 'pct' ? ' pts' : ' Mm³') : ''}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <dl className="mt-4 grid gap-4 sm:grid-cols-3">
          <Stat label="Extra shortage vs baseline" value={fmtMm3(results.shortage.delta_shortage_mm3)} />
          <Stat label="Depletion window" value={dw.calculable && dw.months !== null ? `${fmtNum(dw.months, 0)} months` : 'Not calculable'} hint={dw.calculable ? undefined : 'Storage series is incomplete'} />
          <Stat
            label="End storage range"
            value={results.storage_range.central_end_mm3 === null ? NO_DATA : fmtMm3(results.storage_range.central_end_mm3)}
            hint={results.storage_range.low_end_mm3 === null ? 'No low/high range available' : `${fmtMm3(results.storage_range.low_end_mm3)} to ${fmtMm3(results.storage_range.high_end_mm3)}`}
          />
        </dl>
      </Panel>

      <Panel title="Monthly supply, demand and shortage">
        <MonthlyChart monthly={results.monthly} />
      </Panel>

      <Panel title="Sector demand effects">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Sector demand baseline vs scenario</caption>
            <thead className="text-left text-xs uppercase tracking-wide text-muted-foreground">
              <tr className="border-b border-border">
                <th scope="col" className="py-2 pr-3">Sector</th>
                <th scope="col" className="py-2 pr-3 text-right">Baseline (Mm³)</th>
                <th scope="col" className="py-2 pr-3 text-right">Scenario (Mm³)</th>
                <th scope="col" className="py-2 text-right">Change</th>
              </tr>
            </thead>
            <tbody>
              {SECTORS.map((s) => {
                const e = results.sector_effects[s]
                return (
                  <tr key={s} className="border-b border-border last:border-0">
                    <th scope="row" className="py-2 pr-3 text-left font-medium">{SECTOR_LABEL[s]}</th>
                    <td className="tabular py-2 pr-3 text-right">{fmtNum(e?.baseline_mm3)}</td>
                    <td className="tabular py-2 pr-3 text-right">{fmtNum(e?.scenario_mm3)}</td>
                    <td className="tabular py-2 text-right text-muted-foreground">{e?.pct_change == null ? NO_DATA : `${e.pct_change > 0 ? '+' : ''}${fmtNum(e.pct_change, 1)} %`}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Data provenance">
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs uppercase tracking-wide text-muted-foreground">Wilayas covered</dt>
            <dd className="mt-1">{p.wilayas_covered.length ? p.wilayas_covered.join(', ') : NO_DATA}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-muted-foreground">Wilayas missing data</dt>
            <dd className="mt-1">{p.wilayas_missing_data.length ? p.wilayas_missing_data.join(', ') : 'None'}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-muted-foreground">Sources</dt>
            <dd className="mt-1">{p.source_ids.length ? p.source_ids.map((i) => `#${i}`).join(', ') : NO_DATA}{p.dataset_file_id ? `, imported file #${p.dataset_file_id}` : ''}</dd>
          </div>
          {p.note && (
            <div>
              <dt className="text-xs uppercase tracking-wide text-muted-foreground">Note</dt>
              <dd className="mt-1 text-muted-foreground">{p.note}</dd>
            </div>
          )}
        </dl>
      </Panel>
    </div>
  )
}
