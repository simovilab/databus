<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { GtfsCoverageSection } from '~/types/ops'

type CoverageOk = Extract<GtfsCoverageSection, { ok: true }>

const props = defineProps<{
  section: CoverageOk
}>()

const { interpolateAge } = useOpsSnapshot()

const pctColor = computed(() => gtfsCoverageColor(props.section.coverage_pct))

const untrackedColumns: TableColumn<CoverageOk['untracked_trips'][number]>[] = [
  { accessorKey: 'trip_id', header: 'Trip' },
  { accessorKey: 'route_id', header: 'Route' },
  { accessorKey: 'scheduled_start', header: 'Start' },
  { accessorKey: 'scheduled_end', header: 'End' }
]

const issueColumns: TableColumn<CoverageOk['run_trip_issues'][number]>[] = [
  { accessorKey: 'run_id', header: 'Run' },
  { accessorKey: 'trip_id', header: 'Trip' },
  { id: 'issue', header: 'Issue' }
]
</script>

<template>
  <div class="rounded-lg border border-default p-4 flex flex-col gap-4">
    <div class="flex items-center justify-between">
      <div>
        <p class="text-sm font-medium text-highlighted">
          {{ section.tracked_now }} of {{ section.scheduled_now }} scheduled trips tracked now
        </p>
        <p class="text-xs text-muted">
          computed {{ formatAgeS(interpolateAge(section.computed_age_s)) }} ago
        </p>
      </div>
      <UBadge :color="pctColor" variant="subtle" size="sm">
        {{ section.coverage_pct === null ? '—' : `${section.coverage_pct}%` }}
      </UBadge>
    </div>

    <div>
      <h3 class="text-xs font-semibold text-muted mb-1">
        Untracked in-service trips
      </h3>
      <p v-if="!section.untracked_trips.length" class="text-sm text-muted">
        None.
      </p>
      <UTable
        v-else
        :data="section.untracked_trips"
        :columns="untrackedColumns"
        class="w-full"
      />
    </div>

    <div>
      <h3 class="text-xs font-semibold text-muted mb-1">
        Run trip issues
      </h3>
      <p v-if="!section.run_trip_issues.length" class="text-sm text-muted">
        None.
      </p>
      <UTable
        v-else
        :data="section.run_trip_issues"
        :columns="issueColumns"
        class="w-full"
      >
        <template #issue-cell="{ row }">
          {{ runTripIssueLabel(row.original.issue) }}
        </template>
      </UTable>
    </div>
  </div>
</template>
