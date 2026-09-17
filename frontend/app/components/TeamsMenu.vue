<script setup lang="ts">
defineProps<{
  collapsed?: boolean
}>()
</script>

<template>
  <div class="flex items-center gap-2 px-2 py-1.5">
    <UIcon name="i-lucide-bus-front" class="size-6 shrink-0 text-primary" />
    <div v-if="!collapsed" class="min-w-0">
      <p class="text-sm font-semibold text-highlighted truncate">
        Databús Ops
      </p>
      <p class="text-xs text-muted truncate">
        Live monitoring
      </p>
    </div>
  </div>
</template>
