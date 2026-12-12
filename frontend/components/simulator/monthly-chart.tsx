'use client'

import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmtNum } from '@/lib/format'
import type { ScenarioMonthly } from '@/lib/types'

const LABEL: Record<string, string> = {
  baseline_supply_mm3: 'Baseline supply',
  scenario_supply_mm3: 'Scenario supply',
  scenario_demand_mm3: 'Scenario demand',
  shortage_mm3: 'Shortage',
}

export function MonthlyChart({ monthly }: { monthly: ScenarioMonthly[] }) {
  return (
    <div className="h-72 w-full" role="img" aria-label="Monthly baseline supply, scenario supply, scenario demand and shortage in million cubic metres">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={monthly} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#e2e8f0" vertical={false} />
          <XAxis dataKey="period" tick={{ fontSize: 11, fill: '#64748b' }} tickLine={false} />
          <YAxis tick={{ fontSize: 11, fill: '#64748b' }} tickLine={false} axisLine={false} width={44} />
          <Tooltip formatter={(v, n) => [`${fmtNum(typeof v === 'number' ? v : null, 2)} Mm³`, LABEL[n as string] ?? String(n)]} contentStyle={{ fontSize: 12, borderRadius: 6 }} />
          <Legend formatter={(v) => LABEL[v as string] ?? v} wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="shortage_mm3" fill="#B45309" opacity={0.7} isAnimationActive={false} />
          <Line type="monotone" dataKey="baseline_supply_mm3" stroke="#94a3b8" strokeWidth={2} strokeDasharray="5 4" dot={false} connectNulls={false} isAnimationActive={false} />
          <Line type="monotone" dataKey="scenario_supply_mm3" stroke="#1D4F91" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
          <Line type="monotone" dataKey="scenario_demand_mm3" stroke="#0f172a" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}
