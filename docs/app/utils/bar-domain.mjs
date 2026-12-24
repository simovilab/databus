// The value axis of every bar chart: from zero, with headroom for the value labels.
// Shared by MetricBars.vue and scripts/check-site.mjs, which checks every charts/*.json.
export function barDomain(rows, keys) {
  const values = rows.flatMap(row => keys.map(key => Number(row[key])))
  return [0, Math.ceil(Math.max(...values) * 1.15)]
}
