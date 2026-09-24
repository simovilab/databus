import type { MqttRecentItem, OpsSnapshot, RunItem, RunState } from '~/types/ops'

/**
 * Realistic mock data for `/api/ops/snapshot`, served when NUXT_OPS_MOCK=true
 * (or `?mock=1`). Ages are derived from wall-clock time so the UI can be
 * developed/demoed against a live-feeling feed without the Django backend.
 *
 * Deliberately includes, on every response:
 * - a vehicle whose last_ping_age_s grows without bound (goes stale over time)
 * - one run flagged STUCK
 * - one run flagged SILENT_VEHICLE
 * - one section that periodically reports ok: false (services), to exercise
 *   the "one failing section never breaks the page" requirement
 */

// Fixed reference point so ages grow monotonically across polls, for as
// long as this server process stays up.
const BOOT_MS = Date.now()

function elapsedS(): number {
  return (Date.now() - BOOT_MS) / 1000
}

// Cycles smoothly between 0 and `amplitude`, with period `periodS`.
function oscillate(periodS: number, amplitude: number, phase = 0): number {
  const t = elapsedS() + phase
  return (amplitude / 2) * (1 + Math.sin((2 * Math.PI * t) / periodS))
}

const RUN_STATES: RunState[] = [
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
]

function buildServices() {
  // Fails for 8 of every 45 seconds, to demo a section-level outage.
  const cyclePos = elapsedS() % 45
  if (cyclePos < 8) {
    return {
      ok: false as const,
      error: 'database connection pool exhausted (mock failure window)'
    }
  }

  return {
    ok: true as const,
    database: {
      ok: true,
      latency_ms: Math.round(4 + oscillate(20, 6))
    },
    redis: {
      ok: true,
      latency_ms: Math.round(1 + oscillate(15, 3)),
      used_memory_mb: Math.round(48 + oscillate(120, 12)),
      keys: Math.round(1200 + oscillate(60, 300))
    },
    broker: {
      ok: true,
      queues: [
        { name: 'gtfs_rt.vehicle_positions', depth: Math.round(oscillate(10, 4)), consumers: 2 },
        { name: 'gtfs_rt.trip_updates', depth: Math.round(oscillate(12, 3)), consumers: 2 },
        { name: 'run_lifecycle.events', depth: Math.round(oscillate(8, 5)), consumers: 3 }
      ]
    },
    celery: {
      ok: true,
      workers: [
        { name: 'worker-gtfs@databus', active: Math.round(oscillate(6, 3)), queues: ['gtfs_rt.vehicle_positions', 'gtfs_rt.trip_updates'] },
        { name: 'worker-lifecycle@databus', active: Math.round(oscillate(4, 2)), queues: ['run_lifecycle.events'] }
      ]
    },
    mqtt: buildMqtt()
  }
}

function buildMqtt() {
  const recent = buildMqttRecent()
  return {
    ok: true,
    last_message_age_s: Math.round(oscillate(6, 3)),
    recent,
    verdict_counts: mqttVerdictCounts(recent)
  }
}

// A rotating window of realistic recent MQTT events — mostly accepted, with
// an occasional drop, to exercise the "Recent MQTT" table without ever
// triggering MQTT_ALL_DROPPED (which needs 10 consecutive non-accepted).
const MQTT_RECENT_TEMPLATE: Array<Pick<MqttRecentItem, 'topic' | 'vehicle_id' | 'kind' | 'verdict' | 'reason' | 'run_id' | 'payload_summary'>> = [
  { topic: 'transit/vehicle/V-12/position', vehicle_id: 'V-12', kind: 'position', verdict: 'accepted', reason: null, run_id: 1001, payload_summary: { latitude: 9.9333, longitude: -84.0833, speed: 8.2 } },
  { topic: 'transit/vehicle/V-12/occupancy', vehicle_id: 'V-12', kind: 'occupancy', verdict: 'accepted', reason: null, run_id: 1001, payload_summary: { occupancy_status: 'FEW_SEATS_AVAILABLE' } },
  { topic: 'transit/vehicle/V-07/position', vehicle_id: 'V-07', kind: 'position', verdict: 'dropped_no_current_run', reason: 'no active run for vehicle', run_id: null, payload_summary: null },
  { topic: 'transit/vehicle/V-03/position', vehicle_id: 'V-03', kind: 'position', verdict: 'accepted', reason: null, run_id: 1002, payload_summary: { latitude: 9.935, longitude: -84.09, speed: 0 } },
  { topic: 'transit/vehicle/V-03/position', vehicle_id: 'V-03', kind: 'position', verdict: 'dropped_invalid_payload', reason: 'invalid position payload', run_id: 1002, payload_summary: null }
]

function buildMqttRecent(): MqttRecentItem[] {
  const cycle = Math.floor(elapsedS() / 3) % MQTT_RECENT_TEMPLATE.length
  return MQTT_RECENT_TEMPLATE.map((entry, i) => ({
    ...entry,
    age_s: Math.round(((i + MQTT_RECENT_TEMPLATE.length - cycle) % MQTT_RECENT_TEMPLATE.length) * 3 + oscillate(3, 1))
  })).sort((a, b) => a.age_s - b.age_s)
}

function mqttVerdictCounts(recent: MqttRecentItem[]): Record<string, number> {
  return recent.reduce<Record<string, number>>((counts, item) => {
    counts[item.verdict] = (counts[item.verdict] ?? 0) + 1
    return counts
  }, {})
}

// GTFS-RT validation is realistically "mostly TRIP_START_MISSING": real
// runs never populate trip start_date/start_time (seen live), a warn-level
// finding on nearly every entity. An occasional 5-of-45s window adds a
// STOP_ID_UNKNOWN error to exercise the error-badge/GTFS_RT_ERRORS path.
function buildValidation(entities: number, exampleIds: string[]) {
  const errorWindow = elapsedS() % 45 < 5
  return {
    TRIP_START_MISSING: {
      count: entities,
      severity: 'warn' as const,
      rule: 'E006',
      examples: exampleIds.slice(0, 3)
    },
    ...(errorWindow
      ? {
          STOP_ID_UNKNOWN: {
            count: 2,
            severity: 'error' as const,
            rule: 'E011',
            examples: exampleIds.slice(0, 2)
          }
        }
      : {})
  }
}

function buildFeeds() {
  // trip_updates has never built for 6 of every 30 seconds, to exercise the
  // FEED_NEVER_BUILT warning and the "never built" null rendering.
  const neverBuiltWindow = elapsedS() % 30 < 6

  return {
    ok: true as const,
    vehicle_positions: {
      last_built_age_s: Math.round(oscillate(10, 9)),
      header_timestamp: Math.floor(Date.now() / 1000),
      entities: 34,
      stale_excluded: 2,
      max_age_s: 120,
      last_error: null,
      last_error_age_s: null,
      validation: buildValidation(34, ['V-12', 'V-07', 'V-03'])
    },
    trip_updates: neverBuiltWindow
      ? {
          last_built_age_s: null,
          header_timestamp: null,
          entities: null,
          // Demo data for the FEED_STALE-with-error rendering.
          last_error: 'KeyError: missing trip_id for run 1002',
          last_error_age_s: Math.round(elapsedS() % 30),
          validation: null
        }
      : {
          last_built_age_s: Math.round(oscillate(12, 10)),
          header_timestamp: Math.floor(Date.now() / 1000),
          entities: 21,
          last_error: null,
          last_error_age_s: null,
          validation: buildValidation(21, ['V-12', 'V-03'])
        }
  }
}

function buildRuns() {
  const items: RunItem[] = [
    {
      id: 1001,
      state: 'In Progress' as RunState,
      state_age_s: Math.round(120 + oscillate(200, 60)),
      ended: false,
      route_id: 'R-101',
      trip_id: 'T-101-AM-1',
      direction_id: 0,
      start_date: currentStartDate(),
      start_time: '08:15:00',
      vehicle_ids: ['V-12'],
      operator_ids: ['OP-4'],
      // In Progress is a claim-holding state.
      redis: {
        in_set: 'active_runs',
        vehicle_claim_ok: true,
        operator_claim_ok: true,
        present_keys: {
          hash: true,
          trip: true,
          vehicle_stop_status: true,
          congestion_level: false,
          stop_time_updates: true,
          last_seen: true
        },
        hash: {
          run_lifecycle_state: 'In Progress',
          trip_id: 'T-101-AM-1',
          route_id: 'R-101',
          vehicle: 'V-12',
          operator: 'OP-4'
        }
      },
      flags: []
    },
    {
      // STUCK: state_age_s far exceeds stuck_threshold_s (300s below).
      id: 1002,
      state: 'Confirmed' as RunState,
      state_age_s: Math.round(600 + elapsedS()),
      ended: false,
      route_id: 'R-205',
      trip_id: 'T-205-AM-3',
      direction_id: 1,
      start_date: currentStartDate(),
      start_time: '08:30:00',
      vehicle_ids: ['V-27'],
      operator_ids: ['OP-9'],
      redis: {
        in_set: 'pending_confirmation',
        vehicle_claim_ok: true,
        operator_claim_ok: false,
        present_keys: {
          hash: true,
          trip: true,
          vehicle_stop_status: false,
          congestion_level: false,
          stop_time_updates: false,
          last_seen: false
        },
        hash: {
          run_lifecycle_state: 'Confirmed',
          trip_id: 'T-205-AM-3',
          route_id: 'R-205',
          vehicle: 'V-27',
          operator: 'OP-9'
        }
      },
      flags: ['STUCK', 'CLAIM_MISMATCH']
    },
    {
      // SILENT_VEHICLE: tracking but its vehicle stopped pinging.
      id: 1003,
      state: 'Tracking' as RunState,
      state_age_s: Math.round(90 + oscillate(150, 40)),
      ended: false,
      route_id: 'R-310',
      trip_id: 'T-310-PM-1',
      direction_id: 0,
      start_date: currentStartDate(),
      start_time: '14:00:00',
      vehicle_ids: ['V-41'],
      operator_ids: ['OP-15'],
      // Tracking is a claim-holding state.
      redis: {
        in_set: 'active_runs',
        vehicle_claim_ok: true,
        operator_claim_ok: true,
        present_keys: {
          hash: true,
          trip: true,
          vehicle_stop_status: true,
          congestion_level: false,
          stop_time_updates: true,
          last_seen: false
        },
        hash: {
          run_lifecycle_state: 'Tracking',
          trip_id: 'T-310-PM-1',
          route_id: 'R-310',
          vehicle: 'V-41',
          operator: 'OP-15'
        }
      },
      flags: ['SILENT_VEHICLE']
    },
    {
      id: 1004,
      state: 'No Signal' as RunState,
      state_age_s: Math.round(30 + oscillate(90, 20)),
      ended: false,
      route_id: 'R-118',
      trip_id: 'T-118-AM-2',
      direction_id: 1,
      start_date: currentStartDate(),
      start_time: '09:05:00',
      vehicle_ids: ['V-19'],
      operator_ids: ['OP-2'],
      // No Signal is a claim-holding state.
      redis: {
        in_set: 'active_runs',
        vehicle_claim_ok: true,
        operator_claim_ok: true,
        present_keys: {
          hash: true,
          trip: true,
          vehicle_stop_status: true,
          congestion_level: false,
          stop_time_updates: false,
          last_seen: true
        },
        hash: {
          run_lifecycle_state: 'No Signal',
          trip_id: 'T-118-AM-2',
          route_id: 'R-118',
          vehicle: 'V-19',
          operator: 'OP-2'
        }
      },
      flags: []
    },
    {
      id: 998,
      state: 'Completed' as RunState,
      state_age_s: Math.round(400 + elapsedS()),
      ended: true,
      route_id: 'R-101',
      trip_id: 'T-101-AM-0',
      direction_id: 0,
      start_date: currentStartDate(),
      start_time: '07:00:00',
      vehicle_ids: ['V-12'],
      operator_ids: ['OP-4'],
      // Completed: claims released, not a claim-holding state.
      redis: {
        in_set: null,
        vehicle_claim_ok: null,
        operator_claim_ok: null,
        present_keys: {
          hash: false,
          trip: false,
          vehicle_stop_status: false,
          congestion_level: false,
          stop_time_updates: false,
          last_seen: false
        },
        hash: null
      },
      flags: []
    },
    {
      id: 997,
      state: 'Cancelled' as RunState,
      state_age_s: Math.round(1200 + elapsedS()),
      ended: true,
      route_id: 'R-205',
      trip_id: 'T-205-AM-1',
      direction_id: 1,
      start_date: currentStartDate(),
      start_time: '06:45:00',
      vehicle_ids: [],
      operator_ids: [],
      // Cancelled: claims released, not a claim-holding state.
      redis: {
        in_set: null,
        vehicle_claim_ok: null,
        operator_claim_ok: null,
        present_keys: {
          hash: false,
          trip: false,
          vehicle_stop_status: false,
          congestion_level: false,
          stop_time_updates: false,
          last_seen: false
        },
        hash: null
      },
      flags: []
    },
    {
      // Just requested: no lifecycle transition yet, so state_age_s and
      // the not-yet-scheduled start_date/start_time are all unknown/null.
      id: 1005,
      state: 'Requested' as RunState,
      state_age_s: null,
      ended: false,
      route_id: 'R-450',
      trip_id: 'T-450-PM-1',
      direction_id: 0,
      start_date: null,
      start_time: null,
      vehicle_ids: [],
      operator_ids: [],
      // Requested: claim not written until Validated -> Initialized.
      redis: {
        in_set: null,
        vehicle_claim_ok: null,
        operator_claim_ok: null,
        present_keys: {
          hash: false,
          trip: false,
          vehicle_stop_status: false,
          congestion_level: false,
          stop_time_updates: false,
          last_seen: false
        },
        hash: null
      },
      flags: []
    }
  ]

  const counts_by_state: Record<string, number> = Object.fromEntries(RUN_STATES.map(s => [s, 0]))
  for (const item of items) {
    counts_by_state[item.state] = (counts_by_state[item.state] ?? 0) + 1
  }

  return {
    ok: true as const,
    stuck_threshold_s: 300,
    recently_ended_window_s: 900,
    counts_by_state,
    items
  }
}

function buildVehicles() {
  return {
    ok: true as const,
    items: [
      {
        id: 'V-12',
        current_run_id: 1001,
        last_ping_age_s: Math.round(oscillate(8, 5)),
        stale: false,
        position: { lat: 9.9333, lon: -84.0833, speed: 8.4, bearing: 172 },
        progression: { current_status: 'IN_TRANSIT_TO', stop_id: 'STOP-045', current_stop_sequence: 7 },
        occupancy: 'MANY_SEATS_AVAILABLE'
      },
      {
        // Goes stale over time: last_ping_age_s grows unbounded from boot.
        id: 'V-27',
        current_run_id: 1002,
        last_ping_age_s: Math.round(elapsedS()),
        stale: elapsedS() > 90,
        position: { lat: 9.9281, lon: -84.0907, speed: 0, bearing: 90 },
        progression: { current_status: 'STOPPED_AT', stop_id: 'STOP-112', current_stop_sequence: 3 },
        occupancy: 'FEW_SEATS_AVAILABLE'
      },
      {
        id: 'V-41',
        current_run_id: 1003,
        last_ping_age_s: Math.round(60 + oscillate(60, 30)),
        stale: false,
        position: { lat: 9.9412, lon: -84.0765, speed: 5.1, bearing: 260 },
        progression: { current_status: 'IN_TRANSIT_TO', stop_id: 'STOP-201', current_stop_sequence: 12 },
        occupancy: 'STANDING_ROOM_ONLY'
      },
      {
        id: 'V-19',
        current_run_id: 1004,
        last_ping_age_s: Math.round(20 + oscillate(40, 10)),
        stale: false,
        position: { lat: 9.9105, lon: -84.0651, speed: 0, bearing: 45 },
        progression: { current_status: 'STOPPED_AT', stop_id: 'STOP-078', current_stop_sequence: 1 },
        occupancy: null
      },
      {
        id: 'V-08',
        current_run_id: null,
        last_ping_age_s: null,
        stale: true,
        position: null,
        progression: null,
        occupancy: null
      }
    ]
  }
}

const GUARD_NAMES = ['can_confirm', 'can_start_tracking', 'can_complete', 'can_interrupt']

function buildRecentTransitions() {
  const items = [
    { run_id: 1001, event: 'ARRIVED_AT_STOP', from: 'IN_TRANSIT_TO', to: 'STOPPED_AT', age_s: Math.round(oscillate(20, 15)) },
    { run_id: 1004, event: 'SIGNAL_LOST', from: 'Tracking', to: 'No Signal', age_s: Math.round(30 + oscillate(60, 20)) },
    { run_id: 1003, event: 'PING_TIMEOUT', from: 'Tracking', to: 'Tracking', age_s: Math.round(90 + oscillate(60, 20)) },
    { run_id: 998, event: 'TRIP_COMPLETED', from: 'In Progress', to: 'Completed', age_s: Math.round(400 + elapsedS()) },
    { run_id: 997, event: 'CANCEL_REQUESTED', from: 'Requested', to: 'Cancelled', age_s: Math.round(1200 + elapsedS()) },
    { run_id: 1002, event: 'CONFIRM_TIMEOUT', from: 'Confirmed', to: 'Confirmed', age_s: Math.round(600 + elapsedS()) }
  ]

  const rejected_by_guard: Record<string, number> = {}
  for (const [i, name] of GUARD_NAMES.entries()) {
    rejected_by_guard[name] = Math.round(oscillate(30 + i * 10, 6, i * 5))
  }

  return {
    ok: true as const,
    items,
    rejected_by_guard
  }
}

const BEAT_TASKS: Array<{ name: string, interval_s: number }> = [
  { name: 'schedule_engine.tasks.build_vehicle_positions', interval_s: 15 },
  { name: 'schedule_engine.tasks.build_trip_updates', interval_s: 15 },
  { name: 'realtime_engine.tasks.scan_stale_runs', interval_s: 30 },
  { name: 'realtime_engine.tasks.fetch_positions', interval_s: 10 },
  { name: 'schedule_engine.tasks.build_schedule', interval_s: 86400 }
]

function buildTasks() {
  // realtime_engine.tasks.scan_stale_runs goes overdue for 10 of every 60
  // seconds, to exercise TASK_OVERDUE without ever tripping SCHEDULER_DOWN.
  const overdueWindow = elapsedS() % 60 < 10

  const items = BEAT_TASKS.map(({ name, interval_s }) => {
    const overdue = overdueWindow && name === 'realtime_engine.tasks.scan_stale_runs'
    const lastStartedAgeS = overdue ? interval_s * 4 : Math.round(oscillate(interval_s, interval_s * 0.6))
    return {
      name,
      interval_s,
      last_started_age_s: lastStartedAgeS,
      last_finished_age_s: Math.max(0, lastStartedAgeS - 1),
      duration_ms: Math.round(20 + oscillate(20, 60)),
      last_status: 'ok' as const,
      last_error: null
    }
  })

  return {
    ok: true as const,
    items,
    position_poll: {
      sensors_active: 4,
      sensors_in_service: 3,
      readings_received: 3,
      readings_published: 3,
      failure_count: 0,
      failures: [],
      duration_ms: Math.round(80 + oscillate(10, 40)),
      age_s: Math.round(oscillate(10, 9))
    }
  }
}

function buildRedisInventory() {
  const families = [
    { name: 'ops', count: 9, orphan_count: 0, samples: ['ops:mqtt:recent', 'ops:task:build_schedule', 'ops:poll:positions'] },
    { name: 'run_hash', count: 6, orphan_count: 1, samples: ['run:1001', 'run:1002', 'run:1003'] },
    { name: 'run_trip', count: 6, orphan_count: 0, samples: ['run:1001:trip', 'run:1002:trip', 'run:1003:trip'] },
    { name: 'run_vehicle_stop_status', count: 4, orphan_count: 0, samples: ['run:1001:vehicle_stop_status', 'run:1003:vehicle_stop_status'] },
    { name: 'run_congestion_level', count: 0, orphan_count: 0, samples: [] },
    { name: 'run_stop_time_updates', count: 3, orphan_count: 0, samples: ['run:1001:stop_time_updates'] },
    { name: 'runs_last_seen', count: 5, orphan_count: 1, samples: ['runs:last_seen:1001', 'runs:last_seen:1003'] },
    { name: 'runs:tracking', count: 1, orphan_count: 0, samples: ['runs:tracking'] },
    { name: 'runs:in_progress', count: 1, orphan_count: 0, samples: ['runs:in_progress'] },
    { name: 'vehicle_position', count: 6, orphan_count: 0, samples: ['vehicle:V-12:position', 'vehicle:V-27:position'] },
    { name: 'vehicle_occupancy', count: 3, orphan_count: 0, samples: ['vehicle:V-12:occupancy'] },
    { name: 'vehicle_metadata', count: 6, orphan_count: 0, samples: ['vehicle:V-12:metadata'] },
    { name: 'vehicle_current_run', count: 4, orphan_count: 0, samples: ['vehicle:V-12:current_run'] },
    { name: 'operator_current_run', count: 4, orphan_count: 0, samples: ['operator:OP-4:current_run'] },
    { name: 'trip_current_run', count: 4, orphan_count: 0, samples: ['trip:T-101-AM-1:current_run'] },
    { name: 'unknown', count: 0, orphan_count: 0, samples: [] }
  ]

  return {
    ok: true as const,
    computed_age_s: Math.round(oscillate(15, 12)),
    truncated: false,
    total_keys: families.reduce((sum, f) => sum + f.count, 0),
    orphan_total: 2,
    orphan_examples: ['run:996', 'runs:last_seen:996'],
    families
  }
}

function buildGtfsSchedule() {
  const validityEnd = new Date()
  validityEnd.setDate(validityEnd.getDate() + 65)
  const daysUntilExpiry = 65

  return {
    ok: true as const,
    computed_age_s: Math.round(oscillate(60, 20)),
    feed_id: 'bucr-20260813',
    feed_version: 'v.20260813',
    retrieved_at: new Date(Date.now() - 30 * 86400 * 1000).toISOString(),
    validity_start: '2026-08-10',
    validity_end: validityEnd.toISOString().slice(0, 10),
    days_until_expiry: daysUntilExpiry,
    service_active_today: true,
    trips_scheduled_today: 122,
    counts: { routes: 1, stops: 22, trips: 122 }
  }
}

function buildGtfsCoverage() {
  const scheduledNow = 3
  const trackedNow = 2
  return {
    ok: true as const,
    computed_age_s: Math.round(oscillate(30, 10)),
    scheduled_now: scheduledNow,
    tracked_now: trackedNow,
    coverage_pct: Math.round((100 * trackedNow) / scheduledNow * 10) / 10,
    untracked_trips: [
      {
        trip_id: 'T-104-PM-2',
        route_id: 'route-1',
        scheduled_start: '17:10:00',
        scheduled_end: '18:05:00'
      }
    ],
    run_trip_issues: [
      { run_id: '1004', trip_id: 'T-999-GHOST', issue: 'trip_not_in_schedule' as const }
    ]
  }
}

function buildGtfs() {
  return {
    schedule: buildGtfsSchedule(),
    coverage: buildGtfsCoverage()
  }
}

function currentStartDate(): string {
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, '0')
  const d = String(now.getDate()).padStart(2, '0')
  return `${y}${m}${d}`
}

export function buildOpsFixtureSnapshot(): OpsSnapshot {
  const warnings: OpsSnapshot['warnings'] = [
    { level: 'warn', code: 'RUN_STUCK', ref: '1002', msg: 'Run 1002 has been stuck in Confirmed for over 10 minutes.' },
    { level: 'warn', code: 'SILENT_VEHICLE', ref: 'V-27', msg: 'Vehicle V-27 has not pinged recently.' },
    { level: 'warn', code: 'REDIS_ORPHANS', ref: 'redis_inventory', msg: '2 orphaned Redis key(s) found (top family: run_hash).' },
    { level: 'error', code: 'RUN_TRIP_NOT_IN_SCHEDULE', ref: '1004', msg: 'Run 1004 has trip_id \'T-999-GHOST\' (trip_not_in_schedule).' }
  ]

  return {
    generated_at: new Date().toISOString(),
    poll_interval_s: 3,
    warnings,
    services: buildServices(),
    feeds: buildFeeds(),
    runs: buildRuns(),
    vehicles: buildVehicles(),
    recent_transitions: buildRecentTransitions(),
    tasks: buildTasks(),
    redis_inventory: buildRedisInventory(),
    gtfs: buildGtfs()
  }
}
