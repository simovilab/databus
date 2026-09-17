<script setup lang="ts">
const { status, message, issues } = useOpsSnapshot()
const config = useRuntimeConfig()
const loginUrl = `${config.public.adminUrl}/admin/login/`

const content = computed(() => {
  switch (status.value) {
    case 'unauthenticated':
      return {
        icon: 'i-lucide-lock',
        title: 'Not authenticated',
        description: 'Log in with a Django staff account to view the ops dashboard.'
      }
    case 'unreachable':
      return {
        icon: 'i-lucide-plug-zap',
        title: 'Orchestrator unreachable',
        description: message.value ?? 'The orchestrator could not be reached.'
      }
    case 'invalid':
      return {
        icon: 'i-lucide-bug',
        title: 'Unexpected response shape',
        description: message.value ?? 'The orchestrator response did not match the expected contract.'
      }
    default:
      return {
        icon: 'i-lucide-loader-circle',
        title: 'Connecting…',
        description: 'Waiting for the first snapshot from the orchestrator.'
      }
  }
})
</script>

<template>
  <div class="flex flex-col items-center justify-center gap-3 py-24 text-center">
    <UIcon :name="content.icon" class="size-10 text-muted" />
    <p class="text-base font-medium text-highlighted">
      {{ content.title }}
    </p>
    <p class="text-sm text-muted max-w-md">
      {{ content.description }}
    </p>
    <UButton
      v-if="status === 'unauthenticated'"
      :to="loginUrl"
      target="_blank"
      icon="i-lucide-external-link"
      label="Log in to orchestrator"
    />
    <div v-if="status === 'invalid' && issues?.length" class="mt-2 text-left w-full max-w-lg">
      <p class="text-xs font-medium text-muted uppercase tracking-wide mb-1">
        Schema issues
      </p>
      <ul class="text-xs font-mono text-error bg-error/5 rounded-lg p-3 flex flex-col gap-1">
        <li v-for="issue in issues" :key="issue">
          {{ issue }}
        </li>
      </ul>
    </div>
  </div>
</template>
