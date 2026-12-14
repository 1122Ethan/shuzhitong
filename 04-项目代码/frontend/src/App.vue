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
      <div class="topbar-right">
        <button class="native-btn" @click="nativeOpen = true">Dify 原生界面</button>
        <div class="status" :class="{ ok: healthy }">
          {{ healthy ? 'Dify 已连接' : 'Dify 未连接' }}
        </div>
      </div>
    </header>

    <!-- Dify 原生界面（iframe 嵌入，对应讲义 07-③） -->
    <div v-if="nativeOpen" class="native-mask" @click.self="nativeOpen = false">
      <div class="native-dialog">
        <div class="native-head">
          <span>Dify 原生界面（官方 Web App）</span>
          <button class="native-close" @click="nativeOpen = false">关闭</button>
        </div>
        <iframe
          v-if="difyWebappUrl"
          :src="difyWebappUrl"
          class="native-frame"
          allow="clipboard-read; clipboard-write"
        ></iframe>
        <div v-else class="native-empty">
          <p>还没配置 Web App 地址（`src/api.js` 的 DIFY_WEBAPP_URL）。</p>
        </div>
      </div>
    </div>
    <!-- 主体 -->
    <main class="main">
      <!-- 左：对话（只放文字） -->
      <section class="chat">
        <div class="chat-body" ref="chatBody">
          <div v-if="messages.length === 0" class="empty">
            <p class="empty-title">问点什么试试</p>
            <p class="empty-sub">数据查询、规则问答、商品咨询 · 答案与图表由 Dify 工作流生成</p>
          </div>

          <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
            <div class="bubble" :class="{ wide: m.meta && m.meta.hasBlocks }">
              <div class="bubble-text" v-html="renderText(m.text)"></div>
              <div v-if="m.meta" class="bubble-meta">
                <span class="tag">Dify 工作流</span>
                <span v-if="m.meta.hasBlocks" class="tag block-hint">
                  {{ m.meta.counts }}
                </span>
                <span v-if="m.meta.latency_ms">{{ m.meta.latency_ms }} ms</span>
                <button v-if="m.meta.hasBlocks" class="link" @click="focusTab()">右侧查看</button>
              </div>
            </div>
          </div>

          <div v-if="loading" class="msg assistant">
            <div class="bubble thinking">Dify 工作流处理中…</div>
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
            placeholder="例如：按天的GMV趋势（Enter 发送，Shift+Enter 换行）"
            @keydown.enter.exact.prevent="submit()"
          ></textarea>
          <button class="send" :disabled="loading || !input.trim()" @click="submit()">
            发送
          </button>
        </div>
      </section>

      <!-- 右：Dify 返回的结构化内容 -->
      <section class="result">
        <div class="tabs">
          <button :class="{ active: tab === 'chart' }" @click="tab = 'chart'">
            图表 <em v-if="blocks.charts.length">{{ blocks.charts.length }}</em>
          </button>
          <button :class="{ active: tab === 'table' }" @click="tab = 'table'">
            数据 <em v-if="blocks.tables.length">{{ blocks.tables.length }}</em>
          </button>
          <button :class="{ active: tab === 'sql' }" @click="tab = 'sql'">
            SQL <em v-if="blocks.sqls.length">{{ blocks.sqls.length }}</em>
          </button>
          <button :class="{ active: tab === 'source' }" @click="tab = 'source'">
            出处 <em v-if="blocks.sources.length">{{ blocks.sources.length }}</em>
          </button>
        </div>

        <div class="result-body">
          <!-- 图表 -->
          <div v-show="tab === 'chart'" class="pane batch-pane">
            <template v-if="blocks.charts.length">
              <div v-for="(c, i) in blocks.charts" :key="i" class="batch-block">
                <div class="batch-title">
                  <span class="inline-index">{{ i + 1 }}</span>
                  <span>{{ c.title }}</span>
                </div>
                <EchartsBlock :option="c.option" :height="340" />
              </div>
            </template>
            <div v-else class="batch-empty">本次回答没有图表</div>
          </div>

          <!-- 数据（markdown 表格） -->
          <div v-show="tab === 'table'" class="pane batch-pane">
            <template v-if="blocks.tables.length">
              <div v-for="(t, i) in blocks.tables" :key="i" class="batch-block">
                <table class="md-table">
                  <thead>
                    <tr>
                      <th v-for="(h, j) in t.header" :key="j">{{ h }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(r, k) in t.rows" :key="k">
                      <td v-for="(c, j) in r" :key="j">{{ c }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </template>
            <div v-else class="batch-empty">本次回答没有明细表</div>
          </div>

          <!-- SQL -->
          <div v-show="tab === 'sql'" class="pane batch-pane">
            <template v-if="blocks.sqls.length">
              <pre v-for="(s, i) in blocks.sqls" :key="i" class="code-block">{{ s }}</pre>
            </template>
            <div v-else class="batch-empty">本次回答没有 SQL 语句</div>
          </div>

          <!-- 出处 -->
          <div v-show="tab === 'source'" class="pane batch-pane">
            <template v-if="blocks.sources.length">
              <ul class="source-list">
                <li v-for="(s, i) in blocks.sources" :key="i">{{ s }}</li>
              </ul>
            </template>
            <div v-else class="batch-empty">本次回答没有知识库出处</div>
          </div>
        </div>
      </section>
    </main>
  </div>
</template>

<script setup>
import { nextTick, onMounted, reactive, ref } from 'vue'
import { askWorkflow, DIFY_WEBAPP_URL } from './api'
import EchartsBlock from './components/EchartsBlock.vue'

const quickQuestions = [
  '按天的GMV趋势',
  '销量前10的商品',
  '各品类销售占比',
  '哪个城市销售额最高',
  '各城市销售额对比',
  '退款规则是什么',
  'iPhone 15 Pro 有什么卖点',
]

const input = ref('')
const loading = ref(false)
const messages = ref([])
const tab = ref('chart')
const chatBody = ref(null)
const healthy = ref(false)
const nativeOpen = ref(false)
const difyWebappUrl = DIFY_WEBAPP_URL

// Dify 返回的结构化内容（4 个标签的数据源）
const blocks = reactive({ charts: [], tables: [], sqls: [], sources: [] })

/** 极简 Markdown：只处理 **加粗** 与 `行内代码`，先转义避免 XSS */
function renderText(text) {
  const safe = String(text ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  return safe
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
}

/** 把 markdown 表格文本解析成 {header, rows} */
function parseMdTable(md) {
  const lines = String(md || '')
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l.startsWith('|'))
  if (lines.length < 2) return null

  const cells = (line) =>
    line
      .replace(/^\|/, '')
      .replace(/\|$/, '')
      .split('|')
      .map((s) => s.trim())

  const header = cells(lines[0])
  const rows = lines.slice(2).map(cells).filter((r) => r.some((c) => c !== ''))
  return header.length ? { header, rows } : null
}

/**
 * 解析 Dify 返回的 answer。
 *
 * 约定 4 种带围栏的块：
 *   ```echarts  → 图表（JSON option）
 *   ```sql      → SQL 语句
 *   ```table    → markdown 明细表
 *   ```sources  → 知识库出处（一行一个）
 *
 * 其余内容按普通文字处理（多段文字用空行拼接）。
 */
function parseAnswer(text) {
  const src = String(text || '')
  const out = { text: '', charts: [], tables: [], sqls: [], sources: [] }

  const re = /```(echarts|sql|table|sources)\s*([\s\S]*?)```/g
  const texts = []
  let last = 0
  let m

  while ((m = re.exec(src)) !== null) {
    const before = src.slice(last, m.index).trim()
    if (before) texts.push(before)

    const kind = m[1]
    const body = (m[2] || '').trim()

    if (kind === 'echarts') {
      try {
        const option = JSON.parse(body)
        out.charts.push({
          title: (option && option.title && option.title.text) || `图表 ${out.charts.length + 1}`,
          option,
        })
      } catch {
        texts.push(m[0]) // 解析失败就当文字展示，别丢内容
      }
    } else if (kind === 'sql') {
      if (body) out.sqls.push(body)
    } else if (kind === 'table') {
      const t = parseMdTable(body)
      if (t) out.tables.push(t)
      else if (body) texts.push(body)
    } else if (kind === 'sources') {
      body
        .split('\n')
        .map((s) => s.replace(/^[-*·\s]+/, '').trim())
        .filter(Boolean)
        .forEach((s) => {
          if (!out.sources.includes(s)) out.sources.push(s)
        })
    }
    last = re.lastIndex
  }

  const tail = src.slice(last).trim()
  if (tail) texts.push(tail)

  out.text = texts.join('\n\n') || '（Dify 没有返回文字内容）'
  return out
}

async function scrollBottom() {
  await nextTick()
  const el = chatBody.value
  if (el) el.scrollTop = el.scrollHeight
}

function focusTab() {
  // 有图先看图表，没有就跳到第一个有内容的标签
  if (blocks.charts.length) tab.value = 'chart'
  else if (blocks.tables.length) tab.value = 'table'
  else if (blocks.sqls.length) tab.value = 'sql'
  else tab.value = 'source'
}

async function submit(preset) {
  const q = (preset ?? input.value).trim()
  if (!q || loading.value) return

  messages.value.push({ role: 'user', text: q })
  input.value = ''
  loading.value = true
  await scrollBottom()

  try {
    const data = await askWorkflow(q)
    const parsed = parseAnswer(data.answer)

    blocks.charts = parsed.charts
    blocks.tables = parsed.tables
    blocks.sqls = parsed.sqls
    blocks.sources = parsed.sources

    const counts = []
    if (parsed.charts.length) counts.push(`图 ${parsed.charts.length}`)
    if (parsed.tables.length) counts.push(`表 ${parsed.tables.length}`)
    if (parsed.sqls.length) counts.push('SQL')
    if (parsed.sources.length) counts.push(`出处 ${parsed.sources.length}`)

    messages.value.push({
      role: 'assistant',
      text: parsed.text,
      meta: {
        ...data,
        hasBlocks: counts.length > 0,
        counts: counts.join(' · '),
      },
    })

    focusTab()
    healthy.value = true
  } catch (err) {
    const raw = err && err.message ? err.message : '未知错误'
    // Dify 400 多是工作流里某个节点报错（例如 SQL 查不到列），给一句人话
    const isWorkflowError = /Dify 4\d\d/.test(raw)
    messages.value.push({
      role: 'assistant',
      text: isWorkflowError
        ? '这个问题暂时没查到结果（可能是当前数据里没有相关字段）。换个问法试试，例如「按天的GMV趋势」「各品类销售占比」或「退款规则是什么」。'
        : `请求失败：${raw}。请确认 Dify 工作流与后端服务正常。`,
    })
    // Dify 4xx 是工作流节点报错，不代表连接断了；只有网络/鉴权失败才置为未连接
    if (!isWorkflowError) healthy.value = false
  } finally {
    loading.value = false
    await scrollBottom()
  }
}

onMounted(() => {
  // 纯 Dify 模式：有密钥就算就绪，首次请求失败会置为异常
  healthy.value = Boolean(DIFY_WEBAPP_URL)
})</script>
