import { Suspense } from 'react'
import { AllocationPage } from '@/components/allocation/allocation-page'

export const metadata = { title: 'Allocation — TADBIR' }

export default function Page() {
  return (
    <Suspense fallback={null}>
      <AllocationPage />
    </Suspense>
  )
}
