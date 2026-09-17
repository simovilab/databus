<script setup lang="ts">
import type { TransitionItem } from '~/types/ops'

defineProps<{
  items: TransitionItem[]
}>()

const { interpolateAge } = useOpsSnapshot()
</script>

<template>
  <ul v-if="items.length" class="flex flex-col divide-y divide-default">
    <li v-for="(t, i) in items" :key="i" class="flex items-center justify-between gap-4 py-2.5">
      <div class="min-w-0 flex items-center gap-2">
        <UBadge color="neutral" variant="subtle" size="sm">
          Run {{ t.run_id }}
        </UBadge>
        <span class="text-sm text-highlighted truncate">
          {{ t.from ?? '—' }} → {{ t.to }}
        </span>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <span class="text-xs text-muted">{{ t.event }}</span>
        <span class="text-xs text-dimmed whitespace-nowrap">{{ formatAgeS(interpolateAge(t.age_s)) }}</span>
      </div>
    </li>
  </ul>
  <p v-else class="text-sm text-muted">
    No recent transitions.
  </p>
</template>
