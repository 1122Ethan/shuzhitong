<template>
  <div class="sql-wrap">
    <div v-if="!sql" class="placeholder">
      这条回答没有生成 SQL（规则问答、闲聊或查询失败）
    </div>

    <template v-else>
      <div class="sql-head">
        <span class="badge">SELECT</span>
        <span class="hint">重试 {{ attempts || 1 }} 次 · trace {{ traceId || '—' }}</span>
        <button class="copy" @click="copy">{{ copied ? '已复制' : '复制 SQL' }}</button>
      </div>
      <pre class="code">{{ sql }}</pre>
      <p class="note">
        这段 SQL 由大模型生成，经过守卫校验（单条 SELECT / 表白名单 / 强制 LIMIT）后才执行。
      </p>
    </template>
  </div>
</template>

<script setup>
import { ref } from 'vue'

const props = defineProps({
  sql: { type: String, default: '' },
  attempts: { type: Number, default: 0 },
  traceId: { type: String, default: '' },
})

const copied = ref(false)

async function copy() {
  try {
    await navigator.clipboard.writeText(props.sql)
    copied.value = true
    setTimeout(() => (copied.value = false), 1500)
  } catch {
    copied.value = false
  }
}
</script>

<style scoped>
.sql-wrap {
  height: 100%;
}
.sql-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.badge {
  background: #1f6feb;
  color: #fff;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
}
.hint {
  color: #8b949e;
  font-size: 12px;
  flex: 1;
}
.copy {
  background: transparent;
  border: 1px solid #30363d;
  color: #c9d1d9;
  border-radius: 6px;
  padding: 4px 10px;
  font-size: 12px;
  cursor: pointer;
}
.copy:hover {
  border-color: #58a6ff;
  color: #58a6ff;
}
.code {
  background: #0d1117;
  border: 1px solid #21262d;
  border-radius: 8px;
  padding: 14px;
  color: #a5d6ff;
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 400px;
  overflow: auto;
}
.note {
  color: #8b949e;
  font-size: 12px;
  margin-top: 10px;
}
</style>
