<script setup lang="ts">
import type { RunItem, TransitionItem, VehicleItem } from '~/types/ops'

const props = defineProps<{
  run: RunItem | null
  transitions: TransitionItem[]
  vehicle: VehicleItem | null
}>()

const open = defineModel<boolean>('open', { default: false })

const { interpolateAge } = useOpsSnapshot()

const runTransitions = computed(() => {
  if (!props.run) return []
  return props.transitions.filter(t => String(t.run_id) === String(props.run!.id))
})
</script>

<template>
  <USlideover v-model:open="open" :title="run ? `Run ${run.id}` : 'Run detail'">
    <template #body>
      <div v-if="run" class="flex flex-col gap-6">
        <section class="flex flex-col gap-2">
          <div class="flex items-center gap-2">
            <OpsRunStateBadge :state="run.state" />
            <span class="text-sm text-muted">for {{ formatDurationS(interpolateAge(run.state_age_s)) }}</span>
            <UBadge
              v-if="run.ended"
              color="neutral"
              variant="subtle"
              size="sm"
            >
              Ended
            </UBadge>
          </div>
          <OpsRunFlagBadges :flags="run.flags" />
        </section>

        <section class="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
          <div>
            <p class="text-xs text-muted">
              Route
            </p>
            <p class="text-highlighted">
              {{ run.route_id ?? '—' }}
            </p>
          </div>
          <div>
            <p class="text-xs text-muted">
              Trip
            </p>
            <p class="text-highlighted">
              {{ run.trip_id ?? '—' }}
            </p>
          </div>
          <div>
            <p class="text-xs text-muted">
              Direction
            </p>
            <p class="text-highlighted">
              {{ run.direction_id ?? '—' }}
            </p>
          </div>
          <div>
            <p class="text-xs text-muted">
              Start
            </p>
            <p class="text-highlighted">
              {{ formatGtfsStartTime(run.start_date, run.start_time) }}
            </p>
          </div>
          <div>
            <p class="text-xs text-muted">
              Vehicles
            </p>
            <p class="text-highlighted">
              {{ run.vehicle_ids.join(', ') || '—' }}
            </p>
          </div>
          <div>
            <p class="text-xs text-muted">
              Operators
            </p>
            <p class="text-highlighted">
              {{ run.operator_ids.join(', ') || '—' }}
            </p>
          </div>
        </section>

        <section class="flex flex-col gap-2">
          <p class="text-xs font-medium text-muted uppercase tracking-wide">
            Redis claims
          </p>
          <div class="flex flex-wrap gap-2 text-sm">
            <UBadge variant="subtle" :color="!run.ended && run.redis.in_set === null ? 'warning' : 'neutral'">
              set: {{ !run.ended && run.redis.in_set === null ? 'not in Redis' : (run.redis.in_set ?? '—') }}
            </UBadge>
            <UBadge variant="subtle" :color="healthColor(run.redis.vehicle_claim_ok)">
              vehicle claim {{ run.redis.vehicle_claim_ok === null ? 'n/a' : (run.redis.vehicle_claim_ok ? 'ok' : 'mismatch') }}
            </UBadge>
            <UBadge variant="subtle" :color="healthColor(run.redis.operator_claim_ok)">
              operator claim {{ run.redis.operator_claim_ok === null ? 'n/a' : (run.redis.operator_claim_ok ? 'ok' : 'mismatch') }}
            </UBadge>
          </div>
        </section>

        <section class="flex flex-col gap-2">
          <details class="group">
            <summary class="text-xs font-medium text-muted uppercase tracking-wide cursor-pointer select-none">
              Redis state
            </summary>
            <div class="mt-2 flex flex-col gap-3">
              <div class="flex flex-wrap gap-1.5">
                <UBadge
                  v-for="(present, name) in run.redis.present_keys"
                  :key="name"
                  variant="subtle"
                  :color="present ? 'success' : 'neutral'"
                  size="sm"
                >
                  {{ name }}: {{ present ? 'present' : 'absent' }}
                </UBadge>
              </div>
              <div v-if="run.redis.hash" class="text-sm">
                <ul class="flex flex-col gap-1">
                  <li
                    v-for="(value, field) in run.redis.hash"
                    :key="field"
                    class="flex items-center justify-between border-b border-default pb-1 last:border-0"
                  >
                    <span class="text-xs text-muted">{{ field }}</span>
                    <span class="text-highlighted font-mono text-xs">{{ value }}</span>
                  </li>
                </ul>
              </div>
              <p v-else class="text-sm text-muted">
                No `run:{{ run.id }}` hash (ended run, or not yet written).
              </p>
            </div>
          </details>
        </section>

        <section v-if="vehicle" class="flex flex-col gap-2">
          <p class="text-xs font-medium text-muted uppercase tracking-wide">
            Vehicle {{ vehicle.id }}
          </p>
          <div class="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
            <div>
              <p class="text-xs text-muted">
                Last ping
              </p>
              <UBadge :color="freshnessColor(interpolateAge(vehicle.last_ping_age_s), 30, 90)" variant="subtle" size="sm">
                {{ formatAgeS(interpolateAge(vehicle.last_ping_age_s)) }}
              </UBadge>
            </div>
            <div>
              <p class="text-xs text-muted">
                Status
              </p>
              <p class="text-highlighted">
                {{ vehicle.progression?.current_status ?? '—' }}
              </p>
            </div>
            <div>
              <p class="text-xs text-muted">
                Stop
              </p>
              <p class="text-highlighted">
                {{ vehicle.progression?.stop_id ?? '—' }} (seq {{ vehicle.progression?.current_stop_sequence ?? '—' }})
              </p>
            </div>
            <div>
              <p class="text-xs text-muted">
                Occupancy
              </p>
              <p class="text-highlighted">
                {{ vehicle.occupancy ?? '—' }}
              </p>
            </div>
          </div>
        </section>

        <section class="flex flex-col gap-2">
          <p class="text-xs font-medium text-muted uppercase tracking-wide">
            Recent transitions
          </p>
          <ul v-if="runTransitions.length" class="flex flex-col gap-1.5">
            <li v-for="(t, i) in runTransitions" :key="i" class="flex items-center justify-between text-sm border-b border-default pb-1.5 last:border-0">
              <span class="text-highlighted">{{ t.from ?? '—' }} → {{ t.to }}</span>
              <span class="text-xs text-muted">{{ t.event }} · {{ formatAgeS(interpolateAge(t.age_s)) }}</span>
            </li>
          </ul>
          <p v-else class="text-sm text-muted">
            No recent transitions for this run.
          </p>
        </section>
      </div>
    </template>
  </USlideover>
</template>
