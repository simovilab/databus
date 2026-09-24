<script setup lang="ts">
const { snapshot } = useOpsSnapshot()

// Narrowed separately from the template, same reasoning as system.vue:
// `gtfs.schedule`/`gtfs.coverage` are discriminated unions on `ok` and Vue
// template refinement doesn't narrow across sibling v-if/v-else blocks.
const schedule = computed(() => {
  const section = snapshot.value?.gtfs.schedule
  return section && section.ok ? section : null
})

const scheduleError = computed(() => {
  const section = snapshot.value?.gtfs.schedule
  return section && !section.ok ? section.error : null
})

const coverage = computed(() => {
  const section = snapshot.value?.gtfs.coverage
  return section && section.ok ? section : null
})

const coverageError = computed(() => {
  const section = snapshot.value?.gtfs.coverage
  return section && !section.ok ? section.error : null
})
</script>

<template>
  <UDashboardPanel id="gtfs">
    <template #header>
      <UDashboardNavbar title="GTFS" :ui="{ right: 'gap-3' }">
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

        <template v-else>
          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Schedule
            </h2>
            <OpsSectionError v-if="scheduleError" title="Schedule" :error="scheduleError" />
            <OpsGtfsScheduleCard v-else-if="schedule" :section="schedule" />
          </section>

          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Coverage
            </h2>
            <OpsSectionError v-if="coverageError" title="Coverage" :error="coverageError" />
            <OpsGtfsCoverageCard v-else-if="coverage" :section="coverage" />
          </section>

          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Realtime validation
            </h2>
            <OpsSectionError v-if="!snapshot.feeds.ok" title="Feeds" :error="snapshot.feeds.error" />
            <div v-else class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <OpsGtfsValidationCard
                title="Vehicle Positions"
                :validation="snapshot.feeds.vehicle_positions.validation"
              />
              <OpsGtfsValidationCard
                title="Trip Updates"
                :validation="snapshot.feeds.trip_updates.validation"
              />
            </div>
          </section>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
