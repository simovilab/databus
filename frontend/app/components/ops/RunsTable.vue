<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import { getPaginationRowModel } from '@tanstack/table-core'
import type { RunItem } from '~/types/ops'

const RunStateBadgeComp = resolveComponent('OpsRunStateBadge')
const RunFlagBadgesComp = resolveComponent('OpsRunFlagBadges')

const props = defineProps<{
  runs: RunItem[]
  emptyLabel?: string
}>()

const emit = defineEmits<{
  select: [run: RunItem]
}>()

const { interpolateAge } = useOpsSnapshot()

const stateFilter = ref('all')
const stateOptions = computed(() => [
  { label: 'All states', value: 'all' },
  ...[...new Set(props.runs.map(r => r.state))].map(state => ({ label: state, value: state }))
])

const filteredRuns = computed(() => {
  if (stateFilter.value === 'all') return props.runs
  return props.runs.filter(r => r.state === stateFilter.value)
})

const columns: TableColumn<RunItem>[] = [
  {
    accessorKey: 'state',
    header: 'State',
    cell: ({ row }) => h(RunStateBadgeComp, { state: row.original.state })
  },
  {
    id: 'time_in_state',
    header: 'Time in state',
    cell: ({ row }) => formatDurationS(interpolateAge(row.original.state_age_s))
  },
  {
    id: 'route_trip',
    header: 'Route / Trip',
    cell: ({ row }) => h('div', undefined, [
      h('p', { class: 'font-medium text-highlighted' }, row.original.route_id ?? '—'),
      h('p', { class: 'text-xs text-muted' }, row.original.trip_id ?? '—')
    ])
  },
  {
    id: 'start',
    header: 'Start',
    cell: ({ row }) => formatGtfsStartTime(row.original.start_date, row.original.start_time)
  },
  {
    id: 'vehicle',
    header: 'Vehicle',
    cell: ({ row }) => row.original.vehicle_ids.join(', ') || '—'
  },
  {
    id: 'operator',
    header: 'Operator',
    cell: ({ row }) => row.original.operator_ids.join(', ') || '—'
  },
  {
    id: 'flags',
    header: 'Flags',
    cell: ({ row }) => h(RunFlagBadgesComp, { flags: row.original.flags })
  }
]

const pagination = ref({ pageIndex: 0, pageSize: 15 })
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <USelect
        v-model="stateFilter"
        :items="stateOptions"
        class="min-w-40"
      />
      <p class="text-xs text-muted">
        {{ filteredRuns.length }} of {{ runs.length }} runs
      </p>
    </div>

    <UTable
      v-model:pagination="pagination"
      :data="filteredRuns"
      :columns="columns"
      :pagination-options="{ getPaginationRowModel: getPaginationRowModel() }"
      :empty-state="{ icon: 'i-lucide-inbox', label: emptyLabel ?? 'No runs' }"
      class="shrink-0"
      :ui="{
        base: 'table-fixed border-separate border-spacing-0',
        thead: '[&>tr]:bg-elevated/50 [&>tr]:after:content-none',
        tbody: '[&>tr]:last:[&>td]:border-b-0 [&>tr]:cursor-pointer [&>tr:hover]:bg-elevated/50',
        th: 'py-2 first:rounded-l-lg last:rounded-r-lg border-y border-default first:border-l last:border-r',
        td: 'border-b border-default',
        separator: 'h-0'
      }"
      @select="(_e, row) => emit('select', row.original)"
    />

    <div v-if="filteredRuns.length > pagination.pageSize" class="flex justify-end">
      <UPagination
        :default-page="pagination.pageIndex + 1"
        :items-per-page="pagination.pageSize"
        :total="filteredRuns.length"
        @update:page="(p: number) => (pagination.pageIndex = p - 1)"
      />
    </div>
  </div>
</template>
