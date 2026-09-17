import { createSharedComposable } from '@vueuse/core'

const _useDashboard = () => {
  const router = useRouter()

  defineShortcuts({
    'g-h': () => router.push('/'),
    'g-r': () => router.push('/runs'),
    'g-v': () => router.push('/vehicles'),
    'g-a': () => router.push('/activity')
  })
}

export const useDashboard = createSharedComposable(_useDashboard)
