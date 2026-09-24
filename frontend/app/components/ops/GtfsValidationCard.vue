<script setup lang="ts">
import type { GtfsRtValidation } from '~/types/ops'

const props = defineProps<{
  title: string
  validation: GtfsRtValidation | null
}>()

// Errors first, then by count descending, so the worst offenders lead.
const sorted = computed(() => {
  if (!props.validation) return []
  const order = { error: 0, warn: 1 } as const
  return Object.entries(props.validation)
    .map(([code, issue]) => ({ code, ...issue }))
    .sort((a, b) => order[a.severity] - order[b.severity] || b.count - a.count)
})
</script>

<template>
  <div class="rounded-lg border border-default p-4">
    <h3 class="text-sm font-semibold text-highlighted mb-2">
      {{ title }}
    </h3>

    <p v-if="!sorted.length" class="text-sm text-muted">
      No issues in the last build.
    </p>

    <div v-else class="flex flex-col gap-2">
      <div
        v-for="item in sorted"
        :key="item.code"
        class="flex items-start justify-between gap-3 rounded-lg border p-3"
        :class="item.severity === 'error' ? 'border-error/30 bg-error/5' : 'border-warning/30 bg-warning/5'"
      >
        <div class="min-w-0">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="text-sm font-medium text-highlighted">{{ item.code }}</span>
            <UBadge :color="warningColor(item.severity)" variant="subtle" size="sm">
              {{ item.severity }}
            </UBadge>
            <a
              v-if="item.rule"
              :href="mobilityDataRuleUrl(item.rule)"
              target="_blank"
              rel="noopener noreferrer"
              class="text-xs text-primary hover:underline"
            >
              {{ item.rule }}
            </a>
            <span v-else class="text-xs text-muted">databus-specific</span>
          </div>
          <p v-if="item.examples.length" class="mt-1 truncate text-xs text-muted" :title="item.examples.join(', ')">
            e.g. {{ item.examples.join(', ') }}
          </p>
        </div>
        <span class="shrink-0 text-sm font-semibold text-highlighted">{{ item.count }}</span>
      </div>
    </div>
  </div>
</template>
