<template>
  <div class="app">
    <!-- 顶栏 -->
    <header class="topbar">
      <div class="brand">
        <span class="logo">数</span>
        <div>
          <h1>数智通</h1>
          <p>电商智能分析 · 自然语言提问 → 数据/知识 → 图表</p>
        </div>
      </div>
      <div class="status" :class="{ ok: healthy }">
        {{ healthy ? '服务正常' : '检查服务中…' }}
      </div>
    </header>

    <!-- 指标卡 -->
    <MetricCards :meta="meta" />

    <!-- 主体 -->
    <main class="main">
      <!-- 左：对话 -->
      <section class="chat">
        <div class="chat-body" ref="chatBody">
          <div v-if="messages.length === 0" class="empty">
            <p class="empty-title">问点什么试试</p>
            <p class="empty-sub">支持数据查询、规则问答、批量指标</p>
          </div>

          <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
            <div class="bubble">
              <div class="bubble-text" v-html="renderText(m.text)"></div>
              <div v-if="m.meta" class="bubble-meta">
                <span class="tag">{{ routeLabel(m.meta.route) }}</span>
                <span v-if="m.meta.latency_ms">{{ m.meta.latency_ms }} ms</span>
                <span v-for="s in m.meta.sources || []" :key="s" class="tag source">{{ s }}</span>
                <button class="link" @click="showResult(m.meta)">查看图表</button>
              </div>
            </div>
          </div>

          <div v-if="loading" class="msg assistant">
            <div class="bubble thinking">思考中…</div>
          </div>
        </div>

        <div class="quick">
          <button
            v-for="q in quickQuestions"
            :key="q"
            class="chip"
            :disabled="loading"
            @click="submit(q)"
          >{{ q }}</button>
        </div>

        <div class="composer">
          <textarea
            v-model="input"
            rows="2"
            placeholder="例如：最近30天GMV趋势（Enter 发送，Shift+Enter 换行）"
            @keydown.enter.exact.prevent="submit()"
          ></textarea>
          <button class="send" :disabled="loading || !input.trim()" @click="submit()">
            发送
          </button>
        </div>
      </section>

      <!-- 右：结果 -->
      <section class="result">
        <div class="tabs">
          <button :class="{ active: tab === 'chart' }" @click="tab = 'chart'">图表</button>
          <button :class="{ active: tab === 'table' }" @click="tab = 'table'">数据</button>
          <button :class="{ active: tab === 'sql' }" @click="tab = 'sql'">SQL</button>
        </div>

        <div class="result-body">
          <template v-if="current">
            <div v-show="tab === 'chart'" class="pane">
              <SpecChart v-if="isPlottable" :spec="current.chart" />
              <div v-else-if="current.chart && current.chart.type === 'table'" class="placeholder">
                该结果行数较多，已用表格展示，请切到「数据」查看
              </div>
              <div v-else class="placeholder">这条回答没有图表（可能是规则问答或闲聊）</div>
            </div>

            <div v-show="tab === 'table'" class="pane">
              <DataTable :columns="current.columns" :rows="current.rows" />
            </div>

            <div v-show="tab === 'sql'" class="pane">
              <SqlDrawer :sql="current.sql" :attempts="current.attempts" :trace-id="current.trace_id" />
            </div>
          </template>

          <div v-else class="placeholder">先问一句，右侧会显示图表、数据和 SQL</div>
        </div>
      </section>
    </main>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { ask, overview } from './api'
import SpecChart from './components/SpecChart.vue'
import DataTable from './components/DataTable.vue'
import SqlDrawer from './components/SqlDrawer.vue'
import MetricCards from './components/MetricCards.vue'

const quickQuestions = [
  '最近30天GMV趋势',
  '销量前10的商品',
  '各品类销售占比',
  '退款率是多少',
  '把GMV趋势和品类占比都发我',
  '退款规则是什么',
]

const input = ref('')
const loading = ref(false)
const messages = ref([])
const current = ref(null)
const tab = ref('chart')
const chatBody = ref(null)
const meta = ref(null)
const healthy = ref(false)

// 只有 line/bar/pie 且有数据时才画图；table/none 交给表格或占位提示
const isPlottable = computed(() => {
  const c = current.value && current.value.chart
  if (!c) return false
  if (!['line', 'bar', 'pie'].includes(c.type)) return false
  return (c.data && c.data.length > 0) || (c.series && c.series.length > 0)
})

function routeLabel(route) {
  return (
    { data_query: '数据查询', qa: '问答', clarify: '需澄清', rag: '知识库' }[route] || route
  )
}

/**
 * 极简 Markdown：只处理 **加粗** 与行内代码，先转义再替换，避免 XSS。
 * 换行靠 CSS 的 white-space: pre-wrap，不需要转 <br>。
 */
function renderText(text) {
  const safe = String(text ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  return safe
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
}

function showResult(m) {
  current.value = m
  tab.value = m.chart && m.chart.type !== 'none' ? 'chart' : 'sql'
}

async function scrollBottom() {
  await nextTick()
  const el = chatBody.value
  if (el) el.scrollTop = el.scrollHeight
}

async function submit(preset) {
  const q = (preset ?? input.value).trim()
  if (!q || loading.value) return

  messages.value.push({ role: 'user', text: q })
  input.value = ''
  loading.value = true
  await scrollBottom()

  try {
    const data = await ask(q)
    messages.value.push({ role: 'assistant', text: data.answer || '（无回答）', meta: data })
    current.value = data
    tab.value = data.chart && data.chart.type !== 'none' ? 'chart' : 'sql'
    healthy.value = true
  } catch (err) {
    messages.value.push({
      role: 'assistant',
      text: `请求失败：${err.message}。请确认后端服务是否在运行。`,
    })
    healthy.value = false
  } finally {
    loading.value = false
    await scrollBottom()
  }
}

onMounted(async () => {
  try {
    meta.value = await overview()
    healthy.value = true
  } catch {
    healthy.value = false
  }
})
</script>
