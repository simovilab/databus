<script setup lang="ts">
defineProps<{
  label: string
  icon: string
  ok: boolean
  lines: string[]
  /** Outbound link to an existing tool (e.g. Flower, RabbitMQ management). Omit/empty hides it. */
  href?: string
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
        <UButton
          v-if="href"
          :to="href"
          target="_blank"
          rel="noopener"
          variant="link"
          color="neutral"
          size="xs"
          icon="i-lucide-external-link"
          class="p-0"
        />
      </div>
      <p v-for="line in lines" :key="line" class="text-xs text-muted truncate">
        {{ line }}
      </p>
    </div>
  </div>
</template>
