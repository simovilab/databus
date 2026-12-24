<script setup lang="ts">
// Bar chart from charts/<id>.json. The table is in the static HTML; the chart is drawn
// on the client, so without JavaScript the numbers are still there.
const props = defineProps<{ id: string }>()
const chart = chartById(props.id)

const horizontal = chart.orientation === 'horizontal'
// Our model is green (--chart-1), everything compared with it is grey (--chart-2).
const categories = Object.fromEntries(
  chart.series.map((s, i) => [s.key, { name: s.label, color: `var(--chart-${i + 1})` }])
)
const keys = chart.series.map(s => s.key)
const rows = chart.highlight
  ? chart.rows.map(r => ({ ...r, fill: `var(--chart-${r.label === chart.highlight ? 1 : 2})` }))
  : chart.rows
const height = horizontal ? 56 * chart.rows.length + 24 : 280
const category = (i: number) => chart.rows[i]?.label ?? ''
const none = () => ''
// Bars start at zero. They carry their values, so the value axis stays blank.
const domain = barDomain(chart.rows, keys)
</script>

<template>
  <figure class="not-prose my-8 rounded-xl border border-default p-4 sm:p-6" :aria-label="`${chart.title}. ${chart.description}`">
    <figcaption class="mb-4">
      <p class="font-heading text-lg font-semibold text-highlighted">{{ chart.title }}</p>
      <p class="text-sm text-muted">{{ chart.description }}</p>
    </figcaption>

    <ClientOnly>
      <div role="img" :aria-label="chart.description" class="text-muted" :style="{ minHeight: `${height}px` }">
        <LazyBarChart
          :data="rows"
          :height="height"
          :categories="categories"
          :y-axis="keys"
          x-axis="label"
          :x-formatter="horizontal ? none : category"
          :y-formatter="horizontal ? category : none"
          :orientation="horizontal ? 'horizontal' : 'vertical'"
          :category-axis-width="horizontal ? 130 : undefined"
          :radius="4"
          :bar-gap="2"
          :padding="{ top: 20, right: 16, bottom: 4, left: 0 }"
          :hide-legend="keys.length === 1"
          :y-domain="domain"
          :x-domain-line="!horizontal"
          :x-tick-line="false"
          :y-domain-line="horizontal"
          :y-tick-line="false"
          :x-grid-line="false"
          :y-grid-line="false"
          :value-label="{ label: (d: { y: number }) => `${d.y} ${chart.unit}`, labelFontSize: keys.length > 1 ? 11 : 12 }"
          :accessible-data-table="false"
        />
      </div>
      <details class="mt-3 text-sm">
        <summary class="cursor-pointer text-muted hover:text-primary">Show the numbers</summary>
        <ChartTable :chart="chart" />
      </details>
      <template #fallback>
        <ChartTable :chart="chart" />
      </template>
    </ClientOnly>

    <p class="mt-3 text-sm text-muted">
      <template v-if="chart.note">{{ chart.note }} </template>{{ ' ' }}Source:
      <NuxtLink :to="chart.source.href" class="underline underline-offset-4 hover:text-primary">{{ chart.source.label }}</NuxtLink>.
    </p>
  </figure>
</template>
