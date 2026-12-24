<script setup lang="ts">
// A diagram from public/media/diagrams/<id>-{light,dark}.svg. Both are in the page and
// CSS picks one, so there is no flash; the hidden lazy image is not downloaded.
const props = defineProps<{ id: string, alt: string }>()
const light = asset(`media/diagrams/${props.id}-light.svg`)
const dark = asset(`media/diagrams/${props.id}-dark.svg`)
</script>

<template>
  <figure class="not-prose my-8">
    <UModal :title="alt" :ui="{ content: 'max-w-[96vw] w-[96vw]', body: 'overflow-auto' }">
      <button type="button" class="block w-full cursor-zoom-in rounded-lg" :aria-label="`Enlarge diagram: ${alt}`">
        <img :src="light" :alt="alt" loading="lazy" class="mx-auto h-auto max-h-[min(75vh,48rem)] w-auto max-w-full dark:hidden">
        <img :src="dark" :alt="alt" loading="lazy" class="mx-auto hidden h-auto max-h-[min(75vh,48rem)] w-auto max-w-full dark:block">
      </button>
      <template #body>
        <img :src="light" :alt="alt" class="mx-auto h-auto w-full min-w-[40rem] max-w-[87.5rem] dark:hidden">
        <img :src="dark" :alt="alt" loading="lazy" class="mx-auto hidden h-auto w-full min-w-[40rem] max-w-[87.5rem] dark:block">
      </template>
    </UModal>
  </figure>
</template>
