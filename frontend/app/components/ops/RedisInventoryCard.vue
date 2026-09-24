<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { RedisKeyFamily } from '~/types/ops'

const props = defineProps<{
  families: RedisKeyFamily[]
  totalKeys: number
  orphanTotal: number
  computedAgeS: number
  truncated: boolean
}>()

const { interpolateAge } = useOpsSnapshot()

// Busiest families first so orphans/high-count families surface without
// scrolling; alphabetical is harder to scan on a live-changing table.
const sortedFamilies = computed(() =>
  [...props.families].sort((a, b) => b.count - a.count)
)

const columns: TableColumn<RedisKeyFamily>[] = [
  { accessorKey: 'name', header: 'Family' },
  { accessorKey: 'count', header: 'Count' },
  { id: 'orphans', header: 'Orphans' }
]
</script>

<template>
  <div class="rounded-lg border border-default px-4 py-3 flex flex-col gap-3">
    <div class="flex flex-wrap items-center justify-between gap-2 text-sm">
      <div class="flex items-center gap-3">
        <span class="text-muted">{{ totalKeys }} keys total</span>
        <UBadge
          v-if="orphanTotal > 0"
          color="warning"
          variant="subtle"
          size="sm"
        >
          {{ orphanTotal }} orphan{{ orphanTotal === 1 ? '' : 's' }}
        </UBadge>
        <UBadge
          v-if="truncated"
          color="warning"
          variant="subtle"
          size="sm"
        >
          truncated
        </UBadge>
      </div>
      <span class="text-xs text-muted">computed {{ formatAgeS(interpolateAge(computedAgeS)) }} ago</span>
    </div>

    <UTable :data="sortedFamilies" :columns="columns" class="w-full">
      <template #name-cell="{ row }">
        <span
          class="font-mono text-xs cursor-default"
          :title="row.original.samples.length ? row.original.samples.join('\n') : 'no keys'"
        >
          {{ row.original.name }}
        </span>
      </template>
      <template #orphans-cell="{ row }">
        <UBadge
          v-if="row.original.orphan_count > 0"
          color="warning"
          variant="subtle"
          size="sm"
        >
          {{ row.original.orphan_count }}
        </UBadge>
        <span v-else class="text-muted">—</span>
      </template>
    </UTable>
  </div>
</template>
