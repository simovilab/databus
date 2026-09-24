<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { MqttRecentItem } from '~/types/ops'

const props = defineProps<{
  items: MqttRecentItem[]
  verdictCounts: Record<string, number>
}>()

function formatPayloadSummary(summary: MqttRecentItem['payload_summary']): string {
  if (!summary) return '—'
  return Object.entries(summary)
    .map(([key, value]) => `${key}=${value}`)
    .join(' ')
}

const verdictCountEntries = computed(() =>
  Object.entries(props.verdictCounts).sort((a, b) => b[1] - a[1])
)

const columns: TableColumn<MqttRecentItem>[] = [
  {
    id: 'age',
    header: 'Age',
    cell: ({ row }) => formatAgeS(row.original.age_s)
  },
  {
    accessorKey: 'vehicle_id',
    header: 'Vehicle',
    cell: ({ row }) => row.original.vehicle_id ?? '—'
  },
  {
    accessorKey: 'kind',
    header: 'Kind'
  },
  {
    id: 'verdict',
    header: 'Verdict'
  },
  {
    id: 'reason',
    header: 'Reason',
    cell: ({ row }) => row.original.reason ?? '—'
  },
  {
    id: 'summary',
    header: 'Payload',
    cell: ({ row }) => formatPayloadSummary(row.original.payload_summary)
  }
]
</script>

<template>
  <div class="flex flex-col gap-3">
    <div v-if="verdictCountEntries.length" class="flex flex-wrap gap-1.5">
      <UBadge
        v-for="[verdict, count] in verdictCountEntries"
        :key="verdict"
        :color="mqttVerdictColor(verdict)"
        variant="subtle"
        size="sm"
      >
        {{ mqttVerdictLabel(verdict) }}: {{ count }}
      </UBadge>
    </div>

    <UTable :data="items" :columns="columns" class="w-full">
      <template #verdict-cell="{ row }">
        <UBadge :color="mqttVerdictColor(row.original.verdict)" variant="subtle" size="sm">
          {{ mqttVerdictLabel(row.original.verdict) }}
        </UBadge>
      </template>
      <template #reason-cell="{ row }">
        <span
          v-if="row.original.reason"
          class="text-xs text-muted truncate block max-w-64"
          :title="row.original.reason"
        >
          {{ row.original.reason }}
        </span>
        <span v-else class="text-muted">—</span>
      </template>
      <template #summary-cell="{ row }">
        <span class="text-xs text-muted font-mono truncate block max-w-64">
          {{ formatPayloadSummary(row.original.payload_summary) }}
        </span>
      </template>
    </UTable>

    <p v-if="!items.length" class="text-sm text-muted">
      No MQTT messages recorded yet.
    </p>
  </div>
</template>
