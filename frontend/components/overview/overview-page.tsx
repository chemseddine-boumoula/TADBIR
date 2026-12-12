'use client'

import dynamic from 'next/dynamic'
import { useMemo, useState } from 'react'
import { BadgeRow } from '@/components/common/badges'
import { EmptyPanel, ErrorPanel, Notice, Panel, Skeleton, Stat } from '@/components/common/states'
import { fmtMm3, fmtNum, fmtPct, NO_DATA } from '@/lib/format'
import { useOverview } from '@/lib/hooks'
import { ScopedLink, useScope } from '@/lib/url-state'
import type { OverviewLayer, OverviewWilaya } from '@/lib/types'
import { cn } from '@/lib/utils'

const WilayaMap = dynamic(() => import('./wilaya-map').then((m) => m.WilayaMap), {
  ssr: false,
  loading: () => <Skeleton className="h-[480px] w-full" />,
})

const LAYERS: { id: OverviewLayer; label: string }[] = [
  { id: 'coverage', label: 'Demand coverage' },
  { id: 'storage', label: 'Hosted storage' },
  { id: 'demand', label: 'Latest demand' },
  { id: 'assets', label: 'Water assets' },
]

function matches(w: OverviewWilaya, q: string) {
  const s = q.trim().toLowerCase()
  if (!s) return true
  return w.code.includes(s) || w.name_en.toLowerCase().includes(s) || w.name_fr.toLowerCase().includes(s)
}

export function OverviewPage() {
  const { wilaya, set } = useScope()
  const [layer, setLayer] = useState<OverviewLayer>('coverage')
  const [query, setQuery] = useState('')
  const { data, isPending, isError, error, refetch } = useOverview(layer)

  const filtered = useMemo(() => (data?.wilayas ?? []).filter((w) => matches(w, query)), [data, query])
  const selected = data?.wilayas.find((w) => w.code === wilaya) ?? null

  const attention = useMemo(
    () =>
      (data?.wilayas ?? [])
        .filter((w) => !w.missing && w.coverage_pct !== null)
        .sort((a, b) => (a.coverage_pct as number) - (b.coverage_pct as number))
        .slice(0, 5),
    [data],
  )

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">National Overview</h1>
          <p className="mt-1 text-sm text-muted-foreground">Water resources and demand across Algeria&apos;s 69 wilayas. Select a wilaya on the map or from the list.</p>
        </div>
        {data && <BadgeRow statuses={data.status_badges} />}
      </div>

      {isError ? (
        <ErrorPanel error={error} onRetry={() => refetch()} title="National overview could not be loaded" />
      ) : (
        <>
          <section aria-label="National indicators" className="rounded-lg border border-border bg-surface px-4 py-3">
            {isPending ? (
              <Skeleton className="h-14 w-full" />
            ) : (
              <dl className="grid grid-cols-2 gap-x-6 gap-y-3 md:grid-cols-3 xl:grid-cols-6">
                <Stat label="Wilayas with data" value={`${data.national.wilayas_with_data} / ${data.national.wilayas_total}`} hint={`${data.national.wilayas_missing_data} with no data`} />
                <Stat label="Water assets" value={fmtNum(data.national.unique_asset_count, 0)} />
                <Stat label="Hosted capacity" value={fmtMm3(data.national.total_hosted_capacity_mm3)} />
                <Stat label="Hosted storage" value={fmtMm3(data.national.total_hosted_storage_mm3)} />
                <Stat label="Latest demand" value={fmtMm3(data.national.total_latest_demand_mm3)} hint="Reporting wilayas only" />
                <Stat label="Coverage" value={fmtPct(data.national.national_coverage_pct)} hint="Reporting wilayas only" />
              </dl>
            )}
          </section>

          <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_380px]">
            <section aria-label="Map" className="flex flex-col gap-3">
              <div role="radiogroup" aria-label="Map layer" className="flex flex-wrap gap-1">
                {LAYERS.map((l) => (
                  <button
                    key={l.id}
                    type="button"
                    role="radio"
                    aria-checked={layer === l.id}
                    onClick={() => setLayer(l.id)}
                    className={cn(
                      'h-9 rounded-md border px-3 text-sm',
                      layer === l.id ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-surface hover:bg-muted',
                    )}
                  >
                    {l.label}
                  </button>
                ))}
              </div>
              {data ? (
                <>
                  <WilayaMap wilayas={data.wilayas} layer={layer} unit={data.unit} selected={wilaya} onSelect={(code) => set({ wilaya: code })} />
                  {data.wilayas.some((w) => !w.missing && (w.coverage_pct ?? 0) > 100) && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      Coverage above 100 % is a property of the simulated demo data (supply allocated to a wilaya can exceed its own demand).
                    </p>
                  )}
                </>
              ) : (
                <Skeleton className="h-[480px] w-full" />
              )}
              {data && data.national.wilayas_missing_data > 0 && (
                <Notice tone="caution" title={`${data.national.wilayas_missing_data} wilayas have no data`}>
                  They are shown in grey and are excluded from national indicators. Missing data is not zero.
                </Notice>
              )}
            </section>

            <aside className="flex flex-col gap-4" aria-label="Selection">
              <Panel title="Selected wilaya">
                {selected ? (
                  <div className="flex flex-col gap-3">
                    <div>
                      <p className="text-lg font-semibold">
                        {selected.code} · {selected.name_en}
                      </p>
                      <p className="text-sm text-muted-foreground">{[selected.name_fr !== selected.name_en ? selected.name_fr : null, selected.region].filter(Boolean).join(' · ')}</p>
                    </div>
                    {selected.missing ? (
                      <p className="text-sm text-muted-foreground">{NO_DATA} for this wilaya.</p>
                    ) : (
                      <dl className="grid grid-cols-2 gap-3">
                        <Stat label="Coverage" value={fmtPct(selected.coverage_pct)} />
                        <Stat label="Demand" value={fmtMm3(selected.demand_mm3)} />
                        <Stat label="Hosted storage" value={fmtMm3(selected.hosted_storage_mm3)} />
                        <Stat label="Served volume" value={fmtMm3(selected.served_volume_mm3)} />
                      </dl>
                    )}
                    <BadgeRow statuses={selected.status_badges} />
                    <ScopedLink
                      href={`/wilayas/${selected.code}`}
                      wilaya={selected.code}
                      className="inline-flex h-10 items-center justify-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
                    >
                      Open wilaya profile
                    </ScopedLink>
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">No wilaya selected. Click the map or choose one from the list.</p>
                )}
              </Panel>

              <Panel title="Lowest reported coverage">
                {isPending ? (
                  <Skeleton className="h-24 w-full" />
                ) : attention.length === 0 ? (
                  <EmptyPanel title="No coverage data" />
                ) : (
                  <ol className="flex flex-col divide-y divide-border">
                    {attention.map((w) => (
                      <li key={w.code}>
                        <button type="button" onClick={() => set({ wilaya: w.code })} className="flex w-full items-center justify-between gap-3 py-2 text-left text-sm hover:text-primary">
                          <span>
                            {w.code} · {w.name_en}
                          </span>
                          <span className="tabular font-semibold">{fmtPct(w.coverage_pct)}</span>
                        </button>
                      </li>
                    ))}
                  </ol>
                )}
                <p className="mt-2 text-xs text-muted-foreground">Ranked from backend-reported coverage. Not a risk assessment.</p>
              </Panel>
            </aside>
          </div>

          <Panel
            title="All wilayas"
            action={
              <div className="flex items-center gap-2">
                <label htmlFor="wilaya-search" className="sr-only">
                  Search wilaya by name or code
                </label>
                <input
                  id="wilaya-search"
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search name or code"
                  className="h-9 w-56 rounded-md border border-border bg-surface px-3 text-sm"
                />
              </div>
            }
          >
            {isPending ? (
              <Skeleton className="h-48 w-full" />
            ) : filtered.length === 0 ? (
              <EmptyPanel title="No wilaya matches your search" />
            ) : (
              <div className="max-h-[420px] overflow-auto">
                <table className="w-full text-sm">
                  <caption className="sr-only">Wilayas with latest indicators</caption>
                  <thead className="sticky top-0 bg-surface text-left text-xs uppercase tracking-wide text-muted-foreground">
                    <tr className="border-b border-border">
                      <th scope="col" className="py-2 pr-3">Wilaya</th>
                      <th scope="col" className="py-2 pr-3">Region</th>
                      <th scope="col" className="py-2 pr-3 text-right">Coverage</th>
                      <th scope="col" className="py-2 pr-3 text-right">Demand (Mm³)</th>
                      <th scope="col" className="py-2 pr-3 text-right">Storage (Mm³)</th>
                      <th scope="col" className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((w) => (
                      <tr key={w.code} onClick={() => set({ wilaya: w.code })} className={cn('cursor-pointer border-b border-border last:border-0 hover:bg-muted', w.code === wilaya && 'bg-primary-soft')}>
                        <th scope="row" className="py-2 pr-3 text-left font-medium">
                          <button type="button" onClick={(e) => { e.stopPropagation(); set({ wilaya: w.code }) }} className="text-left hover:text-primary hover:underline">
                            {w.code} · {w.name_en}
                          </button>
                        </th>
                        <td className="py-2 pr-3 text-muted-foreground">{w.region ?? NO_DATA}</td>
                        <td className="tabular py-2 pr-3 text-right">{w.missing ? NO_DATA : fmtPct(w.coverage_pct)}</td>
                        <td className="tabular py-2 pr-3 text-right">{w.missing ? NO_DATA : fmtNum(w.demand_mm3)}</td>
                        <td className="tabular py-2 pr-3 text-right">{w.missing ? NO_DATA : fmtNum(w.hosted_storage_mm3)}</td>
                        <td className="py-2">{w.missing ? <span className="text-xs text-muted-foreground">{NO_DATA}</span> : <BadgeRow statuses={w.status_badges} />}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </>
      )}
    </div>
  )
}
