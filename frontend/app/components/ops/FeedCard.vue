<script setup lang="ts">
const props = defineProps<{
  label: string
  ageS: number | null
  entities: number | null
  staleExcluded?: number | null
  maxAgeS?: number
  lastError?: string | null
  lastErrorAgeS?: number | null
  validationErrors?: number
  validationWarnings?: number
}>()

// A feed built more than 2x its own polling cadence ago is worth flagging.
const WARN_AT = 15
const STALE_AT = 45

// A feed that has never built is never "fresh" — always warn/error colour,
// same tier as a stale feed, never mistaken for healthy.
const badgeColor = computed(() => props.ageS === null ? 'error' : freshnessColor(props.ageS, WARN_AT, STALE_AT))
const badgeLabel = computed(() => props.ageS === null ? 'never built' : `built ${formatAgeS(props.ageS)}`)
</script>

<template>
  <div class="rounded-lg border border-default p-4">
    <div class="flex items-center justify-between">
      <p class="text-sm font-medium text-highlighted">
        {{ label }}
      </p>
      <div class="flex items-center gap-1.5">
        <UBadge
          v-if="validationErrors"
          color="error"
          variant="subtle"
          size="sm"
        >
          {{ validationErrors }} RT error{{ validationErrors === 1 ? '' : 's' }}
        </UBadge>
        <UBadge
          v-if="validationWarnings"
          color="warning"
          variant="subtle"
          size="sm"
        >
          {{ validationWarnings }} RT warning{{ validationWarnings === 1 ? '' : 's' }}
        </UBadge>
        <UBadge :color="badgeColor" variant="subtle" size="sm">
          {{ badgeLabel }}
        </UBadge>
      </div>
    </div>
    <div class="mt-2 flex items-baseline gap-1">
      <span class="text-2xl font-semibold text-highlighted">{{ entities ?? '—' }}</span>
      <span class="text-xs text-muted">entities</span>
    </div>
    <p v-if="staleExcluded !== undefined" class="mt-1 text-xs text-muted">
      {{ staleExcluded ?? '—' }} excluded as stale{{ maxAgeS !== undefined ? ` (max age ${maxAgeS}s)` : '' }}
    </p>
    <p
      v-if="lastError"
      class="mt-2 truncate text-xs text-error"
      :title="lastError"
    >
      {{ lastError }}<span v-if="lastErrorAgeS !== null && lastErrorAgeS !== undefined"> · {{ formatAgeS(lastErrorAgeS) }}</span>
    </p>
  </div>
</template>
