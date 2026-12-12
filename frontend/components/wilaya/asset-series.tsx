'use client'

import { useMemo, useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { BadgeRow } from '@/components/common/badges'
import { EmptyPanel, ErrorPanel, Skeleton } from '@/components/common/states'
import { fmtNum } from '@/lib/format'
import { useObservations } from '@/lib/hooks'
import type { Asset } from '@/lib/types'
import { cn } from '@/lib/utils'

const VARIABLES = [
  { id: 'storage', label: 'Storage' },
  { id: 'inflow', label: 'Inflow' },
  { id: 'release', label: 'Release' },
  { id: 'production', label: 'Production' },
]

export function AssetSeries({ assets }: { assets: Asset[] }) {
  const [assetId, setAssetId] = useState<number | null>(assets[0]?.id ?? null)
  const [variable, setVariable] = useState(() => (assets[0]?.asset_type === 'desalination' ? 'production' : 'storage'))
  const { data, isPending, isError, error, refetch } = useObservations(assetId, variable)

  const rows = useMemo(
    () => (data?.items ?? []).slice().sort((a, b) => a.period_start.localeCompare(b.period_start)).map((o) => ({ period: o.period_start.slice(0, 7), value: o.value })),
    [data],
  )
  const unit = data?.items[0]?.unit ?? 'Mm3'
  const statuses = data?.items.map((o) => o.status)

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">Asset</span>
          <select value={assetId ?? ''} onChange={(e) => {
              const id = Number(e.target.value)
              setAssetId(id)
              setVariable(assets.find((a) => a.id === id)?.asset_type === 'desalination' ? 'production' : 'storage')
            }} className="h-9 rounded-md border border-border bg-surface px-2 text-sm">
            {assets.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        <div role="radiogroup" aria-label="Variable" className="flex gap-1">
          {VARIABLES.map((v) => (
            <button
              key={v.id}
              type="button"
              role="radio"
              aria-checked={variable === v.id}
              onClick={() => setVariable(v.id)}
              className={cn('h-9 rounded-md border px-3 text-sm', variable === v.id ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-surface hover:bg-muted')}
            >
              {v.label}
            </button>
          ))}
        </div>
        <BadgeRow statuses={statuses} />
      </div>
      {isError ? (
        <ErrorPanel error={error} onRetry={() => refetch()} title="Time series could not be loaded" />
      ) : isPending ? (
        <Skeleton className="h-64 w-full" />
      ) : rows.length === 0 ? (
        <EmptyPanel title="No observations for this asset and variable">Missing observations are not shown as zero.</EmptyPanel>
      ) : (
        <div className="h-64 w-full" role="img" aria-label={`${variable} time series in ${unit}`}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="period" tick={{ fontSize: 11, fill: '#64748b' }} tickLine={false} />
              <YAxis tick={{ fontSize: 11, fill: '#64748b' }} tickLine={false} axisLine={false} width={44} />
              <Tooltip formatter={(v) => [`${fmtNum(typeof v === 'number' ? v : null, 2)} ${unit}`, variable]} contentStyle={{ fontSize: 12, borderRadius: 6 }} />
              <Line type="monotone" dataKey="value" stroke="#1D4F91" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}
