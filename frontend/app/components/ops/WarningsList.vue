<script setup lang="ts">
import type { OpsWarning } from '~/types/ops'

const props = defineProps<{
  warnings: OpsWarning[]
}>()

const ICONS = {
  info: 'i-lucide-info',
  warn: 'i-lucide-triangle-alert',
  error: 'i-lucide-circle-alert'
} as const

const sorted = computed(() => {
  const order = { error: 0, warn: 1, info: 2 }
  return [...props.warnings].sort((a, b) => order[a.level] - order[b.level])
})

// Static (non-interpolated) class names so Tailwind's scanner can find them.
const ICON_COLOR_CLASS = {
  info: 'text-info',
  warn: 'text-warning',
  error: 'text-error'
} as const
</script>

<template>
  <div v-if="warnings.length" class="flex flex-col gap-2">
    <div
      v-for="(warning, i) in sorted"
      :key="`${warning.code}-${warning.ref ?? i}`"
      class="flex items-start gap-2 rounded-lg border p-3"
      :class="{
        'border-error/30 bg-error/5': warning.level === 'error',
        'border-warning/30 bg-warning/5': warning.level === 'warn',
        'border-info/30 bg-info/5': warning.level === 'info'
      }"
    >
      <UIcon :name="ICONS[warning.level]" class="size-4 shrink-0 mt-0.5" :class="ICON_COLOR_CLASS[warning.level]" />
      <div class="min-w-0">
        <p class="text-sm text-highlighted">
          {{ warning.msg }}
        </p>
        <p class="text-xs text-muted">
          {{ warning.code }}<span v-if="warning.ref"> · {{ warning.ref }}</span>
        </p>
      </div>
    </div>
  </div>
  <p v-else class="text-sm text-muted">
    No warnings.
  </p>
</template>
