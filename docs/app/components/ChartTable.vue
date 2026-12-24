<script setup lang="ts">
import type { ChartData } from '~/utils/charts'

// A row may carry `<key>Text` to print a value differently, e.g. "~19 s".
defineProps<{ chart: ChartData }>()
</script>

<template>
  <table class="mt-2 w-full text-sm">
    <caption class="sr-only">{{ chart.title }}</caption>
    <thead>
      <tr class="border-b border-default text-left">
        <th scope="col" class="py-1.5 pr-3 font-semibold">{{ chart.category }}</th>
        <th v-for="s in chart.series" :key="s.key" scope="col" class="py-1.5 pr-3 font-semibold">{{ s.label }}</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="row in chart.rows" :key="row.label" class="border-b border-default/60">
        <th scope="row" class="py-1.5 pr-3 text-left font-normal">{{ row.label }}</th>
        <td v-for="s in chart.series" :key="s.key" class="py-1.5 pr-3 tabular-nums">
          {{ row[`${s.key}Text`] ?? `${row[s.key]} ${chart.unit}` }}
        </td>
      </tr>
    </tbody>
  </table>
</template>
