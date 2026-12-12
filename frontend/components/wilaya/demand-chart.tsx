'use client'

import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmtNum, SECTOR_COLOR, SECTOR_LABEL } from '@/lib/format'
import type { DemandItem } from '@/lib/types'
import { SECTORS } from '@/lib/types'

export function DemandChart({ items }: { items: DemandItem[] }) {
  const rows = items.map((i) => ({
    period: i.period,
    missing: i.missing,
    industry: i.by_sector.industry,
    services: i.by_sector.services,
    agriculture: i.by_sector.agriculture,
  }))
  return (
    <div className="h-72 w-full" role="img" aria-label="Monthly sector demand in million cubic metres, stacked by sector">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#e2e8f0" vertical={false} />
          <XAxis dataKey="period" tick={{ fontSize: 11, fill: '#64748b' }} tickLine={false} />
          <YAxis tick={{ fontSize: 11, fill: '#64748b' }} tickLine={false} axisLine={false} width={44} unit="" />
          <Tooltip
            formatter={(v, name) => [`${fmtNum(typeof v === 'number' ? v : null, 2)} Mm³`, SECTOR_LABEL[name as keyof typeof SECTOR_LABEL] ?? String(name)]}
            contentStyle={{ fontSize: 12, borderRadius: 6 }}
          />
          <Legend formatter={(v) => SECTOR_LABEL[v as keyof typeof SECTOR_LABEL] ?? v} wrapperStyle={{ fontSize: 12 }} />
          {SECTORS.map((s) => (
            <Bar key={s} dataKey={s} stackId="demand" fill={SECTOR_COLOR[s]} isAnimationActive={false} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
