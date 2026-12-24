<script setup lang="ts">
// The name with a small mark before it (app.config.ts, header.mark). Replaces Docus's logo.
const header = useAppConfig().header as { title?: string, mark?: string }
</script>

<template>
  <span class="flex items-center gap-2 font-heading">
    <img v-if="header.mark" :src="asset(header.mark)" alt="" width="22" height="22" class="size-[22px] rounded-full bg-white">
    {{ header.title }}
  </span>
</template>
