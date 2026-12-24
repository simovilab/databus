export interface ChartData {
  title: string
  /** One sentence that says what the chart shows, read by screen readers. */
  description: string
  unit: string
  orientation?: 'horizontal' | 'vertical'
  category: string
  /** Up to two series; colors follow this order. */
  series: { key: string, label: string }[]
  rows: ({ label: string } & Record<string, string | number>)[]
  /** Label of the row drawn in the accent color; the others are grey. */
  highlight?: string
  note?: string
  source: { label: string, href: string }
}

const files = import.meta.glob<ChartData>('~~/charts/*.json', { eager: true, import: 'default' })

export function chartById(id: string): ChartData {
  const hit = Object.entries(files).find(([path]) => path.endsWith(`/${id}.json`))
  if (!hit) throw new Error(`No chart file charts/${id}.json`)
  return hit[1]
}
