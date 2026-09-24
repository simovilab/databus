<script setup lang="ts">
import type { ServicesSection } from '~/types/ops'

const props = defineProps<{
  section: ServicesSection
}>()

const { public: publicConfig } = useRuntimeConfig()

const tiles = computed(() => {
  if (!props.section.ok) return []
  const s = props.section
  return [
    {
      label: 'Database',
      icon: 'i-lucide-database',
      ok: s.database.ok,
      lines: [`latency ${formatLatencyMs(s.database.latency_ms)}`]
    },
    {
      label: 'Redis',
      icon: 'i-lucide-layers',
      ok: s.redis.ok,
      lines: [
        `latency ${formatLatencyMs(s.redis.latency_ms)}`,
        s.redis.keys != null ? `${s.redis.keys} keys · ${s.redis.used_memory_mb ?? '—'} MB` : ''
      ].filter(Boolean)
    },
    {
      label: 'Broker',
      icon: 'i-lucide-arrow-left-right',
      ok: s.broker.ok,
      lines: (s.broker.queues ?? []).map(q => `${q.name}: depth ${q.depth}, ${q.consumers} consumers`),
      href: publicConfig.rabbitmqUrl || undefined
    },
    {
      label: 'Celery',
      icon: 'i-lucide-cpu',
      ok: s.celery.ok,
      lines: (s.celery.workers ?? []).map(w => `${w.name}: ${w.active} active`),
      href: publicConfig.flowerUrl || undefined
    },
    {
      label: 'MQTT',
      icon: 'i-lucide-radio-tower',
      ok: s.mqtt.ok,
      lines: [`last message ${formatAgeS(s.mqtt.last_message_age_s)}`]
    }
  ]
})
</script>

<template>
  <OpsSectionError v-if="!section.ok" title="Services" :error="section.error" />
  <div v-else class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
    <OpsServiceTile
      v-for="tile in tiles"
      :key="tile.label"
      :label="tile.label"
      :icon="tile.icon"
      :ok="tile.ok"
      :lines="tile.lines"
      :href="tile.href"
    />
  </div>
</template>
