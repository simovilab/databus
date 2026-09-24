import type { MqttVerdict, RunFlag, RunState, RunTripIssueCode, WarningLevel } from '~/types/ops'

/**
 * Single source of truth for semantic colours/labels used across the ops
 * dashboard, so a state or flag always looks the same everywhere it appears
 * (badges, table rows, tiles, charts).
 */

export type SemanticColor = 'success' | 'warning' | 'error' | 'info' | 'neutral' | 'primary'

// ---------------------------------------------------------------------------
// Run states
// ---------------------------------------------------------------------------

const RUN_STATE_COLORS: Record<RunState, SemanticColor> = {
  'Requested': 'neutral',
  'Validated': 'neutral',
  'Initialized': 'info',
  'Confirmed': 'info',
  'Tracking': 'primary',
  'In Progress': 'success',
  'No Signal': 'warning',
  'Completed': 'neutral',
  'Cancelled': 'neutral',
  'Interrupted': 'error',
  'Short Turned': 'warning'
}

export function runStateColor(state: RunState | string): SemanticColor {
  return (RUN_STATE_COLORS as Record<string, SemanticColor>)[state] ?? 'neutral'
}

// ---------------------------------------------------------------------------
// Run flags
// ---------------------------------------------------------------------------

const RUN_FLAG_COLORS: Record<RunFlag, SemanticColor> = {
  STUCK: 'error',
  SILENT_VEHICLE: 'warning',
  CLAIM_MISMATCH: 'error'
}

export function runFlagColor(flag: RunFlag | string): SemanticColor {
  return (RUN_FLAG_COLORS as Record<string, SemanticColor>)[flag] ?? 'neutral'
}

const RUN_FLAG_LABELS: Record<RunFlag, string> = {
  STUCK: 'Stuck',
  SILENT_VEHICLE: 'Silent vehicle',
  CLAIM_MISMATCH: 'Claim mismatch'
}

export function runFlagLabel(flag: RunFlag | string): string {
  return (RUN_FLAG_LABELS as Record<string, string>)[flag] ?? flag
}

// ---------------------------------------------------------------------------
// MQTT verdicts
// ---------------------------------------------------------------------------

const MQTT_VERDICT_COLORS: Record<MqttVerdict, SemanticColor> = {
  accepted: 'success',
  dropped_no_current_run: 'neutral',
  dropped_bad_topic: 'warning',
  dropped_invalid_payload: 'warning',
  dropped_unknown_leaf: 'neutral',
  error: 'error'
}

export function mqttVerdictColor(verdict: MqttVerdict | string): SemanticColor {
  return (MQTT_VERDICT_COLORS as Record<string, SemanticColor>)[verdict] ?? 'neutral'
}

const MQTT_VERDICT_LABELS: Record<MqttVerdict, string> = {
  accepted: 'Accepted',
  dropped_no_current_run: 'No active run',
  dropped_bad_topic: 'Bad topic',
  dropped_invalid_payload: 'Invalid payload',
  dropped_unknown_leaf: 'Unknown leaf',
  error: 'Error'
}

export function mqttVerdictLabel(verdict: MqttVerdict | string): string {
  return (MQTT_VERDICT_LABELS as Record<string, string>)[verdict] ?? verdict
}

// ---------------------------------------------------------------------------
// Warnings
// ---------------------------------------------------------------------------

const WARNING_COLORS: Record<WarningLevel, SemanticColor> = {
  info: 'info',
  warn: 'warning',
  error: 'error'
}

export function warningColor(level: WarningLevel): SemanticColor {
  return WARNING_COLORS[level]
}

// ---------------------------------------------------------------------------
// Service / section health
// ---------------------------------------------------------------------------

export function healthColor(ok: boolean | null): SemanticColor {
  if (ok === null) return 'neutral'
  return ok ? 'success' : 'error'
}

// ---------------------------------------------------------------------------
// Freshness (age-based colouring, e.g. vehicle ping age)
// ---------------------------------------------------------------------------

/**
 * Generic freshness colour scale: fresh under `warnAt`, ageing until
 * `staleAt`, stale beyond it.
 */
export function freshnessColor(ageS: number | null, warnAt: number, staleAt: number): SemanticColor {
  if (ageS === null) return 'neutral'
  if (ageS <= warnAt) return 'success'
  if (ageS <= staleAt) return 'warning'
  return 'error'
}

// ---------------------------------------------------------------------------
// GTFS schedule expiry / coverage
// ---------------------------------------------------------------------------

/** Colour for a GTFS feed's days-until-expiry: healthy well before it lapses, warning close, error at/past it. */
export function gtfsExpiryColor(daysUntilExpiry: number | null): SemanticColor {
  if (daysUntilExpiry === null) return 'neutral'
  if (daysUntilExpiry <= 0) return 'error'
  if (daysUntilExpiry <= 14) return 'warning'
  return 'success'
}

/** Colour for "tracked / scheduled" coverage percentage: low coverage is worth noticing, not necessarily broken. */
export function gtfsCoverageColor(pct: number | null): SemanticColor {
  if (pct === null) return 'neutral'
  if (pct >= 90) return 'success'
  if (pct >= 50) return 'warning'
  return 'error'
}

const RUN_TRIP_ISSUE_LABELS: Record<RunTripIssueCode, string> = {
  trip_not_in_schedule: 'Trip not in schedule',
  trip_not_scheduled_today: 'Trip not scheduled today'
}

export function runTripIssueLabel(issue: RunTripIssueCode | string): string {
  return (RUN_TRIP_ISSUE_LABELS as Record<string, string>)[issue] ?? issue
}

/** Link to the anchor for a MobilityData gtfs-realtime-validator rule id, e.g. "E003". */
export function mobilityDataRuleUrl(rule: string): string {
  return `https://github.com/MobilityData/gtfs-realtime-validator/blob/master/RULES.md#${rule}`
}

// ---------------------------------------------------------------------------
// Formatting helpers
// ---------------------------------------------------------------------------

/** Formats a duration in seconds as a short human string, e.g. "3s", "4m 12s", "1h 03m". */
export function formatDurationS(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || Number.isNaN(seconds)) return '—'
  const s = Math.max(0, Math.round(seconds))
  if (s < 60) return `${s}s`
  const minutes = Math.floor(s / 60)
  const remSeconds = s % 60
  if (minutes < 60) return `${minutes}m ${String(remSeconds).padStart(2, '0')}s`
  const hours = Math.floor(minutes / 60)
  const remMinutes = minutes % 60
  return `${hours}h ${String(remMinutes).padStart(2, '0')}m`
}

/** Formats an "age" (seconds since something happened) as "3s ago" / "—" when unknown. */
export function formatAgeS(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || Number.isNaN(seconds)) return '—'
  return `${formatDurationS(seconds)} ago`
}

export function formatLatencyMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || Number.isNaN(ms)) return '—'
  if (ms < 1000) return `${Math.round(ms)} ms`
  return `${(ms / 1000).toFixed(2)} s`
}

/** Formats a GTFS start_time that may exceed 24h (e.g. "25:03:00" for a run past midnight). */
export function formatGtfsStartTime(startDate: string | null | undefined, startTime: string | null | undefined): string {
  if (!startTime) return '—'
  if (!startDate || startDate.length !== 8) return startTime
  const year = startDate.slice(0, 4)
  const month = startDate.slice(4, 6)
  const day = startDate.slice(6, 8)
  return `${year}-${month}-${day} ${startTime}`
}
