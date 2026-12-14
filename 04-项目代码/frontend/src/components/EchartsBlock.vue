<template>
  <div ref="el" class="echarts-block" :style="{ height: height + 'px' }"></div>
</template>

<script setup>
/**
 * 渲染「完整 ECharts option」的组件。
 * 和 SpecChart 的区别：
 * - SpecChart 吃后端约定的精简 spec（type/title/xField/yField/data）
 * - 本组件吃 Dify 工作流输出的完整 option（title/xAxis/yAxis/series...）
 *
 * Dify 的 ECharts 插件给的是默认浅色主题（深底上字发灰），
 * 所以这里统一套一层深色主题：标题/图例/坐标轴文字都调亮。
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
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
  option: { type: Object, required: true },
  height: { type: Number, default: 340 },
})

const el = ref(null)
let chart = null
let ro = null

// 主题色
const C_TEXT = '#e6edf3'
const C_SUB = '#9da7b3'
const C_LINE = '#30363d'
const C_BG = 'transparent'

function axisTheme(axis) {
  const apply = (a) => {
    if (!a || typeof a !== 'object') return a
    return {
      ...a,
      axisLabel: { color: C_SUB, ...(a.axisLabel || {}) },
      nameTextStyle: { color: C_SUB, ...(a.nameTextStyle || {}) },
      axisLine: { lineStyle: { color: C_LINE, ...((a.axisLine || {}).lineStyle || {}) }, ...(a.axisLine || {}) },
      splitLine: { lineStyle: { color: C_LINE, type: 'dashed', ...((a.splitLine || {}).lineStyle || {}) }, ...(a.splitLine || {}) },
    }
  }
  if (Array.isArray(axis)) return axis.map(apply)
  return apply(axis)
}

/** 在 Dify 给的 option 上叠一层可读性主题（不覆盖它已有的显式设置） */
function withTheme(opt) {
  let out
  try {
    out = JSON.parse(JSON.stringify(opt || {}))
  } catch {
    out = {}
  }

  out.backgroundColor = out.backgroundColor || C_BG
  out.textStyle = { color: C_TEXT, ...(out.textStyle || {}) }

  // 标题
  const title = Array.isArray(out.title) ? out.title[0] : out.title
  if (title && typeof title === 'object') {
    title.textStyle = {
      color: C_TEXT,
      fontSize: 15,
      fontWeight: 600,
      ...(title.textStyle || {}),
    }
    if (Array.isArray(out.title)) out.title[0] = title
    else out.title = title
  }

  // 图例
  if (out.legend && typeof out.legend === 'object') {
    out.legend = {
      ...out.legend,
      textStyle: { color: C_SUB, fontSize: 12, ...(out.legend.textStyle || {}) },
    }
  }

  // 坐标轴
  if (out.xAxis !== undefined) out.xAxis = axisTheme(out.xAxis)
  if (out.yAxis !== undefined) out.yAxis = axisTheme(out.yAxis)

  // 饼图标签
  if (Array.isArray(out.series)) {
    out.series = out.series.map((s) => {
      if (!s || typeof s !== 'object') return s
      const next = { ...s }
      if (next.type === 'pie') {
        next.label = { color: C_TEXT, ...(next.label || {}) }
        next.labelLine = {
          lineStyle: { color: C_SUB, ...((next.labelLine || {}).lineStyle || {}) },
          ...(next.labelLine || {}),
        }
      }
      return next
    })
  }

  return out
}

function render() {
  if (!el.value) return
  if (!chart) chart = echarts.init(el.value, null, { renderer: 'canvas' })
  chart.setOption(withTheme(props.option), true)
}

function resize() {
  chart && chart.resize()
}

onMounted(() => {
  render()
  window.addEventListener('resize', resize)
  // 标签切换时容器从 display:none 变可见，尺寸会变化，需要重新 resize
  if (typeof ResizeObserver !== 'undefined' && el.value) {
    ro = new ResizeObserver(() => resize())
    ro.observe(el.value)
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  if (ro) {
    ro.disconnect()
    ro = null
  }
  chart && chart.dispose()
  chart = null
})

watch(() => props.option, render, { deep: true })
</script>

<style scoped>
.echarts-block {
  width: 100%;
  margin: 10px 0;
  border-radius: 8px;
  background: #0d1117;
  border: 1px solid #21262d;
}
</style>
