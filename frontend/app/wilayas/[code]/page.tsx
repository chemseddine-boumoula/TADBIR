import { WilayaProfilePage } from '@/components/wilaya/wilaya-profile-page'

export default async function Page({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params
  return <WilayaProfilePage code={code} />
}
