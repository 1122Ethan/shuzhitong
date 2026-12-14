/**
 * 纯 Dify 客户端：前端直接调 Dify 的对话接口，不经过自研后端。
 *
 * 需要 Dify 侧开启 CORS（/opt/dify/docker/.env）：
 *   WEB_API_CORS_ALLOW_ORIGINS=*
 *
 * 换环境时只改下面三个常量。
 */

export const DIFY_BASE_URL = 'http://47.117.143.239:8080'

/** 数智通（chatflow）的 API 密钥：Dify → 数智通 → 访问 API → 创建密钥 */
export const DIFY_APP_KEY = 'app-ejRrrQxdv0iza8Aqkfg49Wsk'

/** Web App 嵌入地址：Dify → 数智通 → 访问入口 → Web 应用 的「访问 URL」 */
export const DIFY_WEBAPP_URL = 'http://47.117.143.239:8080/chat/EkxnJXNcArHkkR5H'

/**
 * 问一句，返回 { answer, conversation_id, message_id, latency_ms }
 *
 * answer 是 Dify 工作流「直接回复」节点的原始文本，可能包含：
 *   ```echarts / ```sql / ```table / ```sources 四种代码块
 * 由前端 parseAnswer 拆成右侧四个标签。
 */
export async function askWorkflow(question, user = 'web-user') {
  const resp = await fetch(`${DIFY_BASE_URL}/v1/chat-messages`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${DIFY_APP_KEY}`,
    },
    body: JSON.stringify({
      inputs: {},
      query: question,
      response_mode: 'blocking',
      user,
    }),
  })

  if (!resp.ok) {
    const text = await resp.text().catch(() => '')
    throw new Error(`Dify ${resp.status}${text ? '：' + text.slice(0, 120) : ''}`)
  }

  const json = await resp.json()
  const latency = ((json.metadata || {}).latency || 0) * 1000

  return {
    answer: json.answer || '',
    conversation_id: json.conversation_id || '',
    message_id: json.message_id || '',
    latency_ms: Math.round(latency),
  }
}
