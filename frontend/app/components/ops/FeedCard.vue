<script setup lang="ts">
defineProps<{
  label: string
  ageS: number
  entities: number
  staleExcluded?: number
  maxAgeS?: number
}>()

// A feed built more than 2x its own polling cadence ago is worth flagging.
const WARN_AT = 15
const STALE_AT = 45
</script>

<template>
  <div class="rounded-lg border border-default p-4">
    <div class="flex items-center justify-between">
      <p class="text-sm font-medium text-highlighted">
        {{ label }}
      </p>
      <UBadge :color="freshnessColor(ageS, WARN_AT, STALE_AT)" variant="subtle" size="sm">
        built {{ formatAgeS(ageS) }}
      </UBadge>
    </div>
    <div class="mt-2 flex items-baseline gap-1">
      <span class="text-2xl font-semibold text-highlighted">{{ entities }}</span>
      <span class="text-xs text-muted">entities</span>
    </div>
    <p v-if="staleExcluded !== undefined" class="mt-1 text-xs text-muted">
      {{ staleExcluded }} excluded as stale{{ maxAgeS !== undefined ? ` (max age ${maxAgeS}s)` : '' }}
    </p>
  </div>
</template>
