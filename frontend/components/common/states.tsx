import { AlertTriangle, Inbox } from 'lucide-react'
import type { ReactNode } from 'react'
import { ApiError } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-md bg-muted', className)} aria-hidden />
}

export function Panel({
  title,
  action,
  children,
  className,
  id,
}: {
  title?: ReactNode
  action?: ReactNode
  children: ReactNode
  className?: string
  id?: string
}) {
  return (
    <section id={id} className={cn('rounded-lg border border-border bg-surface', className)}>
      {(title || action) && (
        <header className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold">{title}</h2>
          {action}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    const detail = err.details.map((d) => [d.field, d.issue].filter(Boolean).join(': ')).filter(Boolean).join('; ')
    return detail ? `${err.message} (${detail})` : err.message
  }
  return err instanceof Error ? err.message : 'Something went wrong.'
}

export function ErrorPanel({ error, onRetry, title = 'Could not load this data' }: { error: unknown; onRetry?: () => void; title?: string }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-lg border border-destructive/30 bg-destructive-soft p-4 text-sm">
      <AlertTriangle className="mt-0.5 size-5 shrink-0 text-destructive" aria-hidden />
      <div className="flex-1">
        <p className="font-medium text-destructive">{title}</p>
        <p className="mt-1 text-foreground">{errorMessage(error)}</p>
        {onRetry && (
          <Button className="mt-3" onClick={onRetry}>
            Retry
          </Button>
        )}
      </div>
    </div>
  )
}

export function EmptyPanel({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-border bg-surface px-4 py-8 text-center">
      <Inbox className="size-6 text-muted-foreground" aria-hidden />
      <p className="text-sm font-medium">{title}</p>
      {children && <div className="max-w-md text-sm text-muted-foreground">{children}</div>}
    </div>
  )
}

export function Notice({ tone = 'info', title, children }: { tone?: 'info' | 'caution'; title: string; children?: ReactNode }) {
  return (
    <div
      role="status"
      className={cn(
        'rounded-lg border p-3 text-sm',
        tone === 'caution' ? 'border-caution/30 bg-caution-soft' : 'border-primary/20 bg-primary-soft',
      )}
    >
      <p className={cn('font-medium', tone === 'caution' ? 'text-caution' : 'text-primary')}>{title}</p>
      {children && <div className="mt-1 text-foreground">{children}</div>}
    </div>
  )
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</dt>
      <dd className="tabular mt-1 text-xl font-semibold">{value}</dd>
      {hint && <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}
