<script setup lang="ts">
import { RUN_STATES } from '~/types/ops'

const props = defineProps<{
  counts: Record<string, number>
}>()

const entries = computed(() => RUN_STATES
  .map(state => ({ state, count: props.counts[state] ?? 0 })))

const total = computed(() => entries.value.reduce((sum, e) => sum + e.count, 0))
</script>

<template>
  <div class="flex flex-wrap gap-2">
    <div
      v-for="entry in entries"
      :key="entry.state"
      class="flex items-center gap-2 rounded-lg border border-default px-3 py-2"
    >
      <OpsRunStateBadge :state="entry.state" />
      <span class="text-sm font-semibold text-highlighted tabular-nums">{{ entry.count }}</span>
    </div>
    <div class="flex items-center gap-2 rounded-lg border border-default px-3 py-2 bg-elevated/50">
      <span class="text-xs text-muted">Total</span>
      <span class="text-sm font-semibold text-highlighted tabular-nums">{{ total }}</span>
    </div>
  </div>
</template>
