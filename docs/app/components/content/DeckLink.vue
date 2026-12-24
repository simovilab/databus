<script setup lang="ts">
// public/media/decks/<id>.{html,pdf}
defineProps<{ id: string }>()
</script>

<template>
  <div class="not-prose my-4 flex flex-wrap gap-3">
    <UButton :href="asset(`media/decks/${id}.html`)" external icon="i-lucide-monitor" label="Open in the browser" />
    <UButton :href="asset(`media/decks/${id}.pdf`)" external color="neutral" variant="subtle" icon="i-lucide-file" label="Download the PDF" />
  </div>
</template>
