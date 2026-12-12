'use client'

import { CheckCircle2 } from 'lucide-react'
import { useRef, useState } from 'react'
import { errorMessage, Notice } from '@/components/common/states'
import { Button } from '@/components/ui/button'
import { Overlay } from '@/components/ui/dialog'
import { fmtNum, plural } from '@/lib/format'
import { useImportDataset, useStageDataset, useUploadDataset } from '@/lib/hooks'
import type { DatasetImportResult, DatasetStage, DatasetUpload } from '@/lib/types'

type Step = 'upload' | 'map' | 'review' | 'done'
const STEPS: { id: Step; label: string }[] = [
  { id: 'upload', label: 'Upload' },
  { id: 'map', label: 'Map columns' },
  { id: 'review', label: 'Review rows' },
  { id: 'done', label: 'Imported' },
]
const MAX_BYTES = 10 * 1024 * 1024

export function ImportWizard({ open, onOpenChange, onImported }: { open: boolean; onOpenChange: (o: boolean) => void; onImported: (id: number, filename: string) => void }) {
  const [step, setStep] = useState<Step>('upload')
  const [category, setCategory] = useState('sector_demand')
  const [file, setFile] = useState<File | null>(null)
  const [progress, setProgress] = useState(0)
  const [upload, setUpload] = useState<DatasetUpload | null>(null)
  const [mapping, setMapping] = useState<Record<string, string>>({})
  const [stage, setStage] = useState<DatasetStage | null>(null)
  const [validOnly, setValidOnly] = useState(true)
  const [skipDup, setSkipDup] = useState(true)
  const [result, setResult] = useState<DatasetImportResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const uploadM = useUploadDataset()
  const stageM = useStageDataset()
  const importM = useImportDataset()
  const busy = uploadM.isPending || stageM.isPending || importM.isPending

  function reset() {
    setStep('upload')
    setFile(null)
    setUpload(null)
    setStage(null)
    setResult(null)
    setError(null)
    setProgress(0)
    setMapping({})
  }

  function close(o: boolean) {
    if (!o && busy) return
    onOpenChange(o)
    if (!o) reset()
  }

  function pick(f: File | null) {
    setError(null)
    if (!f) return setFile(null)
    if (!f.name.toLowerCase().endsWith('.csv')) return setError('Only .csv files are accepted.')
    if (f.size > MAX_BYTES) return setError('The file is larger than 10 MB.')
    setFile(f)
  }

  function doUpload() {
    if (!file) return
    setError(null)
    uploadM.mutate(
      { file, category, onProgress: setProgress },
      {
        onSuccess: (u) => {
          setUpload(u)
          setMapping(u.suggested_mapping ?? {})
          setStep('map')
        },
        onError: (e) => setError(errorMessage(e)),
      },
    )
  }

  const missingRequired = upload ? upload.required_fields.filter((f) => !mapping[f]) : []

  function doStage() {
    if (!upload) return
    setError(null)
    stageM.mutate(
      { id: upload.id, mapping },
      {
        onSuccess: (s) => {
          setStage(s)
          setStep('review')
        },
        onError: (e) => setError(errorMessage(e)),
      },
    )
  }

  function doImport() {
    if (!upload) return
    setError(null)
    importM.mutate(
      { id: upload.id, import_valid_only: validOnly, skip_duplicates: skipDup },
      {
        onSuccess: (r) => {
          setResult(r)
          setStep('done')
          onImported(upload.id, upload.original_filename)
        },
        onError: (e) => setError(errorMessage(e)),
      },
    )
  }

  const idx = STEPS.findIndex((s) => s.id === step)

  return (
    <Overlay open={open} onOpenChange={close} title="Import a CSV dataset" description="Upload, map columns, review rows, then import. Nothing is imported until you confirm." dismissible={!busy}>
      <ol className="mb-4 flex gap-2 text-xs" aria-label="Import progress">
        {STEPS.map((s, i) => (
          <li key={s.id} aria-current={i === idx ? 'step' : undefined} className={`flex-1 rounded-md border px-2 py-1.5 text-center ${i === idx ? 'border-primary bg-primary-soft font-medium text-primary' : i < idx ? 'border-border bg-muted' : 'border-border text-muted-foreground'}`}>
            {s.label}
          </li>
        ))}
      </ol>

      {error && (
        <div role="alert" className="mb-3 rounded-md border border-destructive/30 bg-destructive-soft p-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {step === 'upload' && (
        <div className="flex flex-col gap-4">
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-medium">Dataset type</span>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className="h-9 rounded-md border border-border bg-surface px-2">
              <option value="sector_demand">Sector demand</option>
              <option value="observations">Asset observations</option>
            </select>
          </label>
          <div>
            <input ref={inputRef} type="file" accept=".csv,text/csv" className="sr-only" id="csv-file" onChange={(e) => pick(e.target.files?.[0] ?? null)} />
            <label htmlFor="csv-file" className="flex cursor-pointer flex-col items-center gap-1 rounded-lg border border-dashed border-border bg-muted px-4 py-8 text-center text-sm hover:bg-muted/70">
              <span className="font-medium">{file ? file.name : 'Choose a CSV file'}</span>
              <span className="text-muted-foreground">{file ? `${fmtNum(file.size / 1024, 1)} KB` : 'Maximum 10 MB'}</span>
            </label>
          </div>
          {uploadM.isPending && (
            <div role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100} className="h-2 overflow-hidden rounded bg-muted">
              <div className="h-full bg-primary" style={{ width: `${progress}%` }} />
            </div>
          )}
          <div className="flex justify-end">
            <Button variant="primary" disabled={!file} loading={uploadM.isPending} onClick={doUpload}>
              Upload and detect columns
            </Button>
          </div>
        </div>
      )}

      {step === 'map' && upload && (
        <div className="flex flex-col gap-4">
          <p className="text-sm text-muted-foreground">
            {upload.original_filename}: {plural(upload.row_count, 'row')} detected. Match each field to a column.
          </p>
          <div className="flex flex-col gap-3">
            {[...upload.required_fields.map((f) => ({ f, req: true })), ...upload.optional_fields.map((f) => ({ f, req: false }))].map(({ f, req }) => (
              <label key={f} className="flex items-center justify-between gap-3 text-sm">
                <span>
                  <span className="font-medium">{f}</span> <span className="text-xs text-muted-foreground">{req ? 'required' : 'optional'}</span>
                </span>
                <select
                  value={mapping[f] ?? ''}
                  onChange={(e) => setMapping((m) => ({ ...m, [f]: e.target.value }))}
                  className="h-9 w-48 rounded-md border border-border bg-surface px-2"
                  aria-invalid={req && !mapping[f]}
                >
                  <option value="">Not mapped</option>
                  {upload.detected_headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
          {missingRequired.length > 0 && <p className="text-sm text-destructive">Map required fields: {missingRequired.join(', ')}.</p>}
          <div className="flex justify-between">
            <Button variant="ghost" onClick={reset}>
              Choose another file
            </Button>
            <Button variant="primary" disabled={missingRequired.length > 0} loading={stageM.isPending} onClick={doStage}>
              Validate rows
            </Button>
          </div>
        </div>
      )}

      {step === 'review' && stage && (
        <div className="flex flex-col gap-4">
          <dl className="grid grid-cols-4 gap-2 text-center text-sm">
            {[
              ['Rows', stage.row_count],
              ['Valid', stage.valid_row_count],
              ['Errors', stage.error_row_count],
              ['Duplicates', stage.duplicate_row_count],
            ].map(([l, v]) => (
              <div key={l as string} className="rounded-md border border-border p-2">
                <dt className="text-xs text-muted-foreground">{l}</dt>
                <dd className="tabular text-lg font-semibold">{v}</dd>
              </div>
            ))}
          </dl>
          <div className="max-h-56 overflow-auto rounded-md border border-border">
            <table className="w-full text-xs">
              <caption className="sr-only">Validated rows</caption>
              <thead className="sticky top-0 bg-muted text-left">
                <tr>
                  <th scope="col" className="px-2 py-1.5">Row</th>
                  <th scope="col" className="px-2 py-1.5">Wilaya</th>
                  <th scope="col" className="px-2 py-1.5">Period</th>
                  <th scope="col" className="px-2 py-1.5">Variable</th>
                  <th scope="col" className="px-2 py-1.5 text-right">Value</th>
                  <th scope="col" className="px-2 py-1.5">Result</th>
                </tr>
              </thead>
              <tbody>
                {stage.rows.slice(0, 100).map((r) => (
                  <tr key={r.id} className="border-t border-border">
                    <td className="tabular px-2 py-1">{r.row_number}</td>
                    <td className="px-2 py-1">{r.wilaya_code ?? '—'}</td>
                    <td className="px-2 py-1">{r.period_raw ?? '—'}</td>
                    <td className="px-2 py-1">{r.variable ?? '—'}</td>
                    <td className="tabular px-2 py-1 text-right">{r.value_canonical ?? '—'}</td>
                    <td className={`px-2 py-1 ${r.is_valid ? '' : 'text-destructive'}`}>{!r.is_valid ? r.validation_error ?? 'Invalid' : r.is_duplicate ? 'Duplicate' : 'Valid'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {stage.error_row_count > 0 && (
            <Notice tone="caution" title={`${plural(stage.error_row_count, 'row')} ${stage.error_row_count === 1 ? 'has' : 'have'} errors`}>
              Invalid rows are never imported.
            </Notice>
          )}
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={validOnly} onChange={(e) => setValidOnly(e.target.checked)} /> Import valid rows only
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={skipDup} onChange={(e) => setSkipDup(e.target.checked)} /> Skip duplicates
          </label>
          <div className="flex justify-between">
            <Button variant="ghost" onClick={() => setStep('map')}>
              Back to mapping
            </Button>
            <Button variant="primary" disabled={stage.importable_row_count === 0} loading={importM.isPending} onClick={doImport}>
              Import {plural(stage.importable_row_count, 'row')}
            </Button>
          </div>
        </div>
      )}

      {step === 'done' && result && (
        <div className="flex flex-col items-center gap-3 py-4 text-center">
          <CheckCircle2 className="size-8 text-primary" aria-hidden />
          <p className="font-medium">{plural(result.imported_count, 'row')} imported</p>
          <p className="text-sm text-muted-foreground">
            {plural(result.skipped_duplicate_count, 'duplicate')} and {plural(result.skipped_invalid_count, 'invalid row')} skipped. The file is attached to your next simulation.
          </p>
          <Button variant="primary" onClick={() => close(false)}>
            Back to scenario
          </Button>
        </div>
      )}
    </Overlay>
  )
}
