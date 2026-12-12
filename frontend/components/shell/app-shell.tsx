'use client'

import { X } from 'lucide-react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useWilayas } from '@/lib/hooks'
import { USE_MOCKS } from '@/lib/api'
import { ScopedLink, useScope } from '@/lib/url-state'
import { cn } from '@/lib/utils'

const NAV = [
  { href: '/', label: 'National Overview' },
  { href: '/simulator', label: 'Scenarios' },
  { href: '/allocation', label: 'Allocation Comparison' },
]

function ScopePicker() {
  const { wilaya, scenario, set } = useScope()
  const { data } = useWilayas()
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <label htmlFor="scope-wilaya" className="text-muted-foreground">
        Area
      </label>
      <select
        id="scope-wilaya"
        value={wilaya ?? 'all'}
        onChange={(e) => set({ wilaya: e.target.value === 'all' ? null : e.target.value, scenario: null })}
        className="h-9 rounded-md border border-border bg-surface px-2 text-sm"
      >
        <option value="all">All wilayas (national)</option>
        {data?.items.map((w) => (
          <option key={w.code} value={w.code}>
            {w.code} · {w.name_en}
            {w.data_available ? '' : ' (no data)'}
          </option>
        ))}
      </select>
      {scenario !== null && (
        <span className="inline-flex items-center gap-1 rounded-md border border-primary/30 bg-primary-soft px-2 py-1 text-xs font-medium text-primary">
          Scenario #{scenario}
          <button type="button" onClick={() => set({ scenario: null })} aria-label="Clear selected scenario" className="rounded p-0.5 hover:bg-primary/10">
            <X className="size-3.5" aria-hidden />
          </button>
        </span>
      )}
    </div>
  )
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-surface focus:px-3 focus:py-2">
        Skip to content
      </a>
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-2 lg:px-6">
          <div className="flex items-center gap-6">
            <Link href="/" aria-label="TADBIR home" className="flex items-center">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/brand/tadbir-logo.png" alt="TADBIR — Resource management platform" className="h-10 w-auto" />
            </Link>
            <nav aria-label="Primary" className="flex items-center gap-1">
              {NAV.map((n) => {
                const active = n.href === '/' ? pathname === '/' || pathname.startsWith('/wilayas') : pathname.startsWith(n.href)
                return (
                  <ScopedLink
                    key={n.href}
                    href={n.href}
                    aria-current={active ? 'page' : undefined}
                    className={cn(
                      'flex h-12 items-center border-b-2 px-3 text-sm font-medium',
                      active ? 'border-primary text-primary' : 'border-transparent text-muted-foreground hover:text-foreground',
                    )}
                  >
                    {n.label}
                  </ScopedLink>
                )
              })}
            </nav>
          </div>
          <ScopePicker />
        </div>
      </header>
      {USE_MOCKS && (
        <div role="note" className="border-b border-caution/30 bg-caution-soft px-4 py-1.5 text-center text-xs text-caution">
          Illustrative data: captured from TADBIR&apos;s simulated demo dataset. Not live measurements.
        </div>
      )}
      <main id="main" className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-5 lg:px-6">
        {children}
      </main>
      <footer className="border-t border-border bg-surface px-4 py-3 text-center text-xs text-muted-foreground">
        TADBIR is decision support for authorized professionals. It never executes water distribution; every decision is human and recorded.
      </footer>
    </div>
  )
}
