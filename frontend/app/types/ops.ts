import * as z from 'zod'

/**
 * Types and zod schemas for the `/api/ops/snapshot` contract (v1).
 *
 * Every section of the snapshot carries its own `ok` flag. When `ok` is
 * false the other fields on that section may be missing entirely, so each
 * section is modelled as a discriminated union on `ok` rather than a single
 * object with optional fields. This lets the UI render each section
 * independently: one failing section never breaks parsing of the rest.
 */

// ---------------------------------------------------------------------------
// Shared primitives
// ---------------------------------------------------------------------------

export const warningLevelSchema = z.enum(['info', 'warn', 'error'])
export type WarningLevel = z.infer<typeof warningLevelSchema>

export const warningSchema = z.object({
  level: warningLevelSchema,
  code: z.string(),
  ref: z.string().nullish(),
  msg: z.string()
})
export type OpsWarning = z.infer<typeof warningSchema>

export const runFlagSchema = z.enum(['STUCK', 'SILENT_VEHICLE', 'CLAIM_MISMATCH'])
export type RunFlag = z.infer<typeof runFlagSchema>

export const runStateSchema = z.enum([
  'Requested',
  'Validated',
  'Initialized',
  'Confirmed',
  'Tracking',
  'In Progress',
  'No Signal',
  'Completed',
  'Cancelled',
  'Interrupted',
  'Short Turned'
])
export type RunState = z.infer<typeof runStateSchema>

export const RUN_STATES = runStateSchema.options

// Helper: builds a discriminated-by-`ok` union of an "ok" shape and a
// generic failure shape carrying an `error` message.
function okOrError<T extends z.ZodRawShape>(shape: T) {
  return z.discriminatedUnion('ok', [
    z.object({ ok: z.literal(true), ...shape }),
    z.object({ ok: z.literal(false), error: z.string() })
  ])
}

// ---------------------------------------------------------------------------
// services
// ---------------------------------------------------------------------------

const databaseSchema = z.object({
  ok: z.boolean(),
  latency_ms: z.number().nullish()
})

const redisSchema = z.object({
  ok: z.boolean(),
  latency_ms: z.number().nullish(),
  used_memory_mb: z.number().nullish(),
  keys: z.number().nullish()
})

const brokerQueueSchema = z.object({
  name: z.string(),
  depth: z.number(),
  consumers: z.number()
})

const brokerSchema = z.object({
  ok: z.boolean(),
  queues: z.array(brokerQueueSchema).nullish()
})

const celeryWorkerSchema = z.object({
  name: z.string(),
  active: z.number(),
  queues: z.array(z.string())
})

const celerySchema = z.object({
  ok: z.boolean(),
  workers: z.array(celeryWorkerSchema).nullish()
})

export const mqttVerdictSchema = z.enum([
  'accepted',
  'dropped_no_current_run',
  'dropped_bad_topic',
  'dropped_invalid_payload',
  'dropped_unknown_leaf',
  'error'
])
export type MqttVerdict = z.infer<typeof mqttVerdictSchema>

export const mqttKindSchema = z.enum(['position', 'occupancy', 'unknown'])
export type MqttKind = z.infer<typeof mqttKindSchema>

const mqttRecentItemSchema = z.object({
  age_s: z.number().nullable(),
  topic: z.string().nullable(),
  vehicle_id: z.union([z.string(), z.number()]).nullable(),
  kind: mqttKindSchema,
  verdict: mqttVerdictSchema,
  reason: z.string().nullable(),
  run_id: z.union([z.string(), z.number()]).nullable(),
  payload_summary: z.record(z.string(), z.union([z.string(), z.number()])).nullable()
})
export type MqttRecentItem = z.infer<typeof mqttRecentItemSchema>

const mqttSchema = z.object({
  ok: z.boolean(),
  last_message_age_s: z.number().nullish(),
  recent: z.array(mqttRecentItemSchema).nullish(),
  verdict_counts: z.record(z.string(), z.number()).nullish()
})

export const servicesSectionSchema = okOrError({
  database: databaseSchema,
  redis: redisSchema,
  broker: brokerSchema,
  celery: celerySchema,
  mqtt: mqttSchema
})
export type ServicesSection = z.infer<typeof servicesSectionSchema>

// ---------------------------------------------------------------------------
// feeds
// ---------------------------------------------------------------------------

// One code's worth of GTFS-Realtime validation findings for a just-built
// feed (schedule_engine/validation.py's per-code summary). `rule` is a
// MobilityData gtfs-realtime-validator rule id (e.g. "E003") when the check
// matches one, null when it's databus-specific. `examples` holds up to 3
// entity ids.
const gtfsRtValidationIssueSchema = z.object({
  count: z.number(),
  severity: z.enum(['error', 'warn']),
  rule: z.string().nullable(),
  examples: z.array(z.string())
})
export type GtfsRtValidationIssue = z.infer<typeof gtfsRtValidationIssueSchema>

// Keyed by validation code (e.g. "TRIP_ID_UNKNOWN"). Null when validation
// has never run for this feed build.
const gtfsRtValidationSchema = z.record(z.string(), gtfsRtValidationIssueSchema)
export type GtfsRtValidation = z.infer<typeof gtfsRtValidationSchema>

const vehiclePositionsSchema = z.object({
  last_built_age_s: z.number().nullable(),
  header_timestamp: z.number().nullish(),
  entities: z.number().nullable(),
  stale_excluded: z.number().nullable(),
  max_age_s: z.number(),
  // Short exception type + message from the most recent build failure;
  // null once the next build succeeds or no failure was ever recorded.
  last_error: z.string().nullable(),
  last_error_age_s: z.number().nullable(),
  validation: gtfsRtValidationSchema.nullable()
})

const tripUpdatesSchema = z.object({
  last_built_age_s: z.number().nullable(),
  header_timestamp: z.number().nullish(),
  entities: z.number().nullable(),
  last_error: z.string().nullable(),
  last_error_age_s: z.number().nullable(),
  validation: gtfsRtValidationSchema.nullable()
})

export const feedsSectionSchema = okOrError({
  vehicle_positions: vehiclePositionsSchema,
  trip_updates: tripUpdatesSchema
})
export type FeedsSection = z.infer<typeof feedsSectionSchema>

// ---------------------------------------------------------------------------
// runs
// ---------------------------------------------------------------------------

// Names of the run-scoped Redis keys reported by `redis.present_keys`, one
// per run (see backend `ops/collectors/runs.py` RUN_KEY_NAMES).
export const runRedisKeyNameSchema = z.enum([
  'hash',
  'trip',
  'vehicle_stop_status',
  'congestion_level',
  'stop_time_updates',
  'last_seen'
])
export type RunRedisKeyName = z.infer<typeof runRedisKeyNameSchema>

const runRedisSchema = z.object({
  in_set: z.string().nullable(),
  // null ("not applicable") when the run isn't in a claim-holding lifecycle
  // state (Initialized/Confirmed/Tracking/In Progress/No Signal).
  vehicle_claim_ok: z.boolean().nullable(),
  operator_claim_ok: z.boolean().nullable(),
  // Which run-scoped keys exist right now, keyed by name.
  present_keys: z.record(runRedisKeyNameSchema, z.boolean()),
  // The flattened `run:<id>` hash, non-ended runs only; null for ended runs
  // (the lifecycle tears the key down) or when it isn't present.
  hash: z.record(z.string(), z.string()).nullable()
})

const runItemSchema = z.object({
  id: z.union([z.string(), z.number()]),
  state: runStateSchema,
  state_age_s: z.number().nullable(),
  ended: z.boolean(),
  route_id: z.string().nullish(),
  trip_id: z.string().nullish(),
  direction_id: z.number().nullish(),
  start_date: z.string().nullable(),
  start_time: z.string().nullable(),
  vehicle_ids: z.array(z.union([z.string(), z.number()])),
  operator_ids: z.array(z.union([z.string(), z.number()])),
  redis: runRedisSchema,
  flags: z.array(runFlagSchema)
})
export type RunItem = z.infer<typeof runItemSchema>

const countsByStateSchema = z.record(z.string(), z.number())

export const runsSectionSchema = okOrError({
  stuck_threshold_s: z.number(),
  recently_ended_window_s: z.number(),
  counts_by_state: countsByStateSchema,
  items: z.array(runItemSchema)
})
export type RunsSection = z.infer<typeof runsSectionSchema>

// ---------------------------------------------------------------------------
// vehicles
// ---------------------------------------------------------------------------

const vehiclePositionSchema = z.object({
  lat: z.number(),
  lon: z.number(),
  speed: z.number().nullish(),
  bearing: z.number().nullish()
})

const vehicleProgressionSchema = z.object({
  current_status: z.string().nullish(),
  stop_id: z.string().nullish(),
  current_stop_sequence: z.number().nullish()
})

const vehicleItemSchema = z.object({
  id: z.union([z.string(), z.number()]),
  current_run_id: z.union([z.string(), z.number()]).nullable(),
  last_ping_age_s: z.number().nullable(),
  stale: z.boolean(),
  position: vehiclePositionSchema.nullable(),
  progression: vehicleProgressionSchema.nullable(),
  occupancy: z.union([z.string(), z.number()]).nullable()
})
export type VehicleItem = z.infer<typeof vehicleItemSchema>

export const vehiclesSectionSchema = okOrError({
  items: z.array(vehicleItemSchema)
})
export type VehiclesSection = z.infer<typeof vehiclesSectionSchema>

// ---------------------------------------------------------------------------
// recent_transitions
// ---------------------------------------------------------------------------

const transitionItemSchema = z.object({
  run_id: z.union([z.string(), z.number()]),
  event: z.string(),
  from: z.string().nullish(),
  to: z.string(),
  age_s: z.number()
})
export type TransitionItem = z.infer<typeof transitionItemSchema>

export const recentTransitionsSectionSchema = okOrError({
  items: z.array(transitionItemSchema),
  rejected_by_guard: z.record(z.string(), z.number()).nullish()
})
export type RecentTransitionsSection = z.infer<typeof recentTransitionsSectionSchema>

// ---------------------------------------------------------------------------
// tasks
// ---------------------------------------------------------------------------

const taskStatusSchema = z.enum(['ok', 'error'])
export type TaskStatus = z.infer<typeof taskStatusSchema>

const taskItemSchema = z.object({
  name: z.string(),
  interval_s: z.number(),
  last_started_age_s: z.number().nullable(),
  last_finished_age_s: z.number().nullable(),
  duration_ms: z.number().nullable(),
  last_status: taskStatusSchema.nullable(),
  last_error: z.string().nullable()
})
export type TaskItem = z.infer<typeof taskItemSchema>

const positionPollFailureSchema = z.object({
  sensor_id: z.string(),
  error: z.string()
})

const positionPollSchema = z.object({
  sensors_active: z.number(),
  sensors_in_service: z.number(),
  readings_received: z.number(),
  readings_published: z.number(),
  failure_count: z.number(),
  failures: z.array(positionPollFailureSchema),
  duration_ms: z.number(),
  age_s: z.number().nullable()
})
export type PositionPoll = z.infer<typeof positionPollSchema>

export const tasksSectionSchema = okOrError({
  items: z.array(taskItemSchema),
  position_poll: positionPollSchema.nullable()
})
export type TasksSection = z.infer<typeof tasksSectionSchema>

// ---------------------------------------------------------------------------
// redis_inventory
// ---------------------------------------------------------------------------

const redisKeyFamilySchema = z.object({
  name: z.string(),
  count: z.number(),
  orphan_count: z.number(),
  samples: z.array(z.string())
})
export type RedisKeyFamily = z.infer<typeof redisKeyFamilySchema>

export const redisInventorySectionSchema = okOrError({
  computed_age_s: z.number(),
  truncated: z.boolean(),
  total_keys: z.number(),
  orphan_total: z.number(),
  orphan_examples: z.array(z.string()),
  families: z.array(redisKeyFamilySchema)
})
export type RedisInventorySection = z.infer<typeof redisInventorySectionSchema>

// ---------------------------------------------------------------------------
// gtfs.schedule / gtfs.coverage
// ---------------------------------------------------------------------------

const gtfsEntityCountsSchema = z.object({
  routes: z.number(),
  stops: z.number(),
  trips: z.number()
})

export const gtfsScheduleSectionSchema = okOrError({
  computed_age_s: z.number(),
  feed_id: z.string().nullable(),
  feed_version: z.string().nullable(),
  retrieved_at: z.string().nullable(),
  validity_start: z.string().nullable(),
  validity_end: z.string().nullable(),
  days_until_expiry: z.number().nullable(),
  service_active_today: z.boolean(),
  trips_scheduled_today: z.number(),
  counts: gtfsEntityCountsSchema
})
export type GtfsScheduleSection = z.infer<typeof gtfsScheduleSectionSchema>

const gtfsUntrackedTripSchema = z.object({
  trip_id: z.string(),
  route_id: z.string().nullable(),
  scheduled_start: z.string(),
  scheduled_end: z.string()
})

export const runTripIssueCodeSchema = z.enum([
  'trip_not_in_schedule',
  'trip_not_scheduled_today'
])
export type RunTripIssueCode = z.infer<typeof runTripIssueCodeSchema>

const runTripIssueSchema = z.object({
  run_id: z.union([z.string(), z.number()]),
  trip_id: z.string(),
  issue: runTripIssueCodeSchema
})

export const gtfsCoverageSectionSchema = okOrError({
  computed_age_s: z.number(),
  scheduled_now: z.number(),
  tracked_now: z.number(),
  coverage_pct: z.number().nullable(),
  untracked_trips: z.array(gtfsUntrackedTripSchema),
  run_trip_issues: z.array(runTripIssueSchema)
})
export type GtfsCoverageSection = z.infer<typeof gtfsCoverageSectionSchema>

export const gtfsSectionSchema = z.object({
  schedule: gtfsScheduleSectionSchema,
  coverage: gtfsCoverageSectionSchema
})
export type GtfsSection = z.infer<typeof gtfsSectionSchema>

// ---------------------------------------------------------------------------
// top level
// ---------------------------------------------------------------------------

export const opsSnapshotSchema = z.object({
  generated_at: z.string(),
  poll_interval_s: z.number(),
  warnings: z.array(warningSchema),
  services: servicesSectionSchema,
  feeds: feedsSectionSchema,
  runs: runsSectionSchema,
  vehicles: vehiclesSectionSchema,
  recent_transitions: recentTransitionsSectionSchema,
  tasks: tasksSectionSchema,
  redis_inventory: redisInventorySectionSchema,
  gtfs: gtfsSectionSchema
})
export type OpsSnapshot = z.infer<typeof opsSnapshotSchema>

// ---------------------------------------------------------------------------
// API-level envelope returned by our own Nitro route
// ---------------------------------------------------------------------------

export const opsSnapshotStatusSchema = z.enum([
  'ok',
  'unauthenticated',
  'unreachable',
  'invalid'
])
export type OpsSnapshotStatus = z.infer<typeof opsSnapshotStatusSchema>

export interface OpsSnapshotResponse {
  status: OpsSnapshotStatus
  snapshot?: OpsSnapshot
  /** Present when status !== 'ok', a human readable explanation. */
  message?: string
  /** Present when status === 'invalid': the zod issues, for developer debugging. */
  issues?: string[]
}
