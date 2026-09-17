<script setup lang="ts">
const { snapshot } = useOpsSnapshot()
</script>

<template>
  <UDashboardPanel id="activity">
    <template #header>
      <UDashboardNavbar title="Activity" :ui="{ right: 'gap-3' }">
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

        <OpsSectionError
          v-else-if="!snapshot.recent_transitions.ok"
          title="Activity"
          :error="snapshot.recent_transitions.error"
        />

        <template v-else>
          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Recent transitions
            </h2>
            <div class="rounded-lg border border-default px-4">
              <OpsTransitionsFeed :items="snapshot.recent_transitions.items" />
            </div>
          </section>

          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Rejected by guard
            </h2>
            <div class="rounded-lg border border-default p-4">
              <OpsRejectedGuards :counts="snapshot.recent_transitions.rejected_by_guard" />
            </div>
          </section>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
