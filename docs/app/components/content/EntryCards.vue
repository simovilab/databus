<script setup lang="ts">
defineProps<{ cards: { title: string, to: string, text: string }[] }>()
</script>

<template>
  <ul class="not-prose my-6 grid gap-3 sm:grid-cols-2">
    <li v-for="card in cards" :key="card.to">
      <NuxtLink :to="card.to" class="block h-full rounded-xl border border-default p-5 transition-colors hover:border-primary">
        <span class="font-heading text-lg font-semibold text-highlighted">{{ card.title }}</span>
        <span class="mt-1 block text-muted">{{ card.text }}</span>
      </NuxtLink>
    </li>
  </ul>
</template>
