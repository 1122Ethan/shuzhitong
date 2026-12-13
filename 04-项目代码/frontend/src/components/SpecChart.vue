<template>
  <div ref="el" class="chart" :style="{ height: height + 'px' }"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
// 按需引入：只打包用到的三种图 + 组件，产物比全量 echarts 小一半以上
import * as echarts from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import {
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([
  LineChart,
  BarChart,
  PieChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  TitleComponent,
  CanvasRenderer,
])

const props = defineProps({
  spec: { type: Object, required: true },
  height: { type: Number, default: 420 },
})

const el = ref(null)
let chart = null

function option() {
  const s = props.spec || {}
  const type = s.type || 'bar'
  const xField = s.xField || ''
  const yField = s.yField || ''
  const rows = s.data || []
  const unit = s.unit ? ` ${s.unit}` : ''

  if (type === 'pie') {
    return {
      tooltip: { trigger: 'item' },
      legend: { bottom: 0, textStyle: { color: '#c9d1d9' } },
      series: [
        {
          type: 'pie',
          radius: ['38%', '68%'],
          center: ['50%', '45%'],
          data: rows.map((r) => ({ name: r[xField], value: r[yField] })),
          label: { color: '#c9d1d9', formatter: '{b}\n{d}%' },
        },
      ],
    }
  }

  const categories = rows.map((r) => r[xField])
  const series = (s.series && s.series.length
    ? s.series
    : [{ name: yField, data: rows.map((r) => r[yField]) }]
  ).map((it) => ({
    name: it.name,
    type,
    smooth: type === 'line',
    areaStyle: type === 'line' ? { opacity: 0.12 } : undefined,
    data: it.data,
    barMaxWidth: 28,
  }))

  return {
    tooltip: { trigger: 'axis', valueFormatter: (v) => `${v}${unit}` },
    legend: { top: 0, textStyle: { color: '#c9d1d9' } },
    grid: { left: 56, right: 24, top: 40, bottom: 64 },
    xAxis: {
      type: 'category',
      data: categories,
      axisLabel: { color: '#8b949e', rotate: categories.length > 12 ? 40 : 0 },
      axisLine: { lineStyle: { color: '#30363d' } },
    },
    yAxis: {
      type: 'value',
      name: `${yField}${unit}`,
      nameTextStyle: { color: '#8b949e' },
      axisLabel: { color: '#8b949e' },
      splitLine: { lineStyle: { color: '#21262d' } },
    },
    series,
  }
}

function render() {
  if (!el.value) return
  if (!chart) chart = echarts.init(el.value, null, { renderer: 'canvas' })
  chart.setOption(option(), true)
}

function resize() {
  chart && chart.resize()
}

onMounted(() => {
  render()
  window.addEventListener('resize', resize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  chart && chart.dispose()
  chart = null
})

watch(() => props.spec, render, { deep: true })
</script>

<style scoped>
.chart {
  width: 100%;
  height: 420px;
}
</style>