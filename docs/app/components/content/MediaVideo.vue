<script setup lang="ts">
// public/media/videos/<id>.{mp4,png,vtt,md}. The video is fetched only when played.
const props = defineProps<{ id: string, title?: string, transcript?: boolean }>()
const base = asset(`media/videos/${props.id}`)
const video = ref<HTMLVideoElement>()
const started = ref(false)
</script>

<template>
  <figure class="not-prose my-6">
    <div class="relative overflow-hidden rounded-lg border border-accented">
      <video
        ref="video"
        controls
        playsinline
        preload="none"
        width="1280"
        height="720"
        :poster="`${base}.png`"
        :aria-label="title || id.replaceAll('-', ' ')"
        class="block aspect-video h-auto w-full bg-elevated"
        :class="started ? '' : 'dark:brightness-75'"
        @play="started = true"
      >
        <source :src="`${base}.mp4`" type="video/mp4">
        <track kind="captions" :src="`${base}.vtt`" srclang="en" label="English" default>
      </video>
      <ClientOnly>
        <button
          v-if="!started"
          type="button"
          class="absolute bottom-12 right-3 flex size-10 sm:bottom-20 sm:right-5 sm:size-14 cursor-pointer items-center justify-center rounded-full bg-primary text-inverted shadow-lg"
          :aria-label="`Play video: ${title || id.replaceAll('-', ' ')}`"
          @click="video?.play()"
        >
          <UIcon name="i-lucide-play" class="size-6 translate-x-0.5" />
        </button>
      </ClientOnly>
    </div>
    <figcaption v-if="transcript !== false" class="mt-2 text-sm">
      <a :href="`${base}.md`" class="text-muted underline underline-offset-4 hover:text-primary">Transcript</a>
    </figcaption>
  </figure>
</template>
