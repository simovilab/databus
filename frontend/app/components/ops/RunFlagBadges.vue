<script setup lang="ts">
import type { RunFlag } from '~/types/ops'

defineProps<{
  flags: RunFlag[]
}>()
</script>

<template>
  <div v-if="flags.length" class="flex flex-wrap gap-1">
    <UBadge
      v-for="flag in flags"
      :key="flag"
      :color="runFlagColor(flag)"
      variant="soft"
      size="sm"
    >
      {{ runFlagLabel(flag) }}
    </UBadge>
  </div>
  <span v-else class="text-muted text-sm">
    —
  </span>
</template>
