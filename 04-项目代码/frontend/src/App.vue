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
            <div class="bubble" :class="{ wide: m.items && m.items.length }">
              <!-- 批量：左边只放文字（问题 + 回答），图表去右边 -->
              <template v-if="m.items && m.items.length">
                <div class="bubble-text" v-html="renderText(m.text)"></div>
                <div v-for="(it, j) in m.items" :key="j" class="inline-item">
                  <div class="inline-head">
                    <span class="inline-index">{{ j + 1 }}</span>
                    <span class="inline-q">{{ it.question }}</span>
                  </div>
                  <div class="inline-answer">{{ it.answer || it.error || '（无结果）' }}</div>
                </div>
                <div class="bubble-meta">
                  <span class="tag">批量</span>
                  <span>右侧看图</span>
                </div>
              </template>

              <!-- 单条 -->
              <template v-else>
                <div class="bubble-text" v-html="renderText(m.text)"></div>
                <div v-if="m.meta" class="bubble-meta">
                  <span class="tag">{{ routeLabel(m.meta.route) }}</span>
                  <span v-if="m.meta.latency_ms">{{ m.meta.latency_ms }} ms</span>
                  <span v-for="s in m.meta.sources || []" :key="s" class="tag source">{{ s }}</span>
                  <button class="link" @click="showResult(m.meta)">查看图表</button>
                </div>
              </template>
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
          <!-- 批量：右面板只放图（问题作小标题），文字在左边聊天 -->
          <template v-if="batchItems.length">
            <div v-show="tab === 'chart'" class="pane batch-pane">
              <div v-for="(it, i) in batchItems" :key="i" class="batch-block">
                <div class="batch-title">
                  <span class="inline-index">{{ i + 1 }}</span>
                  <span>{{ it.question }}</span>
                </div>
                <SpecChart v-if="plottable(it.chart)" :spec="it.chart" :height="320" />
                <div v-else class="batch-empty">此项没有图表（表格见「数据」）</div>
              </div>
            </div>

            <div v-show="tab === 'table'" class="pane batch-pane">
              <div v-for="(it, i) in batchItems" :key="i" class="batch-block">
                <div class="batch-title">
                  <span class="inline-index">{{ i + 1 }}</span>
                  <span>{{ it.question }}</span>
                </div>
                <DataTable v-if="it.columns && it.columns.length" :columns="it.columns" :rows="it.rows" />
                <div v-else class="batch-empty">此项没有数据表</div>
              </div>
            </div>

            <div v-show="tab === 'sql'" class="pane batch-pane">
              <div v-for="(it, i) in batchItems" :key="i" class="batch-block">
                <div class="batch-title">
                  <span class="inline-index">{{ i + 1 }}</span>
                  <span>{{ it.question }}</span>
                </div>
                <SqlDrawer v-if="it.sql" :sql="it.sql" :attempts="0" trace-id="" />
                <div v-else class="batch-empty">此项没有 SQL</div>
              </div>
            </div>
          </template>

          <!-- 单条 -->
          <template v-else-if="current">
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
import { ask, askBatch, overview } from './api'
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
const batchItems = ref([])        // 批量结果：左边聊天放文字，右边面板放图
const tab = ref('chart')
const chatBody = ref(null)
const meta = ref(null)
const healthy = ref(false)

// 批量特征词：命中就走 /ai/batch，由后端决定能不能真拆开
const BATCH_HINTS = ['和', '、', '，', ',', '；', ';', '同时', '还要', '以及', '再查', '顺便', '都发', '都要']
function looksBatch(q) {
  return BATCH_HINTS.some((h) => q.includes(h))
}

// 只有 line/bar/pie 且有数据时才画图；table/none 交给表格或占位提示
function plottable(chart) {
  if (!chart) return false
  if (!['line', 'bar', 'pie'].includes(chart.type)) return false
  return (chart.data && chart.data.length > 0) || (chart.series && chart.series.length > 0)
}

const isPlottable = computed(() => plottable(current.value && current.value.chart))

function routeLabel(route) {
  return (
    { data_query: '数据查询', qa: '问答', clarify: '需澄清', rag: '知识库', batch: '批量' }[route] || route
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
    // 像"批量问"的句子走 batch 接口；后端拆不出多句会自动退化成单问
    if (looksBatch(q)) {
      const data = await askBatch(q)
      if (data.route === 'batch' && data.count > 1) {
        // 左边聊天放文字，右边面板放图
        current.value = null
        batchItems.value = data.items
        tab.value = 'chart'
        messages.value.push({
          role: 'assistant',
          text: `已拆成 ${data.count} 项，分别查询：`,
          items: data.items,
        })
        healthy.value = true
        await scrollBottom()
        return
      }
      // 退化成单问
      batchItems.value = []
      messages.value.push({ role: 'assistant', text: data.answer || '（无回答）', meta: data })
      current.value = data
      tab.value = plottable(data.chart) ? 'chart' : 'sql'
      healthy.value = true
      return
    }

    batchItems.value = []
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
