<script setup lang="ts">
defineProps<{
  title: string
  error: string
}>()
</script>

<template>
  <div class="flex items-start gap-3 rounded-lg border border-error/30 bg-error/5 p-4">
    <UIcon name="i-lucide-circle-alert" class="size-5 shrink-0 text-error mt-0.5" />
    <div class="min-w-0">
      <p class="text-sm font-medium text-highlighted">
        {{ title }} unavailable
      </p>
      <p class="text-sm text-muted break-words">
        {{ error }}
      </p>
    </div>
  </div>
</template>
