<script setup lang="ts">
const { snapshot } = useOpsSnapshot()
</script>

<template>
  <UDashboardPanel id="vehicles">
    <template #header>
      <UDashboardNavbar title="Vehicles" :ui="{ right: 'gap-3' }">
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

        <OpsSectionError v-else-if="!snapshot.vehicles.ok" title="Vehicles" :error="snapshot.vehicles.error" />

        <OpsVehiclesTable v-else :vehicles="snapshot.vehicles.items" />
      </div>
    </template>
  </UDashboardPanel>
</template>
