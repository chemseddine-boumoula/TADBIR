'use client'

import Link from 'next/link'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { useCallback, type ComponentProps } from 'react'
import { validWilayaCode } from './format'

/** URL is the authoritative shared context: ?wilaya=16|all &scenario=<id> */
export function useScope() {
  const params = useSearchParams()
  const pathname = usePathname()
  const router = useRouter()

  const rawWilaya = params.get('wilaya')
  const wilaya = validWilayaCode(rawWilaya) ? rawWilaya : null // null means "all"
  const rawScenario = params.get('scenario')
  const scenario = rawScenario && /^\d+$/.test(rawScenario) ? Number(rawScenario) : null

  const set = useCallback(
    (next: { wilaya?: string | null; scenario?: number | null }, opts?: { path?: string; replace?: boolean }) => {
      const p = new URLSearchParams(params.toString())
      if ('wilaya' in next) p.set('wilaya', next.wilaya ?? 'all')
      if ('scenario' in next) {
        if (next.scenario === null || next.scenario === undefined) p.delete('scenario')
        else p.set('scenario', String(next.scenario))
      }
      const url = `${opts?.path ?? pathname}?${p.toString()}`
      if (opts?.replace) router.replace(url, { scroll: false })
      else router.push(url, { scroll: false })
    },
    [params, pathname, router],
  )

  return { wilaya, scenario, set }
}

export function scopeQuery(wilaya: string | null, scenario: number | null): string {
  const p = new URLSearchParams()
  p.set('wilaya', wilaya ?? 'all')
  if (scenario !== null) p.set('scenario', String(scenario))
  return p.toString()
}

/** Link that carries the current wilaya and scenario to the destination. */
export function ScopedLink({
  href,
  wilaya,
  scenario,
  ...props
}: Omit<ComponentProps<typeof Link>, 'href'> & { href: string; wilaya?: string | null; scenario?: number | null }) {
  const scope = useScope()
  const w = wilaya === undefined ? scope.wilaya : wilaya
  const s = scenario === undefined ? scope.scenario : scenario
  return <Link href={`${href}?${scopeQuery(w, s)}`} {...props} />
}
