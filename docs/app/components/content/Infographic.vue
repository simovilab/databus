<script setup lang="ts">
// public/media/infographics/<id>.{png,pdf}
defineProps<{ id: string, alt: string }>()
</script>

<template>
  <figure class="not-prose my-6">
    <a :href="asset(`media/infographics/${id}.png`)" class="block max-w-[420px]">
      <img :src="asset(`media/infographics/${id}.png`)" :alt="alt" loading="lazy" class="h-auto w-full rounded-lg border border-default">
    </a>
    <figcaption class="mt-2 text-sm">
      <a :href="asset(`media/infographics/${id}.pdf`)" class="text-muted underline underline-offset-4 hover:text-primary">PDF</a>
    </figcaption>
  </figure>
</template>
