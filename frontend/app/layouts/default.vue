<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'

useDashboard()

const open = ref(false)

const links = [[{
  label: 'Overview',
  icon: 'i-lucide-layout-dashboard',
  to: '/',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Runs',
  icon: 'i-lucide-route',
  to: '/runs',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Vehicles',
  icon: 'i-lucide-bus',
  to: '/vehicles',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Activity',
  icon: 'i-lucide-activity',
  to: '/activity',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'System',
  icon: 'i-lucide-server-cog',
  to: '/system',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'GTFS',
  icon: 'i-lucide-map',
  to: '/gtfs',
  onSelect: () => {
    open.value = false
  }
}]] satisfies NavigationMenuItem[][]

const groups = computed(() => [{
  id: 'links',
  label: 'Go to',
  items: links.flat()
}])
</script>

<template>
  <UDashboardGroup unit="rem">
    <UDashboardSidebar
      id="default"
      v-model:open="open"
      collapsible
      resizable
      class="bg-elevated/25"
      :ui="{ footer: 'lg:border-t lg:border-default' }"
    >
      <template #header="{ collapsed }">
        <TeamsMenu :collapsed="collapsed" />
      </template>

      <template #default="{ collapsed }">
        <UDashboardSearchButton :collapsed="collapsed" class="bg-transparent ring-default" />

        <UNavigationMenu
          :collapsed="collapsed"
          :items="links[0]"
          orientation="vertical"
          tooltip
          popover
        />
      </template>

      <template #footer="{ collapsed }">
        <UserMenu :collapsed="collapsed" />
      </template>
    </UDashboardSidebar>

    <UDashboardSearch :groups="groups" />

    <slot />
  </UDashboardGroup>
</template>
