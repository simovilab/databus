<script setup lang="ts">
const { snapshot } = useOpsSnapshot()

// Sum of GTFS-RT validation error/warning counts across both feeds, for the
// compact overview tile. Same reasoning as system.vue: narrow separately
// from the template.
const gtfsRtCounts = computed(() => {
  const feeds = snapshot.value?.feeds
  if (!feeds || !feeds.ok) return { errors: 0, warnings: 0 }
  const validations = [feeds.vehicle_positions.validation, feeds.trip_updates.validation]
  return validations.reduce(
    (acc, validation) => {
      if (!validation) return acc
      for (const issue of Object.values(validation)) {
        if (issue.severity === 'error') acc.errors += issue.count
        else acc.warnings += issue.count
      }
      return acc
    },
    { errors: 0, warnings: 0 }
  )
})
</script>

<template>
  <UDashboardPanel id="overview">
    <template #header>
      <UDashboardNavbar title="Overview" :ui="{ right: 'gap-3' }">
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
              Warnings
            </h2>
            <OpsWarningsList :warnings="snapshot.warnings" />
          </section>

          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Services
            </h2>
            <OpsServicesGrid :section="snapshot.services" />
          </section>

          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Feeds
            </h2>
            <OpsFeedsGrid :section="snapshot.feeds" />
          </section>

          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Runs by state
            </h2>
            <OpsSectionError v-if="!snapshot.runs.ok" title="Runs" :error="snapshot.runs.error" />
            <OpsRunStateCounts v-else :counts="snapshot.runs.counts_by_state" />
          </section>

          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              System
            </h2>
            <NuxtLink
              to="/system"
              class="flex items-center justify-between rounded-lg border border-default p-4 hover:border-primary/50 transition-colors"
            >
              <div class="flex items-center gap-2">
                <UIcon name="i-lucide-server-cog" class="size-5 text-muted" />
                <span class="text-sm text-highlighted">Periodic tasks &amp; position polling</span>
              </div>
              <OpsSectionError v-if="!snapshot.tasks.ok" title="Tasks" :error="snapshot.tasks.error" />
              <span v-else class="text-xs text-muted">
                {{ snapshot.tasks.items.length }} beat task{{ snapshot.tasks.items.length === 1 ? '' : 's' }} ·
                {{ snapshot.tasks.items.filter(t => t.last_status === 'error').length }} erroring
              </span>
            </NuxtLink>
          </section>

          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              GTFS
            </h2>
            <NuxtLink
              to="/gtfs"
              class="flex items-center justify-between rounded-lg border border-default p-4 hover:border-primary/50 transition-colors"
            >
              <div class="flex items-center gap-2">
                <UIcon name="i-lucide-map" class="size-5 text-muted" />
                <span class="text-sm text-highlighted">Schedule, coverage &amp; realtime validation</span>
              </div>
              <div class="flex items-center gap-3 text-xs text-muted">
                <OpsSectionError v-if="!snapshot.gtfs.schedule.ok" title="Schedule" :error="snapshot.gtfs.schedule.error" />
                <span v-else>
                  {{ snapshot.gtfs.schedule.days_until_expiry === null ? '—' : `${snapshot.gtfs.schedule.days_until_expiry}d to expiry` }}
                </span>
                <OpsSectionError v-if="!snapshot.gtfs.coverage.ok" title="Coverage" :error="snapshot.gtfs.coverage.error" />
                <span v-else>
                  {{ snapshot.gtfs.coverage.coverage_pct === null ? '—' : `${snapshot.gtfs.coverage.coverage_pct}% coverage` }}
                </span>
                <span v-if="gtfsRtCounts.errors">{{ gtfsRtCounts.errors }} RT error{{ gtfsRtCounts.errors === 1 ? '' : 's' }}</span>
                <span v-if="gtfsRtCounts.warnings">{{ gtfsRtCounts.warnings }} RT warning{{ gtfsRtCounts.warnings === 1 ? '' : 's' }}</span>
              </div>
            </NuxtLink>
          </section>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
