<script setup lang="ts">
defineProps<{ title: string, links?: { label: string, to: string }[] }>()
</script>

<template>
  <UContainer class="max-w-4xl pt-10 pb-2 text-center sm:pt-14">
    <h1 class="text-balance font-heading text-4xl font-bold leading-tight text-highlighted sm:text-5xl">
      {{ title }}
    </h1>
    <div class="mx-auto mt-6 max-w-2xl text-pretty text-lg text-muted [&_p]:m-0">
      <slot mdc-unwrap="p" />
    </div>
    <div v-if="links?.length" class="mt-8 flex flex-wrap justify-center gap-3">
      <UButton
        v-for="(link, i) in links"
        :key="link.to"
        :to="link.to"
        :label="link.label"
        size="xl"
        :color="i ? 'neutral' : 'primary'"
        :variant="i ? 'subtle' : 'solid'"
        :class="i ? '' : 'text-white dark:text-neutral-950'"
      />
    </div>
  </UContainer>
</template>
