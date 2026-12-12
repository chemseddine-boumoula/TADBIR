'use client'

import { ArrowLeft } from 'lucide-react'
import dynamic from 'next/dynamic'
import { BadgeRow } from '@/components/common/badges'
import { EmptyPanel, ErrorPanel, Notice, Panel, Skeleton, Stat } from '@/components/common/states'
import { ApiError } from '@/lib/api'
import { fmtMm3, fmtNum, fmtPct, fmtPeriod, NO_DATA, plural, SECTOR_LABEL, validWilayaCode } from '@/lib/format'
import { useDemand, useWilaya } from '@/lib/hooks'
import { SECTORS } from '@/lib/types'
import type { Asset, ServedAsset } from '@/lib/types'
import { ScopedLink } from '@/lib/url-state'

const Badges = BadgeRow

const DemandChart = dynamic(() => import('./demand-chart').then((m) => m.DemandChart), { ssr: false, loading: () => <Skeleton className="h-72 w-full" /> })
const AssetSeries = dynamic(() => import('./asset-series').then((m) => m.AssetSeries), { ssr: false, loading: () => <Skeleton className="h-64 w-full" /> })

const cta = 'inline-flex h-10 items-center justify-center rounded-md px-4 text-sm font-medium'

function HostedTable({ assets }: { assets: Asset[] }) {
  if (assets.length === 0) return <EmptyPanel title="No assets are hosted in this wilaya" />
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">Assets hosted in this wilaya</caption>
        <thead className="text-left text-xs uppercase tracking-wide text-muted-foreground">
          <tr className="border-b border-border">
            <th scope="col" className="py-2 pr-3">Asset</th>
            <th scope="col" className="py-2 pr-3">Type</th>
            <th scope="col" className="py-2 pr-3 text-right">Capacity (Mm³)</th>
            <th scope="col" className="py-2 pr-3 text-right">Latest storage (Mm³)</th>
            <th scope="col" className="py-2 pr-3">Operational</th>
            <th scope="col" className="py-2">Data</th>
          </tr>
        </thead>
        <tbody>
          {assets.map((a) => (
            <tr key={a.id} className="border-b border-border last:border-0">
              <th scope="row" className="py-2 pr-3 text-left font-medium">{a.name}</th>
              <td className="py-2 pr-3 capitalize text-muted-foreground">{a.asset_type.replace(/_/g, ' ')}</td>
              <td className="tabular py-2 pr-3 text-right">{fmtNum(a.design_capacity_mm3)}</td>
              <td className="tabular py-2 pr-3 text-right">{fmtNum(a.latest_storage_mm3)}</td>
              <td className="py-2 pr-3 capitalize text-muted-foreground">{a.operational_status}</td>
              <td className="py-2"><Badges statuses={[a.status]} quality={a.quality} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ServedTable({ assets, wilayaName }: { assets: ServedAsset[]; wilayaName: string }) {
  if (assets.length === 0) return <EmptyPanel title={`No assets serve ${wilayaName}`} />
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">Assets serving this wilaya</caption>
        <thead className="text-left text-xs uppercase tracking-wide text-muted-foreground">
          <tr className="border-b border-border">
            <th scope="col" className="py-2 pr-3">Asset</th>
            <th scope="col" className="py-2 pr-3">Hosted in</th>
            <th scope="col" className="py-2 pr-3 text-right">Service share</th>
            <th scope="col" className="py-2 pr-3 text-right">Served volume (Mm³)</th>
            <th scope="col" className="py-2">Data</th>
          </tr>
        </thead>
        <tbody>
          {assets.map((a) => (
            <tr key={a.asset_id} className="border-b border-border last:border-0">
              <th scope="row" className="py-2 pr-3 text-left font-medium">{a.name}</th>
              <td className="tabular py-2 pr-3 text-muted-foreground">{a.host_wilaya_code}</td>
              <td className="tabular py-2 pr-3 text-right">{fmtPct(a.service_share * 100, 0)}</td>
              <td className="tabular py-2 pr-3 text-right">{fmtNum(a.served_volume_mm3)}</td>
              <td className="py-2"><Badges statuses={[a.status]} quality={a.quality} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function WilayaProfilePage({ code }: { code: string }) {
  const valid = validWilayaCode(code)
  const profile = useWilaya(valid ? code : null)
  const demand = useDemand(valid ? code : null)

  const back = (
    <ScopedLink href="/" wilaya={valid ? code : null} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
      <ArrowLeft className="size-4" aria-hidden /> National overview
    </ScopedLink>
  )

  if (!valid) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <EmptyPanel title={`"${code}" is not a valid wilaya code`}>Wilaya codes run from 01 to 69.</EmptyPanel>
      </div>
    )
  }

  if (profile.isError) {
    const notFound = profile.error instanceof ApiError && profile.error.status === 404
    return (
      <div className="flex flex-col gap-4">
        {back}
        {notFound ? <EmptyPanel title={`Wilaya ${code} was not found`} /> : <ErrorPanel error={profile.error} onRetry={() => profile.refetch()} title="Wilaya profile could not be loaded" />}
      </div>
    )
  }

  if (profile.isPending) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-72 w-full" />
      </div>
    )
  }

  const p = profile.data
  const r = p.resources
  const ld = p.latest_demand
  const hasData = r.hosted_asset_count > 0 || r.served_asset_count > 0 || ld !== null
  const reservoirs = p.hosted_assets

  return (
    <div className="flex flex-col gap-5">
      {back}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">
            {p.code} · {p.name_en}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {[p.name_fr !== p.name_en ? p.name_fr : null, p.name_ar, p.region, p.area_km2 ? `${fmtNum(p.area_km2, 0)} km²` : null, p.population ? `${fmtNum(p.population, 0)} inhabitants` : null]
              .filter(Boolean)
              .join(' · ')}
          </p>
          <div className="mt-2">
            <BadgeRow statuses={p.status_badges} />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <ScopedLink href="/simulator" wilaya={p.code} className={`${cta} border border-border bg-surface hover:bg-muted`}>
            Test assumptions
          </ScopedLink>
          <ScopedLink href="/allocation" wilaya={p.code} className={`${cta} bg-primary text-primary-foreground hover:opacity-90`}>
            Analyze allocation
          </ScopedLink>
        </div>
      </div>

      {!hasData && (
        <Notice tone="caution" title="No data for this wilaya">
          No assets, supply or demand have been reported. Missing data is not zero, so no indicator is shown.
        </Notice>
      )}

      <section aria-label="Resource indicators" className="rounded-lg border border-border bg-surface px-4 py-3">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-4 xl:grid-cols-7">
          <Stat label="Hosted capacity" value={fmtMm3(r.hosted_capacity_mm3)} hint={`${r.hosted_asset_count} hosted`} />
          <Stat label="Hosted storage" value={fmtMm3(r.hosted_storage_mm3)} />
          <Stat label="Served volume" value={fmtMm3(r.served_volume_mm3)} hint={`${r.served_asset_count} serving`} />
          <Stat label="Net transfer" value={fmtMm3(r.net_transfer_mm3)} hint={`In ${fmtNum(r.transfer_in_mm3)} / out ${fmtNum(r.transfer_out_mm3)}`} />
          <Stat label="Available supply" value={fmtMm3(r.effective_available_supply_mm3)} hint="Effective" />
          <Stat label="Latest demand" value={fmtMm3(ld?.total_mm3)} hint={ld ? fmtPeriod(ld.period_start, ld.period_end) : undefined} />
          <Stat label="Coverage" value={fmtPct(p.coverage_pct)} />
        </dl>
      </section>

      <Notice title="Administrative boundary and water resources differ">
        Assets hosted in one wilaya can serve others. Served volume and available supply reflect service shares, not the host location.
      </Notice>

      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Latest sector demand" action={ld && <BadgeRow statuses={[ld.status]} quality={ld.quality} />}>
          {ld ? (
            <dl className="grid grid-cols-3 gap-4">
              {SECTORS.map((s) => (
                <Stat key={s} label={SECTOR_LABEL[s]} value={fmtMm3(ld.by_sector[s], 2)} />
              ))}
            </dl>
          ) : (
            <p className="text-sm text-muted-foreground">{NO_DATA} for demand in this wilaya.</p>
          )}
        </Panel>
        <Panel title="Transfers">
          {p.transfers.length === 0 ? <p className="text-sm text-muted-foreground">No transfers recorded for this wilaya.</p> : <p className="text-sm">{p.transfers.length === 1 ? '1 transfer recorded' : `${p.transfers.length} transfers recorded`}.</p>}
        </Panel>
      </div>

      <Panel title="Monthly demand by sector" action={demand.data && <BadgeRow statuses={demand.data.status_badges} />}>
        {demand.isError ? (
          <ErrorPanel error={demand.error} onRetry={() => demand.refetch()} title="Demand could not be loaded" />
        ) : demand.isPending ? (
          <Skeleton className="h-72 w-full" />
        ) : demand.data.items.length === 0 ? (
          <EmptyPanel title="No demand data for this wilaya" />
        ) : (
          <div className="flex flex-col gap-2">
            <DemandChart items={demand.data.items} />
            {demand.data.missing_months_count > 0 && (
              <Notice tone="caution" title={`${plural(demand.data.missing_months_count, 'month')} ${demand.data.missing_months_count === 1 ? 'has' : 'have'} no demand data`}>
                They are left blank, not drawn as zero.
              </Notice>
            )}
          </div>
        )}
      </Panel>

      <Panel title="Hosted assets">
        <HostedTable assets={p.hosted_assets} />
      </Panel>
      <Panel title="Assets serving this wilaya">
        <ServedTable assets={p.served_assets} wilayaName={p.name_en} />
      </Panel>

      {reservoirs.length > 0 && (
        <Panel title="Asset time series">
          <AssetSeries assets={reservoirs} />
        </Panel>
      )}
    </div>
  )
}
