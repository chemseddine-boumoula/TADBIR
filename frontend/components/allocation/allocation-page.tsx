'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { BadgeRow } from '@/components/common/badges'
import { EmptyPanel, ErrorPanel, Notice, Panel, Skeleton, Stat } from '@/components/common/states'
import { DecisionDialog, type DecisionKind } from './decision-dialogs'
import { useCompareAllocations, useDecisions, useScenario, useWilaya } from '@/lib/hooks'
import { METHOD_LABEL, SECTOR_LABEL, constraintLabel, fmtDate, fmtMm3, fmtPct, fmtPeriod } from '@/lib/format'
import { ScopedLink, useScope } from '@/lib/url-state'
import type { AllocationMethod, Sector } from '@/lib/types'
import { cn } from '@/lib/utils'

const SECTORS: Sector[] = ['industry', 'services', 'agriculture']
const STATUS_LABEL: Record<string, string> = { APPROVED: 'Approved (recorded)', REJECTED: 'Rejected (recorded)', DRAFT: 'Draft', SUPERSEDED: 'Superseded' }

export function AllocationPage() {
  const { wilaya, scenario } = useScope()
  const profile = useWilaya(wilaya)
  const scen = useScenario(scenario)
  const compare = useCompareAllocations()
  const [tab, setTab] = useState<'options' | 'history'>('options')
  const [selected, setSelected] = useState<AllocationMethod | null>(null)
  const [dialog, setDialog] = useState<DecisionKind | null>(null)
  const [statusFilter, setStatusFilter] = useState('')
  const ranFor = useRef<string | null>(null)

  const key = wilaya ? `${wilaya}|${scenario ?? 'baseline'}` : null
  const scenarioReady = scenario === null || scen.data !== undefined
  const scenarioIncomplete = scen.data && scen.data.run_status !== 'COMPLETED'

  function run() {
    if (!wilaya) return
    setSelected(null)
    compare.mutate({ wilaya_code: wilaya, scenario_id: scenario })
  }

  // Run the backend comparison once per (wilaya, scenario). No frontend calculation.
  useEffect(() => {
    if (!key || !scenarioReady || scenarioIncomplete || ranFor.current === key) return
    ranFor.current = key
    run()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, scenarioReady, scenarioIncomplete])

  const decisions = useDecisions(wilaya ?? undefined)
  const cmp = compare.data
  const result = cmp?.results.find((r) => r.method === selected) ?? null
  const wilayaLabel = wilaya ? (profile.data ? `${profile.data.code} ${profile.data.name_fr}` : `Wilaya ${wilaya}`) : ''
  const scenarioLabel = scenario === null ? 'Reference baseline' : scen.data ? `#${scen.data.id} ${scen.data.name}` : `Scenario #${scenario}`

  const rows = useMemo(() => (decisions.data?.items ?? []).filter((d) => !statusFilter || d.decision_status === statusFilter), [decisions.data, statusFilter])

  return (
    <div className="flex flex-col gap-5">
      <div>
        <nav aria-label="Breadcrumb" className="text-xs text-muted-foreground">Overview › Allocation{wilaya ? ` › ${wilayaLabel}` : ''}</nav>
        <h1 className="mt-1 text-2xl font-semibold">Allocation &amp; recommendations</h1>
        <p className="text-sm text-muted-foreground">Compare allocation options calculated by the TADBIR service and record the authorized human decision.</p>
      </div>

      <div role="tablist" aria-label="Allocation views" className="flex gap-1 border-b border-border">
        {([['options', 'Allocation options'], ['history', 'Decision history']] as const).map(([k, l]) => (
          <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)} className={cn('-mb-px h-10 border-b-2 px-4 text-sm font-medium', tab === k ? 'border-primary text-primary' : 'border-transparent text-muted-foreground hover:text-foreground')}>{l}</button>
        ))}
      </div>

      {tab === 'options' && (
        <>
          {!wilaya ? (
            <EmptyPanel title="Choose a wilaya to compare allocation">
              Allocation is calculated for one wilaya at a time. Select a wilaya in the <strong>Area</strong> selector above, or open one from the <ScopedLink href="/" className="text-primary underline">national overview</ScopedLink>.
            </EmptyPanel>
          ) : scenarioIncomplete ? (
            <Notice tone="caution" title="This scenario has no completed results">
              Scenario #{scenario} is {scen.data?.run_status?.toLowerCase()}. <ScopedLink href="/simulator" className="text-primary underline">Return to the Simulator</ScopedLink> to run it, or clear the scenario to use the baseline.
            </Notice>
          ) : scenario !== null && scen.isError ? (
            <ErrorPanel error={scen.error} onRetry={() => scen.refetch()} title="Could not load the selected scenario" />
          ) : compare.isPending || (!cmp && !compare.isError) ? (
            <div role="status" aria-label="Calculating allocation options" className="flex flex-col gap-3"><Skeleton className="h-24 w-full" /><Skeleton className="h-56 w-full" /></div>
          ) : compare.isError ? (
            <ErrorPanel error={compare.error} onRetry={run} title="Allocation could not be calculated" />
          ) : cmp ? (
            <>
              <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
                <span><span className="text-muted-foreground">Geography: </span><strong>{wilayaLabel}</strong></span>
                <span><span className="text-muted-foreground">Scenario: </span><strong>{scenarioLabel}</strong></span>
                <span><span className="text-muted-foreground">Period: </span><strong>{fmtPeriod(cmp.period_from, cmp.period_to)}</strong></span>
                <BadgeRow statuses={cmp.status_badges} />
                <Button className="ml-auto" onClick={run} loading={compare.isPending}>Recalculate</Button>
              </div>

              {cmp.missing_data || cmp.results.length === 0 ? (
                <Notice tone="caution" title="Not enough data to compare allocation for this wilaya">
                  The service has no {cmp.missing_fields.map((f) => f.replace(/_mm3$/, '').replace(/_/g, ' ')).join(' or ') || 'supply or demand'} data for {wilayaLabel}. No allocation is calculated and none is invented. Choose a wilaya with data, or import a dataset in the <ScopedLink href="/simulator" className="text-primary underline">Simulator</ScopedLink>.
                </Notice>
              ) : (
                <>
                  <dl className="grid grid-cols-2 gap-6 border-y border-border bg-surface px-4 py-3 md:grid-cols-4">
                    <Stat label="Available / allocable supply" value={fmtMm3(cmp.available_supply_mm3, 2)} hint="From the service, for this period" />
                    <Stat label="Total demand" value={fmtMm3(result?.total_demand_mm3 ?? cmp.results[0].total_demand_mm3, 2)} hint="Industry + Services + Agriculture" />
                    <Stat label="Delivered (selected option)" value={result ? fmtMm3(result.total_delivered_mm3, 2) : '—'} hint={result ? METHOD_LABEL[result.method] : 'Select an option below'} />
                    <Stat label="Unmet demand (selected option)" value={result ? fmtMm3(result.total_unmet_mm3, 2) : '—'} hint={result ? `Worst-served sector: ${fmtPct(result.worst_served_coverage_pct)}` : undefined} />
                  </dl>

                  <Panel title="Allocation option comparison" action={<span className="text-xs text-muted-foreground">Coverage by sector · advisory only, nothing is applied</span>}>
                    <div className="overflow-x-auto">
                      <table className="w-full min-w-[640px] text-left text-sm">
                        <thead className="text-xs uppercase text-muted-foreground">
                          <tr><th className="w-10 py-2"><span className="sr-only">Select</span></th><th className="py-2">Option</th>{SECTORS.map((s) => <th key={s} className="py-2 text-right">{SECTOR_LABEL[s]}</th>)}<th className="py-2 text-right">Unmet</th><th className="py-2 text-right">Worst served</th></tr>
                        </thead>
                        <tbody>
                          {cmp.results.map((r) => (
                            <tr key={r.method} className={cn('border-t border-border', selected === r.method && 'bg-primary-soft')}>
                              <td className="py-2"><input type="radio" name="method" aria-label={`Select ${METHOD_LABEL[r.method] ?? r.method}`} checked={selected === r.method} onChange={() => setSelected(r.method)} disabled={!r.feasible} /></td>
                              <td className="py-2 font-medium">{METHOD_LABEL[r.method] ?? r.method}{!r.feasible && <span className="ml-2 rounded border border-destructive/30 bg-destructive-soft px-1.5 text-xs text-destructive">Infeasible</span>}</td>
                              {SECTORS.map((s) => <td key={s} className="tabular py-2 text-right">{fmtPct(r.sectors[s].coverage_pct, 0)}</td>)}
                              <td className="tabular py-2 text-right">{fmtMm3(r.total_unmet_mm3, 2)}</td>
                              <td className="tabular py-2 text-right">{fmtPct(r.worst_served_coverage_pct, 0)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="mt-2 text-xs text-muted-foreground">All values are returned by the TADBIR service ({cmp.results[0]?.simulation_status?.toLowerCase()} data). TADBIR does not rank the options; choosing one is your decision.</p>
                    <p className="mt-1 text-xs text-muted-foreground">Simulation results can draw on reservoir storage; allocation options split only the supply available in the period, so unmet demand here can exceed the simulated shortage.</p>
                  </Panel>

                  {result ? (
                    <div className="grid gap-5 lg:grid-cols-[2fr_1fr]">
                      <Panel title={`Sector allocation — ${METHOD_LABEL[result.method] ?? result.method}`}>
                        <table className="w-full text-left text-sm">
                          <thead className="text-xs uppercase text-muted-foreground"><tr><th className="py-2">Sector</th><th className="py-2 text-right">Requested</th><th className="py-2 text-right">Allocated</th><th className="py-2 text-right">Coverage</th><th className="py-2 text-right">Unmet</th></tr></thead>
                          <tbody>
                            {SECTORS.map((s) => { const x = result.sectors[s]; return (
                              <tr key={s} className="border-t border-border"><td className="py-2">{SECTOR_LABEL[s]}</td><td className="tabular py-2 text-right">{fmtMm3(x.demand_mm3, 2)}</td><td className="tabular py-2 text-right">{fmtMm3(x.delivered_mm3, 2)}</td><td className="tabular py-2 text-right">{fmtPct(x.coverage_pct, 0)}</td><td className="tabular py-2 text-right">{fmtMm3(x.unmet_mm3, 2)}</td></tr>
                            ) })}
                            <tr className="border-t border-border font-medium"><td className="py-2">Total</td><td className="tabular py-2 text-right">{fmtMm3(result.total_demand_mm3, 2)}</td><td className="tabular py-2 text-right">{fmtMm3(result.total_delivered_mm3, 2)}</td><td className="py-2" /><td className="tabular py-2 text-right">{fmtMm3(result.total_unmet_mm3, 2)}</td></tr>
                          </tbody>
                        </table>
                      </Panel>
                      <Panel title="Why this allocation?">
                        <p className="text-xs font-medium uppercase text-muted-foreground">Binding constraints</p>
                        <ul className="mt-1 list-disc pl-5 text-sm">
                          {result.binding_constraints.length ? result.binding_constraints.map((c) => <li key={c}>{constraintLabel(c)}</li>) : <li>None reported</li>}
                        </ul>
                        <p className="mt-3 text-xs font-medium uppercase text-muted-foreground">Trade-off</p>
                        <p className="mt-1 text-sm">Worst-served sector reaches {fmtPct(result.worst_served_coverage_pct, 0)} coverage; total unmet demand is {fmtMm3(result.total_unmet_mm3, 2)}. Compare with the other options above before deciding.</p>
                        <p className="mt-3 text-xs text-muted-foreground">Data are {result.simulation_status.toLowerCase()}; they are not operational measurements.</p>
                      </Panel>
                    </div>
                  ) : (
                    <Notice title="Select an option to review">Choose one allocation option in the table to see sector detail, its constraints and to enable the decision buttons.</Notice>
                  )}

                  <section aria-label="Record a decision" className="border border-border bg-surface p-4">
                    <h2 className="text-sm font-semibold">Record a decision</h2>
                    <p className="mt-1 text-sm text-muted-foreground">An authorized professional must confirm. Recording a decision does not apply or execute an allocation.</p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Button variant="primary" disabled={!result} onClick={() => setDialog('accept')}>Accept recommendation</Button>
                      <Button disabled={!result} onClick={() => setDialog('modify')}>Modify allocation</Button>
                      <Button disabled={!result} onClick={() => setDialog('reject')}>Reject recommendation</Button>
                      <ScopedLink href="/simulator" className="ml-auto inline-flex h-9 items-center rounded-md px-3.5 text-sm text-primary hover:underline">Revise assumptions</ScopedLink>
                    </div>
                  </section>

                  {result && wilaya && (
                    <DecisionDialog kind={dialog} onClose={() => setDialog(null)} cmp={cmp} result={result} wilayaCode={wilaya} wilayaLabel={wilayaLabel} scenarioId={scenario} scenarioLabel={scenarioLabel} onRecorded={() => decisions.refetch()} />
                  )}
                </>
              )}
            </>
          ) : null}
        </>
      )}

      {tab === 'history' && (
        <Panel
          title={wilaya ? `Decision records — ${wilayaLabel}` : 'Decision records — all wilayas'}
          action={
            <select aria-label="Filter by status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="h-8 rounded-md border border-border bg-surface px-2 text-sm">
              <option value="">All statuses</option><option value="APPROVED">Approved</option><option value="REJECTED">Rejected</option>
            </select>
          }
        >
          {decisions.isPending ? <Skeleton className="h-32 w-full" /> : decisions.isError ? <ErrorPanel error={decisions.error} onRetry={() => decisions.refetch()} /> : rows.length === 0 ? (
            <EmptyPanel title="No decisions recorded">Decisions you accept, modify or reject appear here.</EmptyPanel>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="text-xs uppercase text-muted-foreground"><tr><th className="py-2">Recorded</th><th className="py-2">Wilaya</th><th className="py-2">Scenario</th><th className="py-2">Decision</th><th className="py-2">Option</th><th className="py-2">By</th><th className="py-2">Status</th><th className="py-2">Note</th></tr></thead>
                <tbody>
                  {rows.map((d) => (
                    <tr key={d.id} className="border-t border-border align-top">
                      <td className="py-2 whitespace-nowrap">{fmtDate(d.created_at)}</td><td className="py-2">{d.wilaya_code}</td><td className="py-2">{d.scenario_id ? `#${d.scenario_id}` : 'Baseline'}</td>
                      <td className="py-2">{d.title}</td><td className="py-2">{d.chosen_method ? METHOD_LABEL[d.chosen_method] ?? d.chosen_method : '—'}</td><td className="py-2">{d.decided_by}</td>
                      <td className="py-2 whitespace-nowrap">{STATUS_LABEL[d.decision_status] ?? d.decision_status}</td><td className="py-2 max-w-xs">{d.rationale}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="mt-3 text-xs text-muted-foreground">“Recorded” confirms the decision was logged. It does not mean an allocation was executed.</p>
        </Panel>
      )}
    </div>
  )
}
