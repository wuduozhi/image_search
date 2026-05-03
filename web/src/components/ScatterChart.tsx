import ReactECharts from 'echarts-for-react'
import type { EChartsOption } from 'echarts'

export type ScatterPoint = {
  image_id: string
  image_url: string
  category: string
  x: number
  y: number
}

const palette = [
  '#5470c6',
  '#91cc75',
  '#fac858',
  '#ee6666',
  '#73c0de',
  '#3ba272',
  '#fc8452',
  '#9a60b4',
  '#ea7ccc',
]

function colorFor(categories: string[], cat: string) {
  const idx = Math.max(0, categories.indexOf(cat))
  return palette[idx % palette.length]
}

type Props = {
  points: ScatterPoint[]
  height?: number
}

export function ScatterChart({ points, height = 480 }: Props) {
  const cats = [...new Set(points.map((p) => p.category || 'default'))]
  const series = cats.map((cat) => ({
    name: cat,
    type: 'scatter' as const,
    data: points
      .filter((p) => (p.category || 'default') === cat)
      .map((p) => ({
        value: [p.x, p.y],
        image_id: p.image_id,
        image_url: p.image_url,
      })),
    itemStyle: { color: colorFor(cats, cat) },
  }))

  const option: EChartsOption = {
    tooltip: {
      trigger: 'item',
      formatter: (params: unknown) => {
        const p = params as {
          seriesName?: string
          data?: { image_id?: string; image_url?: string }
        }
        const d = p.data
        if (!d?.image_id) return ''
        const img = d.image_url
          ? `<img src="${d.image_url}" style="max-width:120px;max-height:120px;display:block;margin-top:6px" />`
          : ''
        return `<div><b>${p.seriesName}</b><br/>${d.image_id}</div>${img}`
      },
    },
    legend: { type: 'scroll', bottom: 0 },
    grid: { left: 48, right: 24, top: 24, bottom: 72 },
    xAxis: { splitLine: { show: true } },
    yAxis: { splitLine: { show: true } },
    series,
  }

  return <ReactECharts option={option} style={{ height }} notMerge lazyUpdate />
}
