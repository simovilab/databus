<script setup lang="ts">
/**
 * Persistent connection indicator shown in every page's navbar: live /
 * stale / unauthenticated / unreachable, plus how long ago the data was
 * last updated. Reads the shared useOpsSnapshot() instance, so it always
 * reflects the same poll as the rest of the page.
 */
const { status, message, isStale, secondsSinceFetch, snapshot } = useOpsSnapshot()
const config = useRuntimeConfig()
const loginUrl = `${config.public.adminUrl}/admin/login/`

const badge = computed(() => {
  if (isStale.value) {
    return { label: 'Stale data', color: 'warning' as const, icon: 'i-lucide-clock-alert' }
  }

  switch (status.value) {
    case 'ok':
      return { label: 'Live', color: 'success' as const, icon: 'i-lucide-circle-check' }
    case 'unauthenticated':
      return { label: 'Unauthenticated', color: 'warning' as const, icon: 'i-lucide-lock' }
    case 'unreachable':
      return { label: 'Orchestrator unreachable', color: 'error' as const, icon: 'i-lucide-plug-zap' }
    case 'invalid':
      return { label: 'Invalid response', color: 'error' as const, icon: 'i-lucide-bug' }
    case 'loading':
      return { label: 'Connecting…', color: 'neutral' as const, icon: 'i-lucide-loader-circle' }
    default:
      return { label: 'Unknown', color: 'neutral' as const, icon: 'i-lucide-help-circle' }
  }
})

const lastUpdateLabel = computed(() => {
  if (!snapshot.value) return null
  return `updated ${formatDurationS(secondsSinceFetch.value)} ago`
})
</script>

<template>
  <div class="flex items-center gap-2">
    <UTooltip v-if="status !== 'ok' && message" :text="message">
      <UBadge
        :color="badge.color"
        variant="subtle"
        :icon="badge.icon"
        class="cursor-default"
      >
        {{ badge.label }}
      </UBadge>
    </UTooltip>
    <UBadge
      v-else
      :color="badge.color"
      variant="subtle"
      :icon="badge.icon"
    >
      {{ badge.label }}
    </UBadge>

    <span v-if="lastUpdateLabel" class="text-xs text-muted whitespace-nowrap">
      {{ lastUpdateLabel }}
    </span>

    <ULink
      v-if="status === 'unauthenticated'"
      :to="loginUrl"
      target="_blank"
      class="text-xs text-primary underline whitespace-nowrap"
    >
      Log in
    </ULink>
  </div>
</template>
