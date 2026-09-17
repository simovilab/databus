<script setup lang="ts">
import type { RunState } from '~/types/ops'

const props = defineProps<{
  state: RunState | string
}>()

const color = computed(() => runStateColor(props.state))
</script>

<template>
  <UBadge :color="color" variant="subtle" class="whitespace-nowrap">
    {{ state }}
  </UBadge>
</template>
