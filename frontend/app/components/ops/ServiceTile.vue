<script setup lang="ts">
defineProps<{
  label: string
  icon: string
  ok: boolean
  lines: string[]
}>()
</script>

<template>
  <div class="flex items-start gap-3 rounded-lg border border-default p-4">
    <UIcon :name="icon" class="size-5 shrink-0 mt-0.5" :class="ok ? 'text-success' : 'text-error'" />
    <div class="min-w-0 flex-1">
      <div class="flex items-center gap-2">
        <p class="text-sm font-medium text-highlighted">
          {{ label }}
        </p>
        <UBadge :color="healthColor(ok)" variant="subtle" size="sm">
          {{ ok ? 'OK' : 'Down' }}
        </UBadge>
      </div>
      <p v-for="line in lines" :key="line" class="text-xs text-muted truncate">
        {{ line }}
      </p>
    </div>
  </div>
</template>
