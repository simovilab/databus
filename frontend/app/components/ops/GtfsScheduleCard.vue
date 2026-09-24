<script setup lang="ts">
import type { GtfsScheduleSection } from '~/types/ops'

const props = defineProps<{
  section: Extract<GtfsScheduleSection, { ok: true }>
}>()

const { interpolateAge } = useOpsSnapshot()

// Bar fill: how much of the validity window remains, 0-100. Falls back to 0
// (empty bar) when either end of the window is unknown.
const windowPct = computed(() => {
  const { validity_start, validity_end, days_until_expiry } = props.section
  if (!validity_start || !validity_end || days_until_expiry === null) return 0
  const start = new Date(validity_start).getTime()
  const end = new Date(validity_end).getTime()
  const total = end - start
  if (!(total > 0)) return 0
  const remaining = days_until_expiry * 86400 * 1000
  return Math.min(100, Math.max(0, Math.round((remaining / total) * 100)))
})

const barColor = computed(() => gtfsExpiryColor(props.section.days_until_expiry))

// Static (non-interpolated) class names so Tailwind's scanner can find them.
const TEXT_COLOR_CLASS = {
  success: 'text-success',
  warning: 'text-warning',
  error: 'text-error',
  neutral: 'text-muted',
  info: 'text-info',
  primary: 'text-primary'
} as const
</script>

<template>
  <div class="rounded-lg border border-default p-4 flex flex-col gap-3">
    <div class="flex items-center justify-between">
      <div>
        <p class="text-sm font-medium text-highlighted">
          {{ section.feed_version ?? section.feed_id ?? 'Unknown feed' }}
        </p>
        <p class="text-xs text-muted">
          computed {{ formatAgeS(interpolateAge(section.computed_age_s)) }} ago
        </p>
      </div>
      <UBadge :color="section.service_active_today ? 'success' : 'neutral'" variant="subtle" size="sm">
        service {{ section.service_active_today ? 'active' : 'inactive' }} today
      </UBadge>
    </div>

    <div>
      <div class="flex items-center justify-between text-xs text-muted mb-1">
        <span>{{ section.validity_start ?? '—' }}</span>
        <span>{{ section.validity_end ?? '—' }}</span>
      </div>
      <div class="h-2 w-full rounded-full bg-elevated overflow-hidden">
        <div
          class="h-full rounded-full"
          :class="{
            'bg-success': barColor === 'success',
            'bg-warning': barColor === 'warning',
            'bg-error': barColor === 'error',
            'bg-muted': barColor === 'neutral'
          }"
          :style="{ width: `${windowPct}%` }"
        />
      </div>
      <p class="mt-1 text-xs" :class="TEXT_COLOR_CLASS[barColor]">
        {{ section.days_until_expiry === null ? 'expiry unknown' : `${section.days_until_expiry} day${section.days_until_expiry === 1 ? '' : 's'} left` }}
      </p>
    </div>

    <div class="grid grid-cols-2 gap-3 text-sm">
      <div>
        <p class="text-xs text-muted">
          Trips scheduled today
        </p>
        <p class="text-highlighted font-semibold">
          {{ section.trips_scheduled_today }}
        </p>
      </div>
      <div>
        <p class="text-xs text-muted">
          Routes / Stops / Trips
        </p>
        <p class="text-highlighted font-semibold">
          {{ section.counts.routes }} / {{ section.counts.stops }} / {{ section.counts.trips }}
        </p>
      </div>
    </div>
  </div>
</template>
