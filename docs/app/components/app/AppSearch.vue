<script setup lang="ts">
import type { ContentNavigationItem } from '@nuxt/content'

// Same search as Docus, but the index (and the SQLite engine behind it) is loaded
// the first time search is opened instead of on every page.
defineProps<{ navigation?: ContentNavigationItem[] }>()

const { open } = useContentSearch()
const { data: files, execute } = useLazyAsyncData('search_docs', () => queryCollectionSearchSections('docs', { ignoredTags: ['style'] }), {
  server: false,
  immediate: false
})
watch(open, (value) => {
  if (value && !files.value) execute()
})
</script>

<template>
  <LazyUContentSearch :files="files ?? []" :navigation="navigation" />
</template>
