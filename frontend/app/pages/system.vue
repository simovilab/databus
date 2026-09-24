<script setup lang="ts">
const { snapshot } = useOpsSnapshot()

// Narrowed separately from the template: `services` is a discriminated union
// on `ok`, and Vue template refinement doesn't narrow across sibling
// v-if/v-else-if blocks reliably.
const mqtt = computed(() => {
  const services = snapshot.value?.services
  if (!services || !services.ok || !services.mqtt.ok) return null
  return services.mqtt
})

const mqttError = computed(() => {
  const services = snapshot.value?.services
  if (!services) return null
  if (!services.ok) return services.error
  if (!services.mqtt.ok) return 'services.mqtt is unavailable'
  return null
})

const redisInventoryError = computed(() => {
  const section = snapshot.value?.redis_inventory
  if (!section) return null
  return section.ok ? null : section.error
})
</script>

<template>
  <UDashboardPanel id="system">
    <template #header>
      <UDashboardNavbar title="System" :ui="{ right: 'gap-3' }">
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
          v-else-if="!snapshot.tasks.ok"
          title="Tasks"
          :error="snapshot.tasks.error"
        />

        <template v-else>
          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Periodic tasks
            </h2>
            <div class="rounded-lg border border-default px-4">
              <OpsTasksTable :items="snapshot.tasks.items" />
            </div>
          </section>

          <section>
            <h2 class="text-sm font-semibold text-highlighted mb-2">
              Position polling
            </h2>
            <OpsPositionPollCard :poll="snapshot.tasks.position_poll" />
          </section>
        </template>

        <OpsSectionError v-if="mqttError" title="MQTT" :error="mqttError" />

        <section v-else-if="mqtt">
          <h2 class="text-sm font-semibold text-highlighted mb-2">
            Recent MQTT
          </h2>
          <div class="rounded-lg border border-default px-4 py-3">
            <OpsMqttRecentTable
              :items="mqtt.recent ?? []"
              :verdict-counts="mqtt.verdict_counts ?? {}"
            />
          </div>
        </section>

        <OpsSectionError v-if="redisInventoryError" title="Redis" :error="redisInventoryError" />

        <section v-else-if="snapshot?.redis_inventory.ok">
          <h2 class="text-sm font-semibold text-highlighted mb-2">
            Redis
          </h2>
          <OpsRedisInventoryCard
            :families="snapshot.redis_inventory.families"
            :total-keys="snapshot.redis_inventory.total_keys"
            :orphan-total="snapshot.redis_inventory.orphan_total"
            :computed-age-s="snapshot.redis_inventory.computed_age_s"
            :truncated="snapshot.redis_inventory.truncated"
          />
        </section>
      </div>
    </template>
  </UDashboardPanel>
</template>
