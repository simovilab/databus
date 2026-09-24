<script setup lang="ts">
const { snapshot } = useOpsSnapshot()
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
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
