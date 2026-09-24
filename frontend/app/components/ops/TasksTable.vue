<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { TaskItem } from '~/types/ops'

defineProps<{
  items: TaskItem[]
}>()

// A task is overdue once its last start exceeds this multiple of its own
// interval, mirroring ops.warnings.TASK_OVERDUE_MULTIPLIER/MIN_S on the
// backend (kept as a display-only echo, not the source of truth: the
// backend's TASK_OVERDUE/SCHEDULER_DOWN warnings are what actually fire).
function ageColor(ageS: number | null, intervalS: number) {
  if (ageS === null) return 'error'
  const threshold = Math.max(intervalS * 3, 60)
  return freshnessColor(ageS, intervalS * 1.5, threshold)
}

const columns: TableColumn<TaskItem>[] = [
  {
    accessorKey: 'name',
    header: 'Task',
    cell: ({ row }) => row.original.name.replace(/^.*\.tasks\./, '')
  },
  {
    id: 'interval',
    header: 'Interval',
    cell: ({ row }) => `${row.original.interval_s}s`
  },
  {
    id: 'last_run',
    header: 'Last started',
    cell: ({ row }) => formatAgeS(row.original.last_started_age_s)
  },
  {
    id: 'duration',
    header: 'Duration',
    cell: ({ row }) => row.original.duration_ms !== null ? `${row.original.duration_ms} ms` : '—'
  },
  {
    id: 'status',
    header: 'Status',
    cell: ({ row }) => row.original.last_status ?? 'never run'
  },
  {
    id: 'error',
    header: 'Last error',
    cell: ({ row }) => row.original.last_error ?? '—'
  }
]
</script>

<template>
  <UTable :data="items" :columns="columns" class="w-full">
    <template #status-cell="{ row }">
      <UBadge
        :color="row.original.last_status === 'error' ? 'error' : ageColor(row.original.last_started_age_s, row.original.interval_s)"
        variant="subtle"
        size="sm"
      >
        {{ row.original.last_status ?? 'never run' }}
      </UBadge>
    </template>
    <template #error-cell="{ row }">
      <span
        v-if="row.original.last_error"
        class="text-xs text-error truncate block max-w-64"
        :title="row.original.last_error"
      >
        {{ row.original.last_error }}
      </span>
      <span v-else class="text-muted">—</span>
    </template>
  </UTable>
</template>
