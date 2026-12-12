import { Suspense } from 'react'
import { SimulatorPage } from '@/components/simulator/simulator-page'

export const metadata = { title: 'Scenarios — TADBIR' }

export default function Page() {
  return (
    <Suspense fallback={null}>
      <SimulatorPage />
    </Suspense>
  )
}
