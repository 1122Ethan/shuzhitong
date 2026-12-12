/** 后端接口封装。生产环境由 nginx 把 /api 反代到 FastAPI。 */

async function post(path, body) {
  const resp = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
  const json = await resp.json()
  if (json.code !== 0) throw new Error(json.message || '接口返回异常')
  return json.data
}

async function get(path) {
  const resp = await fetch(path)
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
  const json = await resp.json()
  return json.data ?? json
}

/** 问一句，返回 {route, answer, sql, columns, rows, chart, attempts, latency_ms, trace_id} */
export function ask(question) {
  return post('/api/v1/ai/ask', { question })
}

/** 顶部指标卡 */
export function overview() {
  return get('/api/v1/analysis/overview')
}
