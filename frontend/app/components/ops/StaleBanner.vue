<script setup lang="ts">
/**
 * Shown below the page header whenever the composable is serving a
 * previously-good snapshot because the latest poll failed.
 */
const { isStale, message, secondsSinceFetch } = useOpsSnapshot()
</script>

<template>
  <UAlert
    v-if="isStale"
    color="warning"
    variant="subtle"
    icon="i-lucide-clock-alert"
    title="Showing stale data"
    :description="`Last successful update ${formatDurationS(secondsSinceFetch)} ago.${message ? ` (${message})` : ''}`"
  />
</template>
