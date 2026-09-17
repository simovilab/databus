<script setup lang="ts">
const props = defineProps<{
  counts: Record<string, number> | null | undefined
}>()

const entries = computed(() => Object.entries(props.counts ?? {})
  .sort((a, b) => b[1] - a[1]))

const maxCount = computed(() => Math.max(1, ...entries.value.map(([, c]) => c)))
</script>

<template>
  <div v-if="entries.length" class="flex flex-col gap-2">
    <div v-for="[guard, count] in entries" :key="guard" class="flex items-center gap-3">
      <span class="text-sm text-highlighted w-48 shrink-0 truncate font-mono">{{ guard }}</span>
      <div class="flex-1 h-2 rounded-full bg-elevated overflow-hidden">
        <div
          class="h-full rounded-full bg-warning"
          :style="{ width: `${(count / maxCount) * 100}%` }"
        />
      </div>
      <span class="text-sm text-muted tabular-nums w-8 text-right">{{ count }}</span>
    </div>
    <p class="text-xs text-dimmed mt-1">
      Rejections over the last 15 minutes.
    </p>
  </div>
  <p v-else class="text-sm text-muted">
    No guard rejections recorded.
  </p>
</template>
