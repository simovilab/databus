<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import { getPaginationRowModel } from '@tanstack/table-core'
import type { VehicleItem } from '~/types/ops'

const props = defineProps<{
  vehicles: VehicleItem[]
}>()

const { interpolateAge } = useOpsSnapshot()

const search = ref('')

const filtered = computed(() => {
  if (!search.value) return props.vehicles
  const q = search.value.toLowerCase()
  return props.vehicles.filter(v => String(v.id).toLowerCase().includes(q))
})

const FRESHNESS_TEXT_CLASS = {
  success: 'text-success',
  warning: 'text-warning',
  error: 'text-error',
  neutral: 'text-muted',
  info: 'text-info',
  primary: 'text-primary'
} as const

const columns: TableColumn<VehicleItem>[] = [
  {
    accessorKey: 'id',
    header: 'Vehicle'
  },
  {
    id: 'ping',
    header: 'Ping age',
    cell: ({ row }) => {
      const age = interpolateAge(row.original.last_ping_age_s)
      return h('span', {
        class: FRESHNESS_TEXT_CLASS[freshnessColor(age, 30, 90)]
      }, formatAgeS(age))
    }
  },
  {
    id: 'stale',
    header: 'Stale',
    cell: ({ row }) => row.original.stale
      ? h('span', { class: 'text-error text-sm font-medium' }, 'Stale')
      : h('span', { class: 'text-muted text-sm' }, '—')
  },
  {
    id: 'status',
    header: 'Status / stop',
    cell: ({ row }) => {
      const p = row.original.progression
      if (!p) return '—'
      return `${p.current_status ?? '—'} · ${p.stop_id ?? '—'}`
    }
  },
  {
    id: 'run',
    header: 'Run',
    cell: ({ row }) => row.original.current_run_id ?? '—'
  },
  {
    id: 'occupancy',
    header: 'Occupancy',
    cell: ({ row }) => row.original.occupancy ?? '—'
  }
]

const pagination = ref({ pageIndex: 0, pageSize: 15 })
</script>

<template>
  <div class="flex flex-col gap-3">
    <UInput
      v-model="search"
      icon="i-lucide-search"
      placeholder="Filter by vehicle id..."
      class="max-w-sm"
    />

    <UTable
      v-model:pagination="pagination"
      :data="filtered"
      :columns="columns"
      :pagination-options="{ getPaginationRowModel: getPaginationRowModel() }"
      :empty-state="{ icon: 'i-lucide-bus', label: 'No vehicles' }"
      class="shrink-0"
      :ui="{
        base: 'table-fixed border-separate border-spacing-0',
        thead: '[&>tr]:bg-elevated/50 [&>tr]:after:content-none',
        tbody: '[&>tr]:last:[&>td]:border-b-0',
        th: 'py-2 first:rounded-l-lg last:rounded-r-lg border-y border-default first:border-l last:border-r',
        td: 'border-b border-default',
        separator: 'h-0'
      }"
    />

    <div v-if="filtered.length > pagination.pageSize" class="flex justify-end">
      <UPagination
        :default-page="pagination.pageIndex + 1"
        :items-per-page="pagination.pageSize"
        :total="filtered.length"
        @update:page="(p: number) => (pagination.pageIndex = p - 1)"
      />
    </div>
  </div>
</template>
