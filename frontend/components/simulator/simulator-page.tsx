'use client'

import { ArrowRight, FileUp, Play } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { BadgeRow } from '@/components/common/badges'
import { ErrorPanel, errorMessage, Notice, Panel, Skeleton } from '@/components/common/states'
import { Button } from '@/components/ui/button'
import { SECTOR_LABEL } from '@/lib/format'
import { useCreateScenario, useRunScenario, useScenario, useWilaya } from '@/lib/hooks'
import { ScopedLink, useScope } from '@/lib/url-state'
import { SECTORS } from '@/lib/types'
import type { InflowCase, Scenario, ScenarioInput, Sector } from '@/lib/types'
import { ImportWizard } from './import-wizard'
import { ResultsView } from './results-view'

interface Form {
  name: string
  period_from: string
  period_to: string
  inflow_case: InflowCase
  pct: Record<Sector, string>
  loss_pct: string
  extra: string
  cut: string
  dataset_file_id: number | null
  dataset_name: string | null
}

const INITIAL: Form = {
  name: 'Drought stress test',
  period_from: '2024-01',
  period_to: '2024-12',
  inflow_case: 'low',
  pct: { industry: '0', services: '0', agriculture: '0' },
  loss_pct: '15',
  extra: '0',
  cut: '0',
  dataset_file_id: null,
  dataset_name: null,
}

function num(s: string): number | null {
  if (s.trim() === '') return null
  const n = Number(s)
  return Number.isFinite(n) ? n : null
}

function validate(f: Form): Record<string, string> {
  const e: Record<string, string> = {}
  if (!f.name.trim()) e.name = 'Give the scenario a name.'
  if (!/^\d{4}-\d{2}$/.test(f.period_from)) e.period_from = 'Choose a start month.'
  if (!/^\d{4}-\d{2}$/.test(f.period_to)) e.period_to = 'Choose an end month.'
  if (!e.period_from && !e.period_to && f.period_from > f.period_to) e.period_to = 'End month must not be before the start month.'
  for (const s of SECTORS) {
    const n = num(f.pct[s])
    if (n === null) e[`pct_${s}`] = 'Enter a number.'
    else if (n < -100 || n > 500) e[`pct_${s}`] = 'Use a value between -100 and 500.'
  }
  const l = num(f.loss_pct)
  if (l === null || l < 0 || l > 100) e.loss_pct = 'Use a value between 0 and 100.'
  const x = num(f.extra)
  if (x === null || x < 0) e.extra = 'Must be 0 or more.'
  const c = num(f.cut)
  if (c === null || c < 0) e.cut = 'Must be 0 or more.'
  return e
}

function toInput(f: Form, wilaya: string | null): ScenarioInput {
  return {
    name: f.name.trim(),
    scope_type: wilaya ? 'wilaya' : 'national',
    wilaya_codes: wilaya ? [wilaya] : [],
    period_from: f.period_from,
    period_to: f.period_to,
    inflow_case: f.inflow_case,
    sector_demand_pct_changes: Object.fromEntries(SECTORS.map((s) => [s, num(f.pct[s]) ?? 0])),
    loss_fraction: (num(f.loss_pct) ?? 0) / 100,
    extra_supply_mm3: num(f.extra) ?? 0,
    supply_cut_mm3: num(f.cut) ?? 0,
    dataset_file_id: f.dataset_file_id,
  }
}

function Field({ id, label, hint, error, children }: { id: string; label: string; hint?: string; error?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${id}-err`} className="text-xs text-destructive">
          {error}
        </p>
      ) : (
        hint && <p className="text-xs text-muted-foreground">{hint}</p>
      )}
    </div>
  )
}

const inputCls = 'h-9 w-full rounded-md border border-border bg-surface px-2.5 text-sm tabular aria-[invalid=true]:border-destructive'

export function SimulatorPage() {
  const { wilaya, scenario: scenarioId, set } = useScope()
  const profile = useWilaya(wilaya)
  const [form, setForm] = useState<Form>(INITIAL)
  const [touched, setTouched] = useState(false)
  const [ran, setRan] = useState<{ scenario: Scenario; sig: string } | null>(null)
  const [wizard, setWizard] = useState(false)
  const [runError, setRunError] = useState<unknown>(null)

  const create = useCreateScenario()
  const run = useRunScenario()
  const running = create.isPending || run.isPending

  const loaded = useScenario(ran ? null : scenarioId)
  const errors = useMemo(() => validate(form), [form])
  const sig = useMemo(() => JSON.stringify({ f: form, w: wilaya }), [form, wilaya])
  const shown = ran?.scenario ?? (loaded.data?.results ? loaded.data : null)
  const outdated = ran ? ran.sig !== sig : false

  useEffect(() => {
    if (!ran && loaded.data) {
      const s = loaded.data
      setForm((f) => ({
        ...f,
        name: s.name,
        period_from: s.period_from,
        period_to: s.period_to,
        inflow_case: s.inflow_case,
        pct: Object.fromEntries(SECTORS.map((k) => [k, String(s.sector_demand_pct_changes[k] ?? 0)])) as Record<Sector, string>,
        loss_pct: String(Math.round(s.loss_fraction * 1000) / 10),
        extra: String(s.extra_supply_mm3),
        cut: String(s.supply_cut_mm3),
        dataset_file_id: s.dataset_file_id,
      }))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loaded.data?.id])

  function submit() {
    setTouched(true)
    setRunError(null)
    if (Object.keys(errors).length) return
    create.mutate(toInput(form, wilaya), {
      onSuccess: (created) =>
        run.mutate(created.id, {
          onSuccess: (done) => {
            setRan({ scenario: done, sig })
            set({ scenario: done.id }, { replace: true })
          },
          onError: setRunError,
        }),
      onError: setRunError,
    })
  }

  const upd = (patch: Partial<Form>) => setForm((f) => ({ ...f, ...patch }))
  const err = (k: string) => (touched ? errors[k] : undefined)
  const hasResults = !!shown?.results && shown.run_status === 'COMPLETED'

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Scenario workspace</h1>
          <p className="mt-1 text-sm text-muted-foreground">Change supply and sector-demand assumptions, run the simulation, and compare against the baseline. Results are decision support only.</p>
        </div>
        <BadgeRow statuses={['SIMULATED']} />
      </div>

      <div className="grid gap-5 lg:grid-cols-[22rem_1fr]">
        <Panel title="Assumptions" className="self-start">
          <form
            noValidate
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault()
              submit()
            }}
          >
            <div className="rounded-md bg-muted px-3 py-2 text-sm">
              <span className="text-muted-foreground">Baseline scope: </span>
              <span className="font-medium">{wilaya ? (profile.data ? `${profile.data.code} · ${profile.data.name_fr}` : `Wilaya ${wilaya}`) : 'All wilayas (national)'}</span>
              <p className="mt-0.5 text-xs text-muted-foreground">Change the area from the selector in the header.</p>
            </div>

            <Field id="name" label="Scenario name" error={err('name')}>
              <input id="name" className={inputCls} value={form.name} onChange={(e) => upd({ name: e.target.value })} aria-invalid={!!err('name')} aria-describedby="name-err" />
            </Field>

            <div className="grid grid-cols-2 gap-3">
              <Field id="from" label="From" error={err('period_from')}>
                <input id="from" type="month" className={inputCls} value={form.period_from} onChange={(e) => upd({ period_from: e.target.value })} aria-invalid={!!err('period_from')} aria-describedby="from-err" />
              </Field>
              <Field id="to" label="To" error={err('period_to')}>
                <input id="to" type="month" className={inputCls} value={form.period_to} onChange={(e) => upd({ period_to: e.target.value })} aria-invalid={!!err('period_to')} aria-describedby="to-err" />
              </Field>
            </div>

            <Field id="inflow" label="Inflow case">
              <select id="inflow" className={inputCls} value={form.inflow_case} onChange={(e) => upd({ inflow_case: e.target.value as InflowCase })}>
                <option value="low">Low inflow</option>
                <option value="central">Central inflow</option>
                <option value="high">High inflow</option>
              </select>
            </Field>

            <fieldset className="flex flex-col gap-3">
              <legend className="mb-1 text-sm font-medium">Sector demand change (%)</legend>
              {SECTORS.map((s) => (
                <Field key={s} id={`pct_${s}`} label={SECTOR_LABEL[s]} error={err(`pct_${s}`)}>
                  <input
                    id={`pct_${s}`}
                    inputMode="decimal"
                    className={inputCls}
                    value={form.pct[s]}
                    onChange={(e) => upd({ pct: { ...form.pct, [s]: e.target.value } })}
                    aria-invalid={!!err(`pct_${s}`)}
                    aria-describedby={`pct_${s}-err`}
                  />
                </Field>
              ))}
            </fieldset>

            <Field id="loss_pct" label="Distribution loss (%)" error={err('loss_pct')}>
              <input id="loss_pct" inputMode="decimal" className={inputCls} value={form.loss_pct} onChange={(e) => upd({ loss_pct: e.target.value })} aria-invalid={!!err('loss_pct')} aria-describedby="loss_pct-err" />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field id="extra" label="Extra supply (Mm³)" error={err('extra')}>
                <input id="extra" inputMode="decimal" className={inputCls} value={form.extra} onChange={(e) => upd({ extra: e.target.value })} aria-invalid={!!err('extra')} aria-describedby="extra-err" />
              </Field>
              <Field id="cut" label="Supply cut (Mm³)" hint="Check the effect on the monthly chart; large values can remove all supply." error={err('cut')}>
                <input id="cut" inputMode="decimal" className={inputCls} value={form.cut} onChange={(e) => upd({ cut: e.target.value })} aria-invalid={!!err('cut')} aria-describedby="cut-err" />
              </Field>
            </div>

            <div className="rounded-md border border-border p-3 text-sm">
              <p className="font-medium">Source data</p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {form.dataset_file_id ? `Using imported file ${form.dataset_name ?? `#${form.dataset_file_id}`}.` : 'Using the simulated baseline dataset.'}
              </p>
              <Button className="mt-2" onClick={() => setWizard(true)}>
                <FileUp className="size-4" aria-hidden /> Import CSV
              </Button>
            </div>

            <Button type="submit" variant="primary" loading={running} disabled={running} className="h-10">
              <Play className="size-4" aria-hidden /> {running ? 'Running simulation' : hasResults ? 'Run again' : 'Run simulation'}
            </Button>
          </form>
        </Panel>

        <div className="min-w-0">
          {runError ? (
            <div className="mb-4">
              <ErrorPanel error={runError} title="The simulation failed. Your inputs are kept." onRetry={submit} />
            </div>
          ) : null}
          {running ? (
            <div className="flex flex-col gap-4" role="status" aria-label="Running simulation">
              <Skeleton className="h-48 w-full" />
              <Skeleton className="h-72 w-full" />
            </div>
          ) : loaded.isLoading && scenarioId && !ran ? (
            <Skeleton className="h-72 w-full" />
          ) : loaded.isError && !ran ? (
            <ErrorPanel error={loaded.error} onRetry={() => loaded.refetch()} title="Could not load the selected scenario" />
          ) : hasResults && shown?.results ? (
            <div className="flex flex-col gap-4">
              <ResultsView results={shown.results} outdated={outdated} />
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface p-4">
                <p className="text-sm text-muted-foreground">Next, compare allocation options using this scenario as the source.</p>
                {outdated ? (
                  <Button disabled>Use selected scenario</Button>
                ) : (
                  <ScopedLink
                    href="/allocation"
                    scenario={shown.id}
                    className="inline-flex h-9 items-center gap-2 rounded-md bg-primary px-3.5 text-sm font-medium text-primary-foreground hover:opacity-90"
                  >
                    Use selected scenario <ArrowRight className="size-4" aria-hidden />
                  </ScopedLink>
                )}
              </div>
            </div>
          ) : (
            <Notice title="No results yet">Set your assumptions and run the simulation. Results appear here and are compared against the baseline.</Notice>
          )}
        </div>
      </div>

      <ImportWizard
        open={wizard}
        onOpenChange={setWizard}
        onImported={(id, filename) => upd({ dataset_file_id: id, dataset_name: filename })}
      />
    </div>
  )
}
