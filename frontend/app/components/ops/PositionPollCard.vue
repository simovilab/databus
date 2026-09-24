<script setup lang="ts">
import type { PositionPoll } from '~/types/ops'

const props = defineProps<{
  poll: PositionPoll | null
}>()

const allFailed = computed(() =>
  !!props.poll && props.poll.sensors_in_service > 0 && props.poll.failure_count >= props.poll.sensors_in_service
)
</script>

<template>
  <div class="rounded-lg border border-default p-4">
    <div class="flex items-center justify-between">
      <p class="text-sm font-medium text-highlighted">
        Position poll (fetch_positions)
      </p>
      <UBadge
        v-if="poll"
        :color="allFailed ? 'error' : 'success'"
        variant="subtle"
        size="sm"
      >
        {{ allFailed ? 'all failed' : `${formatAgeS(poll.age_s)}` }}
      </UBadge>
    </div>

    <p v-if="!poll" class="mt-2 text-xs text-muted">
      No poll recorded yet.
    </p>
    <template v-else>
      <div class="mt-2 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs text-muted">
        <div>
          <p class="text-lg font-semibold text-highlighted">
            {{ poll.sensors_active }}
          </p>
          <p>active sensors</p>
        </div>
        <div>
          <p class="text-lg font-semibold text-highlighted">
            {{ poll.sensors_in_service }}
          </p>
          <p>in-service</p>
        </div>
        <div>
          <p class="text-lg font-semibold text-highlighted">
            {{ poll.readings_published }}/{{ poll.readings_received }}
          </p>
          <p>published/received</p>
        </div>
        <div>
          <p class="text-lg font-semibold text-highlighted">
            {{ poll.duration_ms }} ms
          </p>
          <p>duration</p>
        </div>
      </div>

      <ul v-if="poll.failures.length" class="mt-3 space-y-1">
        <li
          v-for="failure in poll.failures"
          :key="failure.sensor_id"
          class="text-xs text-error truncate"
          :title="failure.error"
        >
          sensor {{ failure.sensor_id }}: {{ failure.error }}
        </li>
      </ul>
    </template>
  </div>
</template>
