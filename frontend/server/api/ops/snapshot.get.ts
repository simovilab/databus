import { opsSnapshotSchema } from '~/types/ops'
import type { OpsSnapshotResponse } from '~/types/ops'
import { buildOpsFixtureSnapshot } from '../../utils/ops-fixture'

/**
 * Proxies GET /api/ops/snapshot to the Django orchestrator, or serves the
 * mock fixture when mock mode is enabled. Always resolves with a typed
 * OpsSnapshotResponse envelope — never throws — so the client can render a
 * clear state (unauthenticated / unreachable / invalid) instead of a
 * generic error page.
 */
export default defineEventHandler(async (event): Promise<OpsSnapshotResponse> => {
  const config = useRuntimeConfig(event)
  const query = getQuery(event)
  const mockRequested = config.opsMock === true || query.mock === '1' || query.mock === 'true'

  if (mockRequested) {
    return {
      status: 'ok',
      snapshot: buildOpsFixtureSnapshot()
    }
  }

  const cookie = getHeader(event, 'cookie')
  const upstreamUrl = `${config.apiBase}/api/ops/snapshot`

  let response: { status: number, _data?: unknown }
  try {
    response = await $fetch.raw(upstreamUrl, {
      headers: cookie ? { cookie } : undefined,
      // Resolve on any status so we can distinguish auth vs. other errors
      // ourselves, instead of ofetch throwing on 4xx/5xx.
      ignoreResponseError: true
    })
  } catch (error) {
    // Network-level failure: DNS, connection refused, timeout, etc. — the
    // orchestrator is not reachable from Nitro at all. Log the internal
    // upstream URL server-side only; never expose it to the browser.
    console.error(`[ops/snapshot] Could not reach the orchestrator at ${upstreamUrl}.`, error)
    return {
      status: 'unreachable',
      message: 'Could not reach the orchestrator.'
    }
  }

  if (response.status === 401 || response.status === 403) {
    return {
      status: 'unauthenticated',
      message: 'Not authenticated with the orchestrator. Log in with a Django staff account.'
    }
  }

  if (response.status >= 500 || response.status === 0) {
    console.error(`[ops/snapshot] Orchestrator returned ${response.status || 'no response'} for ${upstreamUrl}.`)
    return {
      status: 'unreachable',
      message: 'Could not reach the orchestrator.'
    }
  }

  // A non-2xx status here means auth (401/403) and server errors (5xx) are
  // already handled above — this is something like a 400. Combined with a
  // non-JSON body (ofetch leaves it as a raw string when the response
  // content-type isn't JSON), that's almost always a misconfiguration
  // (e.g. Django's DisallowedHost) rather than a malformed snapshot. Report
  // the status code, never the body or the internal upstream URL.
  if (response.status < 200 || response.status >= 300) {
    console.error(`[ops/snapshot] Orchestrator returned HTTP ${response.status} for ${upstreamUrl}.`)
    const bodyNote = typeof response._data === 'string' ? ' with a non-JSON body' : ''
    return {
      status: 'invalid',
      message: `Orchestrator returned HTTP ${response.status}${bodyNote} (check ALLOWED_HOSTS / orchestrator logs).`
    }
  }

  const parsed = opsSnapshotSchema.safeParse(response._data)
  if (!parsed.success) {
    return {
      status: 'invalid',
      message: 'The orchestrator response did not match the expected /api/ops/snapshot contract.',
      issues: parsed.error.issues.map(issue => `${issue.path.join('.') || '(root)'}: ${issue.message}`)
    }
  }

  return {
    status: 'ok',
    snapshot: parsed.data
  }
})
