<script setup lang="ts">
import type { FeedsSection } from '~/types/ops'

defineProps<{
  section: FeedsSection
}>()
</script>

<template>
  <OpsSectionError v-if="!section.ok" title="Feeds" :error="section.error" />
  <div v-else class="grid grid-cols-1 sm:grid-cols-2 gap-3">
    <OpsFeedCard
      label="Vehicle Positions"
      :age-s="section.vehicle_positions.last_built_age_s"
      :entities="section.vehicle_positions.entities"
      :stale-excluded="section.vehicle_positions.stale_excluded"
      :max-age-s="section.vehicle_positions.max_age_s"
      :last-error="section.vehicle_positions.last_error"
      :last-error-age-s="section.vehicle_positions.last_error_age_s"
    />
    <OpsFeedCard
      label="Trip Updates"
      :age-s="section.trip_updates.last_built_age_s"
      :entities="section.trip_updates.entities"
      :last-error="section.trip_updates.last_error"
      :last-error-age-s="section.trip_updates.last_error_age_s"
    />
  </div>
</template>
