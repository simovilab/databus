<script setup lang="ts">
import type { RunItem } from '~/types/ops'

const { snapshot } = useOpsSnapshot()

const activeRuns = computed<RunItem[]>(() => {
  if (!snapshot.value?.runs.ok) return []
  return snapshot.value.runs.items.filter(r => !r.ended)
})

const endedRuns = computed<RunItem[]>(() => {
  if (!snapshot.value?.runs.ok) return []
  return snapshot.value.runs.items.filter(r => r.ended)
})

const showEnded = ref(false)

const selectedRun = ref<RunItem | null>(null)
const detailOpen = ref(false)

function openRun(run: RunItem) {
  selectedRun.value = run
  detailOpen.value = true
}

const selectedTransitions = computed(() => {
  if (!snapshot.value?.recent_transitions.ok) return []
  return snapshot.value.recent_transitions.items
})

const selectedVehicle = computed(() => {
  if (!selectedRun.value || !snapshot.value?.vehicles.ok) return null
  const vehicleId = selectedRun.value.vehicle_ids[0]
  if (vehicleId === undefined) return null
  return snapshot.value.vehicles.items.find(v => String(v.id) === String(vehicleId)) ?? null
})
</script>

<template>
  <UDashboardPanel id="runs">
    <template #header>
      <UDashboardNavbar title="Runs" :ui="{ right: 'gap-3' }">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <OpsConnectionStatus />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="flex flex-col gap-6">
        <OpsStaleBanner />

        <OpsUnavailable v-if="!snapshot" />

        <OpsSectionError v-else-if="!snapshot.runs.ok" title="Runs" :error="snapshot.runs.error" />

        <template v-else>
          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Active runs
            </h2>
            <OpsRunsTable :runs="activeRuns" empty-label="No active runs" @select="openRun" />
          </section>

          <section>
            <button
              type="button"
              class="flex items-center gap-1.5 text-sm font-semibold text-highlighted mb-2"
              @click="showEnded = !showEnded"
            >
              <UIcon :name="showEnded ? 'i-lucide-chevron-down' : 'i-lucide-chevron-right'" class="size-4" />
              Recently ended
              <UBadge color="neutral" variant="subtle" size="sm">
                {{ endedRuns.length }}
              </UBadge>
            </button>
            <OpsRunsTable
              v-if="showEnded"
              :runs="endedRuns"
              empty-label="No recently ended runs"
              @select="openRun"
            />
          </section>
        </template>
      </div>
    </template>
  </UDashboardPanel>

  <OpsRunDetailPanel
    v-model:open="detailOpen"
    :run="selectedRun"
    :transitions="selectedTransitions"
    :vehicle="selectedVehicle"
  />
</template>
