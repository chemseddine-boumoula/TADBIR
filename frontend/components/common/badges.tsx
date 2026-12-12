import { QUALITY_LABEL, STATUS_LABEL } from '@/lib/format'
import type { DataQuality, DataStatus } from '@/lib/types'
import { cn } from '@/lib/utils'

const statusStyle: Record<DataStatus, string> = {
  OBSERVED: 'border-primary/40 bg-primary-soft text-primary',
  ESTIMATED: 'border-border bg-muted text-foreground',
  SIMULATED: 'border-caution/40 bg-caution-soft text-caution',
  FORECAST: 'border-border bg-surface text-muted-foreground',
}

export function StatusBadge({ status, className }: { status: DataStatus | string; className?: string }) {
  const s = status as DataStatus
  return (
    <span
      className={cn(
        'inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide',
        statusStyle[s] ?? 'border-border bg-muted',
        className,
      )}
    >
      {STATUS_LABEL[s] ?? status}
    </span>
  )
}

export function QualityBadge({ quality }: { quality: DataQuality | null | undefined }) {
  if (!quality) return null
  return (
    <span className="inline-flex items-center rounded border border-border px-1.5 py-0.5 text-[11px] text-muted-foreground">
      Quality: {QUALITY_LABEL[quality] ?? quality}
    </span>
  )
}

export function BadgeRow({ statuses, quality }: { statuses?: (DataStatus | string)[]; quality?: DataQuality | null }) {
  const list = Array.from(new Set(statuses ?? []))
  if (!list.length && !quality) return null
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      {list.map((s) => (
        <StatusBadge key={s} status={s} />
      ))}
      <QualityBadge quality={quality} />
    </span>
  )
}
