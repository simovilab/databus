import { createSharedComposable, useDocumentVisibility, useIntervalFn } from '@vueuse/core'
import type { OpsSnapshot, OpsSnapshotResponse, OpsSnapshotStatus } from '~/types/ops'

const DEFAULT_POLL_INTERVAL_S = 3

/**
 * Polls GET /api/ops/snapshot and exposes a live, typed view of the ops
 * dashboard state. Shared across every consumer (createSharedComposable) so
 * navigating between pages doesn't start a second poller.
 *
 * - Polls at `poll_interval_s` from the response (falls back to 3s until
 *   the first successful response arrives).
 * - Pauses while the tab is hidden, and refreshes immediately on return.
 * - Never overlaps requests.
 * - Keeps the last good snapshot on a transient failure so the UI can show
 *   stale data plus a "last update Ns ago" banner instead of going blank.
 * - Ages received from the server are never recomputed from the browser
 *   clock; `secondsSinceFetch` is only ever added on top for display
 *   interpolation between polls.
 */
function _useOpsSnapshot() {
  const route = useRoute()

  const status = ref<OpsSnapshotStatus | 'loading'>('loading')
  const message = ref<string | undefined>()
  const issues = ref<string[] | undefined>()
  const lastGoodSnapshot = ref<OpsSnapshot | null>(null)
  const lastFetchedAtMs = ref<number | null>(null)
  const isFetching = ref(false)
  const nowMs = ref(Date.now())

  const pollIntervalS = computed(() => lastGoodSnapshot.value?.poll_interval_s ?? DEFAULT_POLL_INTERVAL_S)

  async function fetchSnapshot() {
    if (isFetching.value) return
    isFetching.value = true
    try {
      const mock = route.query.mock
      const data = await $fetch<OpsSnapshotResponse>('/api/ops/snapshot', {
        query: mock ? { mock } : undefined
      })
      nowMs.value = Date.now()
      lastFetchedAtMs.value = nowMs.value
      status.value = data.status
      message.value = data.message
      issues.value = data.issues
      if (data.status === 'ok' && data.snapshot) {
        lastGoodSnapshot.value = data.snapshot
      }
    } catch (error) {
      nowMs.value = Date.now()
      lastFetchedAtMs.value = nowMs.value
      status.value = 'unreachable'
      message.value = error instanceof Error ? error.message : 'Unknown error contacting the dashboard server.'
    } finally {
      isFetching.value = false
    }
  }

  const { pause, resume } = useIntervalFn(
    fetchSnapshot,
    () => pollIntervalS.value * 1000,
    { immediate: true }
  )

  // A 1s ticker purely for interpolating displayed ages between polls.
  useIntervalFn(() => {
    nowMs.value = Date.now()
  }, 1000)

  const visibility = useDocumentVisibility()
  watch(visibility, (value) => {
    if (value === 'visible') {
      resume()
      fetchSnapshot()
    } else {
      pause()
    }
  })

  const snapshot = computed(() => lastGoodSnapshot.value)

  const secondsSinceFetch = computed(() => {
    if (lastFetchedAtMs.value === null) return 0
    return Math.max(0, (nowMs.value - lastFetchedAtMs.value) / 1000)
  })

  /** Adds elapsed-since-last-fetch on top of a server-computed age, for a smoother display. */
  function interpolateAge(serverAgeS: number | null | undefined): number | null {
    if (serverAgeS === null || serverAgeS === undefined) return null
    return serverAgeS + secondsSinceFetch.value
  }

  const isStale = computed(() => status.value !== 'ok' && lastGoodSnapshot.value !== null)
  const isLoading = computed(() => status.value === 'loading' && lastGoodSnapshot.value === null)

  return {
    status,
    message,
    issues,
    snapshot,
    isStale,
    isLoading,
    isFetching,
    secondsSinceFetch,
    interpolateAge,
    pollIntervalS,
    refresh: fetchSnapshot
  }
}

export const useOpsSnapshot = createSharedComposable(_useOpsSnapshot)
