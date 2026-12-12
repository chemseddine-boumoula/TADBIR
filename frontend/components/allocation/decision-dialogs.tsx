'use client'

import { CheckCircle2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Overlay } from '@/components/ui/dialog'
import { errorMessage } from '@/components/common/states'
import { useRecordDecision } from '@/lib/hooks'
import { METHOD_LABEL, SECTOR_LABEL, fmtMm3, fmtNum } from '@/lib/format'
import type { AllocationComparison, AllocationResult, Sector } from '@/lib/types'
import { cn } from '@/lib/utils'

export type DecisionKind = 'accept' | 'modify' | 'reject'
const SECTORS: Sector[] = ['industry', 'services', 'agriculture']

const REJECT_REASONS = [
  'Insufficient data coverage',
  'Does not reflect local priorities',
  'Unmet demand is too high',
  'Assumptions need to be revised',
  'Other (explain in the note)',
]

const inputCls = 'h-9 w-full rounded-md border border-border bg-surface px-2.5 text-sm'

function Context({ cmp, wilayaLabel, scenarioLabel, result }: { cmp: AllocationComparison; wilayaLabel: string; scenarioLabel: string; result: AllocationResult }) {
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-2 rounded-md bg-muted px-3 py-2 text-sm sm:grid-cols-4">
      <div><dt className="text-xs text-muted-foreground">Geography</dt><dd className="font-medium">{wilayaLabel}</dd></div>
      <div><dt className="text-xs text-muted-foreground">Scenario</dt><dd className="font-medium">{scenarioLabel}</dd></div>
      <div><dt className="text-xs text-muted-foreground">Period</dt><dd className="font-medium">{cmp.period_from === cmp.period_to ? cmp.period_from : `${cmp.period_from} – ${cmp.period_to}`}</dd></div>
      <div><dt className="text-xs text-muted-foreground">Option</dt><dd className="font-medium">{METHOD_LABEL[result.method] ?? result.method}</dd></div>
    </dl>
  )
}

export function DecisionDialog({
  kind,
  onClose,
  cmp,
  result,
  wilayaCode,
  wilayaLabel,
  scenarioId,
  scenarioLabel,
  onRecorded,
}: {
  kind: DecisionKind | null
  onClose: () => void
  cmp: AllocationComparison
  result: AllocationResult
  wilayaCode: string
  wilayaLabel: string
  scenarioId: number | null
  scenarioLabel: string
  onRecorded: () => void
}) {
  const record = useRecordDecision()
  const [step, setStep] = useState<'edit' | 'review' | 'done'>('edit')
  const [by, setBy] = useState('')
  const [note, setNote] = useState('')
  const [reason, setReason] = useState('')
  const [vals, setVals] = useState<Record<Sector, string>>({ industry: '', services: '', agriculture: '' })

  // Reset whenever the dialog is (re)opened.
  useEffect(() => {
    if (!kind) return
    setStep('edit')
    setNote('')
    setReason('')
    record.reset()
    setVals({
      industry: String(result.sectors.industry.delivered_mm3 ?? 0),
      services: String(result.sectors.services.delivered_mm3 ?? 0),
      agriculture: String(result.sectors.agriculture.delivered_mm3 ?? 0),
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, result.method])

  const supply = cmp.available_supply_mm3
  const parsed = useMemo(() => {
    const out = {} as Record<Sector, number | null>
    for (const s of SECTORS) {
      const t = vals[s].trim()
      const n = t === '' ? NaN : Number(t)
      out[s] = Number.isFinite(n) && n >= 0 ? n : null
    }
    return out
  }, [vals])
  const sectorErrors = SECTORS.filter((s) => parsed[s] === null)
  const total = SECTORS.reduce((a, s) => a + (parsed[s] ?? 0), 0)
  const overSupply = supply !== null && total > supply + 1e-9
  const modValid = sectorErrors.length === 0 && !overSupply && note.trim().length > 0 && by.trim().length > 0
  const rejectValid = reason !== '' && by.trim().length > 0 && (reason.startsWith('Other') ? note.trim().length > 0 : true)
  const acceptValid = by.trim().length > 0

  function submit() {
    const base = { wilaya_code: wilayaCode, scenario_id: scenarioId, allocation_run_id: cmp.allocation_run_id, chosen_method: result.method, decided_by: by.trim(), effective_period_from: cmp.period_from, effective_period_to: cmp.period_to }
    const label = METHOD_LABEL[result.method] ?? result.method
    let payload
    if (kind === 'accept') {
      payload = { ...base, title: `Accepted ${label} allocation — ${wilayaLabel}`, rationale: note.trim() || 'Accepted without an additional note.', decision_status: 'APPROVED' }
    } else if (kind === 'modify') {
      const lines = SECTORS.map((s) => `${SECTOR_LABEL[s]} ${fmtNum(parsed[s], 2)} Mm³`).join('; ')
      payload = { ...base, title: `Modified ${label} allocation — ${wilayaLabel}`, rationale: `MODIFIED by the decision-maker from the ${label} option. Quantities: ${lines} (total ${fmtNum(total, 2)} of ${fmtNum(supply, 2)} Mm³ available). Reason: ${note.trim()}`, decision_status: 'APPROVED' }
    } else {
      payload = { ...base, title: `Rejected ${label} allocation — ${wilayaLabel}`, rationale: `${reason}${note.trim() ? ` — ${note.trim()}` : ''}`, decision_status: 'REJECTED' }
    }
    record.mutate(payload, { onSuccess: () => { setStep('done'); onRecorded() } })
  }

  const titles: Record<DecisionKind, string> = { accept: 'Accept recommendation', modify: 'Modify allocation', reject: 'Reject recommendation' }
  const open = kind !== null
  const busy = record.isPending

  return (
    <Overlay
      open={open}
      onOpenChange={(o) => !o && !busy && onClose()}
      title={step === 'done' ? 'Decision recorded' : kind ? titles[kind] : ''}
      description={
        step === 'done'
          ? undefined
          : kind === 'accept'
            ? 'Confirm that you want to record this advisory allocation as accepted.'
            : kind === 'modify'
              ? step === 'edit' ? 'Enter the sector quantities you want to record.' : 'Confirm the revised quantities before recording.'
              : 'Record why this allocation is not suitable.'
      }
    >
      {kind && step === 'done' ? (
        <div className="flex flex-col gap-4 text-sm">
          <div className="flex items-start gap-2 rounded-md border border-primary/30 bg-primary-soft p-3">
            <CheckCircle2 className="mt-0.5 size-5 text-primary" aria-hidden />
            <div>
              <p className="font-medium">Record status: Recorded</p>
              <p className="mt-1">The decision is available in Decision history. <strong>No allocation was applied</strong> — TADBIR does not execute water distribution.</p>
            </div>
          </div>
          <div className="flex justify-end"><Button variant="primary" onClick={onClose}>Return to analysis</Button></div>
        </div>
      ) : kind ? (
        <div className="flex flex-col gap-4 text-sm">
          <Context cmp={cmp} wilayaLabel={wilayaLabel} scenarioLabel={scenarioLabel} result={result} />

          {kind === 'modify' && step === 'edit' && (
            <fieldset className="flex flex-col gap-3">
              <legend className="mb-1 font-medium">Sector quantities (Mm³)</legend>
              {SECTORS.map((s) => (
                <div key={s} className="grid grid-cols-[1fr_8rem] items-center gap-3">
                  <label htmlFor={`mod-${s}`}>
                    {SECTOR_LABEL[s]} <span className="text-xs text-muted-foreground">· demand {fmtMm3(cmp.demands_mm3?.[s], 2)}</span>
                  </label>
                  <input id={`mod-${s}`} inputMode="decimal" className={cn(inputCls, 'tabular text-right', parsed[s] === null && 'border-destructive')} value={vals[s]} onChange={(e) => setVals({ ...vals, [s]: e.target.value })} aria-invalid={parsed[s] === null} />
                </div>
              ))}
              <p className={cn('tabular rounded-md px-3 py-2', overSupply ? 'bg-destructive-soft text-destructive' : 'bg-muted')} role={overSupply ? 'alert' : undefined}>
                Total {fmtNum(total, 2)} / available supply {fmtNum(supply, 2)} Mm³
                {overSupply && ` — ${fmtNum(total - (supply ?? 0), 2)} Mm³ over the limit. Reduce a sector before continuing.`}
              </p>
              {sectorErrors.length > 0 && <p role="alert" className="text-destructive">Enter a non-negative number (decimal point) for: {sectorErrors.map((s) => SECTOR_LABEL[s]).join(', ')}.</p>}
              <p className="text-xs text-muted-foreground">These quantities are entered by you; TADBIR does not recalculate coverage for a modified allocation.</p>
            </fieldset>
          )}

          {kind === 'modify' && step === 'review' && (
            <table className="w-full text-left">
              <thead className="text-xs uppercase text-muted-foreground"><tr><th className="py-1">Sector</th><th className="py-1 text-right">Option value</th><th className="py-1 text-right">Your quantity</th></tr></thead>
              <tbody>
                {SECTORS.map((s) => (
                  <tr key={s} className="border-t border-border"><td className="py-1.5">{SECTOR_LABEL[s]}</td><td className="tabular py-1.5 text-right">{fmtMm3(result.sectors[s].delivered_mm3, 2)}</td><td className="tabular py-1.5 text-right font-medium">{fmtNum(parsed[s], 2)} Mm³</td></tr>
                ))}
                <tr className="border-t border-border font-medium"><td className="py-1.5">Total</td><td className="tabular py-1.5 text-right">{fmtMm3(result.total_delivered_mm3, 2)}</td><td className="tabular py-1.5 text-right">{fmtNum(total, 2)} Mm³</td></tr>
              </tbody>
            </table>
          )}

          {kind === 'accept' && (
            <table className="w-full text-left">
              <thead className="text-xs uppercase text-muted-foreground"><tr><th className="py-1">Sector</th><th className="py-1 text-right">Allocated</th></tr></thead>
              <tbody>
                {SECTORS.map((s) => <tr key={s} className="border-t border-border"><td className="py-1.5">{SECTOR_LABEL[s]}</td><td className="tabular py-1.5 text-right">{fmtMm3(result.sectors[s].delivered_mm3, 2)}</td></tr>)}
                <tr className="border-t border-border font-medium"><td className="py-1.5">Total allocated</td><td className="tabular py-1.5 text-right">{fmtMm3(result.total_delivered_mm3, 2)}</td></tr>
              </tbody>
            </table>
          )}

          {kind === 'reject' && (
            <div>
              <label htmlFor="rej-reason" className="mb-1 block font-medium">Rejection reason (required)</label>
              <select id="rej-reason" className={inputCls} value={reason} onChange={(e) => setReason(e.target.value)}>
                <option value="">Select a reason</option>
                {REJECT_REASONS.map((r) => <option key={r}>{r}</option>)}
              </select>
            </div>
          )}

          {(
              <div className="flex flex-col gap-3">
                {step === 'edit' || kind !== 'modify' ? (
                  <div>
                    <label htmlFor="dec-note" className="mb-1 block font-medium">
                      {kind === 'modify' ? 'Reason for the modification (required)' : kind === 'reject' ? 'Explanatory note' + (reason.startsWith('Other') ? ' (required)' : ' (optional)') : 'Decision note (optional)'}
                    </label>
                    <textarea id="dec-note" rows={3} className="w-full rounded-md border border-border bg-surface px-2.5 py-2 text-sm" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add context for the decision history…" />
                  </div>
                ) : (
                  <p className="rounded-md bg-muted px-3 py-2"><span className="text-muted-foreground">Reason: </span>{note}</p>
                )}
                <div>
                  <label htmlFor="dec-by" className="mb-1 block font-medium">Decision-maker (name or role, recorded with the decision)</label>
                  <input id="dec-by" className={inputCls} value={by} onChange={(e) => setBy(e.target.value)} placeholder="e.g. Regional water planner" />
                </div>
              </div>
          )}

          {record.isError && <p role="alert" className="rounded-md border border-destructive/30 bg-destructive-soft p-3 text-destructive">The decision was not recorded. {errorMessage(record.error)} Your entries are kept — retry when ready.</p>}
          <p className="text-xs text-muted-foreground">Confirmation records your decision only. It does not execute or apply any water allocation.</p>

          <div className="flex justify-end gap-2">
            <Button onClick={step === 'review' ? () => setStep('edit') : onClose} disabled={busy}>{step === 'review' ? 'Back to edit' : 'Cancel'}</Button>
            {kind === 'modify' && step === 'edit' ? (
              <Button variant="primary" disabled={!modValid} onClick={() => setStep('review')}>Review changes</Button>
            ) : (
              <Button
                variant={kind === 'reject' ? 'danger' : 'primary'}
                loading={busy}
                disabled={kind === 'accept' ? !acceptValid : kind === 'reject' ? !rejectValid : !modValid}
                onClick={submit}
              >
                {kind === 'accept' ? 'Confirm acceptance' : kind === 'reject' ? 'Confirm rejection' : 'Confirm modification'}
              </Button>
            )}
          </div>
        </div>
      ) : null}
    </Overlay>
  )
}
