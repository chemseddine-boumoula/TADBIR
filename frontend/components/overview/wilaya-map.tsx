'use client'

import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Skeleton } from '@/components/common/states'
import { fmtNum, fmtPct, NO_DATA } from '@/lib/format'
import type { OverviewLayer, OverviewWilaya } from '@/lib/types'

type MapLibreMap = maplibregl.Map
interface WilayaFeature {
  type: 'Feature'
  geometry: { type: string; coordinates: unknown }
  properties: { code: string; name_fr: string; name_ar?: string }
}
interface Fc {
  type: 'FeatureCollection'
  features: WilayaFeature[]
}

// The bundler cannot resolve MapLibre's worker, so it is served as a static asset.
maplibregl.setWorkerUrl('/maplibre/maplibre-gl-worker.mjs')

export const MAP_PALETTE = ['#dbe7f5', '#a9c6e6', '#6f9bd0', '#3d70b3', '#1d4f91']
export const MAP_MISSING = '#d8dee5'

async function loadGeo(): Promise<Fc> {
  const res = await fetch('/geo/wilayas.geojson')
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  const fc = (await res.json()) as Fc
  const codes = new Set(fc.features?.map((f) => f.properties?.code))
  if (fc.type !== 'FeatureCollection' || fc.features.length !== 69 || codes.size !== 69) {
    throw new Error(`Expected 69 unique wilaya codes, found ${codes.size}.`)
  }
  return fc
}

/** Class breaks over reported (non-missing) values only. Used for display classification, not for water calculations. */
export function classBreaks(values: number[], classes = 5): number[] {
  if (values.length === 0) return []
  const sorted = [...values].sort((a, b) => a - b)
  const out: number[] = []
  for (let i = 1; i < classes; i++) {
    const v = sorted[Math.min(sorted.length - 1, Math.floor((i * sorted.length) / classes))]
    if (!out.length || v > out[out.length - 1]) out.push(v)
  }
  return out
}

export function MapAssetMissing({ reason }: { reason: string }) {
  return (
    <div role="alert" className="flex h-full min-h-[320px] flex-col items-center justify-center gap-2 rounded-lg border border-destructive/30 bg-destructive-soft p-6 text-center text-sm">
      <p className="font-semibold text-destructive">Map asset unavailable</p>
      <p className="max-w-md">
        The official wilaya boundaries file <code className="font-mono">public/geo/wilayas.geojson</code> could not be used: {reason} TADBIR does not draw approximate
        boundaries. Use the wilaya list below to continue.
      </p>
    </div>
  )
}

export function WilayaMap({
  wilayas,
  layer,
  unit,
  selected,
  onSelect,
}: {
  wilayas: OverviewWilaya[]
  layer: OverviewLayer
  unit: string
  selected: string | null
  onSelect: (code: string) => void
}) {
  const container = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MapLibreMap | null>(null)
  const [ready, setReady] = useState(false)
  const [hover, setHover] = useState<{ code: string; x: number; y: number } | null>(null)
  const onSelectRef = useRef(onSelect)
  onSelectRef.current = onSelect

  const geo = useQuery({ queryKey: ['geo-wilayas'], queryFn: loadGeo, staleTime: Infinity, retry: false })

  const byCode = useMemo(() => new Map(wilayas.map((w) => [w.code, w])), [wilayas])
  const breaks = useMemo(() => classBreaks(wilayas.filter((w) => !w.missing && w.layer_value !== null).map((w) => w.layer_value as number)), [wilayas])

  const enriched = useMemo(() => {
    if (!geo.data) return null
    return {
      ...geo.data,
      features: geo.data.features.map((f) => {
        const w = byCode.get(f.properties.code)
        const v = w && !w.missing ? w.layer_value : null
        return { ...f, properties: { ...f.properties, value: v, has: v !== null } }
      }),
    }
  }, [geo.data, byCode])

  useEffect(() => {
    if (!container.current || !geo.data || mapRef.current) return
    const map = new maplibregl.Map({
      container: container.current,
      style: { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#ffffff' } }] },
      bounds: [-9, 18.5, 12.5, 37.5],
      fitBoundsOptions: { padding: 12 },
      attributionControl: false,
      dragRotate: false,
      pitchWithRotate: false,
    })
    map.touchZoomRotate.disableRotation()
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    map.on('load', () => {
      map.addSource('wilayas', { type: 'geojson', data: geo.data as never })
      map.addLayer({ id: 'fill', type: 'fill', source: 'wilayas', paint: { 'fill-color': MAP_MISSING, 'fill-opacity': 1 } })
      map.addLayer({ id: 'line', type: 'line', source: 'wilayas', paint: { 'line-color': '#ffffff', 'line-width': 0.7 } })
      map.addLayer({
        id: 'selected',
        type: 'line',
        source: 'wilayas',
        filter: ['==', ['get', 'code'], ''],
        paint: { 'line-color': '#263238', 'line-width': 2.5 },
      })
      map.on('click', 'fill', (e) => {
        const code = e.features?.[0]?.properties?.code
        if (code) onSelectRef.current(String(code))
      })
      map.on('mousemove', 'fill', (e) => {
        map.getCanvas().style.cursor = 'pointer'
        const code = e.features?.[0]?.properties?.code
        if (code) setHover({ code: String(code), x: e.point.x, y: e.point.y })
      })
      map.on('mouseleave', 'fill', () => {
        map.getCanvas().style.cursor = ''
        setHover(null)
      })
      setReady(true)
    })
    mapRef.current = map
    return () => {
      map.remove()
      mapRef.current = null
      setReady(false)
    }
  }, [geo.data])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready || !enriched) return
    ;(map.getSource('wilayas') as unknown as { setData: (d: unknown) => void }).setData(enriched)
    const steps: (string | number)[] = [MAP_PALETTE[0]]
    breaks.forEach((b, i) => steps.push(b, MAP_PALETTE[Math.min(i + 1, MAP_PALETTE.length - 1)]))
    const valueColor: unknown = breaks.length ? ['step', ['get', 'value'], ...steps] : MAP_PALETTE[2]
    map.setPaintProperty('fill', 'fill-color', ['case', ['==', ['get', 'has'], true], valueColor, MAP_MISSING] as never)
  }, [enriched, breaks, ready])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready) return
    map.setFilter('selected', ['==', ['get', 'code'], selected ?? ''])
  }, [selected, ready])

  if (geo.isError) return <MapAssetMissing reason={geo.error instanceof Error ? geo.error.message : 'Unknown error.'} />
  if (geo.isPending) return <Skeleton className="h-[480px] w-full" />

  const hovered = hover ? byCode.get(hover.code) : null
  const hoveredName = hover ? geo.data?.features.find((f) => f.properties.code === hover.code)?.properties.name_fr : null

  return (
    <div className="relative">
      <div ref={container} className="h-[480px] w-full overflow-hidden rounded-lg border border-border" role="application" aria-label="Map of Algeria's 69 wilayas. Use the wilaya list for keyboard access." />
      {hover && (
        <div className="pointer-events-none absolute z-10 rounded border border-border bg-surface px-2 py-1 text-xs shadow-sm" style={{ left: hover.x + 12, top: hover.y + 12 }}>
          <p className="font-semibold">
            {hover.code} · {hovered?.name_en ?? hoveredName}
          </p>
          <p className="tabular text-muted-foreground">
            {hovered && !hovered.missing && hovered.layer_value !== null ? layer === 'coverage' ? fmtPct(hovered.layer_value) : `${fmtNum(hovered.layer_value)} ${unit}` : NO_DATA}
          </p>
        </div>
      )}
      <Legend breaks={breaks} unit={unit} layer={layer} />
      <p className="mt-1 text-xs text-muted-foreground">Boundaries are simplified; source and licence to be documented.</p>
    </div>
  )
}

function Legend({ breaks, unit, layer }: { breaks: number[]; unit: string; layer: OverviewLayer }) {
  const isPct = layer === 'coverage'
  const f = (v: number) => (isPct ? fmtPct(v) : fmtNum(v))
  const label = (i: number) => {
    if (i === 0) return `< ${f(breaks[0])}`
    if (i === breaks.length) return `≥ ${f(breaks[breaks.length - 1])}`
    return `${f(breaks[i - 1])} – ${f(breaks[i])}`
  }
  return (
    <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label={`Legend for ${layer} layer`}>
      <span className="font-medium text-foreground">{isPct ? '%' : unit}</span>
      {breaks.length === 0 && <span>No classification available</span>}
      {breaks.length > 0 &&
        MAP_PALETTE.slice(0, breaks.length + 1).map((c, i) => (
          <span key={c} className="tabular inline-flex items-center gap-1.5">
            <span className="size-3 rounded-sm border border-border" style={{ background: c }} aria-hidden />
            {label(i)}
          </span>
        ))}
      <span className="inline-flex items-center gap-1.5">
        <span className="size-3 rounded-sm border border-border" style={{ background: MAP_MISSING }} aria-hidden />
        {NO_DATA}
      </span>
    </div>
  )
}
