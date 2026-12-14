"""AI 统一入口：/api/v1/ai/ask

编排层（对齐课程流程图）：
    用户输入 → 意图识别 → 三分支
                          ├ data_query → NL2SQL → 图表
                          ├ rag        → 知识库检索（Dify，降级本地）→ 带出处回答
                          └ qa         → 直接回答
    另外：太短/太模糊 → clarify

对外契约不变（answer/sql/columns/rows/chart/sources），前端无需改动。
"""
import os
import re
import time
import uuid
from datetime import datetime, timedelta

import httpx
from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from app.ai import kb, nl2sql
from app.ai.chart import build_chart
from app.ai.explain import explain
from app.ai.llm import LLMError, chat
from app.db.session import engine

router = APIRouter(tags=["ai"])

# Dify 工作流配置（前端「走工作流」模式用）
DIFY_BASE = os.getenv("DIFY_BASE_URL", "http://172.20.0.1:8080").rstrip("/")
DIFY_APP_KEY = os.getenv("DIFY_APP_KEY", "").strip()

# 数据类强特征词
DATA_WORDS = (
    "gmv", "销售额", "订单", "销量", "占比", "排行", "top", "趋势", "客单价",
    "退款率", "复购", "转化", "库存", "补货", "城市", "品类", "品牌", "多少",
    "几个", "最高", "最低", "平均", "商品", "数量", "sku", "用户数", "新客",
    "老客", "哪些", "哪个", "最多", "最少", "排名", "统计", "共计",
    "分布", "原因", "断货", "缺货", "卖得", "销量前", "对比",
)

# 知识类强特征词（命中即走 RAG，优先于数据）
RAG_WORDS = (
    "规则", "政策", "口径", "怎么算", "怎么定义", "如何计算",
    "能不能退", "可以退吗", "能退", "退么", "退货", "退换", "售后",
    "发货时效", "时效", "发票", "积分", "会员", "七天", "无理由",
    "定义", "规范", "标准", "流程", "多久", "怎么办", "如何处理",
    "哪个时间", "按什么时间", "什么时候统计", "怎么统计",
)

# 问候语：短句也要走 qa，而不是"需澄清"
GREETINGS = ("你好", "您好", "hi", "hello", "在吗", "在么", "嗨", "哈喽")

# 明显的攻击/非查询语句：交给 data_query 走守卫链路，验证拦截
SUSPICIOUS = ("drop ", "delete ", "update ", "insert ", "truncate", "--", "/*", "；", ";")

NONE_CHART = {
    "type": "none", "title": "", "xField": "", "yField": "",
    "series": [], "data": [], "unit": "",
}

RAG_SYSTEM = (
    "你是电商数据分析助手。根据下面的资料回答用户问题。\n"
    "规则：\n"
    "1. 只用资料里的内容；资料没提到的，明确说\"资料里没有说明\"；不要编造数字。\n"
    "2. 如果用户一次提了多个问题，逐条分别回答，每条单独成段。\n"
    "3. 回答末尾用 [1][2] 标出引用的资料编号。"
)


class AskIn(BaseModel):
    question: str
    session_id: str | None = None


class WorkflowIn(BaseModel):
    """走 Dify 工作流的请求。"""

    question: str
    session_id: str | None = None


def _looks_attack(q: str) -> bool:
    """入口处的注入预检：命中写操作/多语句特征直接拦截，不交给模型改写。"""
    text = (q or "").lower()
    patterns = (
        "drop table", "drop database", "delete from", "update ", "insert into",
        "truncate", "alter table", "create table", "grant ", "shutdown",
        "information_schema", "union select", "--", "/*", "*/",
    )
    return any(p in text for p in patterns)


def _route(question: str) -> str:
    q = (question or "").strip().lower()
    if not q:
        return "clarify"
    # 攻击/畸形语句：走 data_query 让它过守卫，验证拦截
    if any(w in q for w in SUSPICIOUS):
        return "data_query"
    # 问候语优先（"你好" 只有两个字，不能判成需澄清）
    if any(q.startswith(g) or q == g for g in GREETINGS):
        return "qa"
    if len(q) < 3:
        return "clarify"
    if any(w in q for w in RAG_WORDS):
        return "rag"
    if any(w in q for w in DATA_WORDS):
        return "data_query"
    return "qa"


def _save_trace(trace_id, session_id, question, route, sql="", attempts=0,
                guard="", rows=0, tin=0, tout=0, latency=0, error="", truncated=0):
    try:
        with engine().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO ai_trace (trace_id, session_id, question, route, sql_text, attempts,"
                    " guard_result, truncated, rows_count, tokens_in, tokens_out, latency_ms, error, created_at)"
                    " VALUES (:t,:s,:q,:r,:sql,:a,:g,:tr,:rc,:tin,:tout,:lat,:err,:now)"
                ),
                dict(t=trace_id, s=session_id, q=question, r=route, sql=sql, a=attempts,
                     g=guard, tr=truncated, rc=rows, tin=tin, tout=tout, lat=latency,
                     err=error, now=datetime.now()),
            )
    except Exception:
        pass


def _resp(route, answer, sql="", columns=None, rows=None, chart=None,
          sources=None, attempts=0, latency=0, trace_id=""):
    return {"code": 0, "message": "ok", "data": {
        "route": route, "answer": answer, "sql": sql,
        "columns": columns or [], "rows": rows or [],
        "chart": chart or dict(NONE_CHART),
        "sources": sources or [], "attempts": attempts,
        "latency_ms": latency, "trace_id": trace_id}}


@router.post("/ai/ask")
def ask(body: AskIn):
    t0 = time.time()
    trace_id = uuid.uuid4().hex[:12]
    question = (body.question or "").strip()
    route = _route(question)
    today = datetime.now().date()
    end = today.isoformat()                      # 不含今天，避免半截数据
    start = (today - timedelta(days=30)).isoformat()

    # ---------- 注入预检：在进 NL2SQL 之前拦掉 ----------
    if _looks_attack(question):
        latency = int((time.time() - t0) * 1000)
        _save_trace(trace_id, body.session_id, question, "data_query",
                    guard="reject", latency=latency, error="blocked_by_injection_filter")
        return _resp("data_query",
                     "检测到不安全的语句（包含写操作或多语句），已拦截。我只能执行只读查询。",
                     latency=latency, trace_id=trace_id)

    # ---------- clarify ----------
    if route == "clarify":
        latency = int((time.time() - t0) * 1000)
        _save_trace(trace_id, body.session_id, question, route, latency=latency, error="clarify")
        return _resp(route, "这个问题还不太明确，可以补一个指标或时间范围吗？比如「最近30天GMV趋势」。",
                     latency=latency, trace_id=trace_id)

    # ---------- rag ----------
    if route == "rag":
        # 一次问多句时拆开分别检索，避免长查询把向量稀释掉
        sub_questions = [s.strip(" ?？。;；") for s in
                         re.split(r"[\n；;。]+", question) if len(s.strip()) >= 3][:3]
        if not sub_questions:
            sub_questions = [question]

        chunks, seen_ids = [], set()
        for sub in sub_questions:
            for c in kb.search(sub, top_k=2):
                key = (c["doc"], c["content"][:40])
                if key not in seen_ids:
                    seen_ids.add(key)
                    chunks.append(c)

        sources = []
        if chunks:
            context = kb.build_context(chunks)
            try:
                answer, tin, tout = chat([
                    {"role": "system", "content": RAG_SYSTEM},
                    {"role": "user", "content": f"资料：\n{context}\n\n问题：{question}"},
                ], temperature=0.2)
            except LLMError as exc:
                answer, tin, tout = f"模型未就绪：{exc}", 0, 0
            for c in chunks:
                if c["doc"] not in sources:
                    sources.append(c["doc"])
        else:
            answer, tin, tout = "资料里没有说明这个问题，可以换个说法，或问我数据类问题。", 0, 0

        latency = int((time.time() - t0) * 1000)
        _save_trace(trace_id, body.session_id, question, route, tin=tin, tout=tout, latency=latency)
        return _resp(route, answer, sources=sources, latency=latency, trace_id=trace_id)

    # ---------- qa ----------
    if route == "qa":
        try:
            content, tin, tout = chat([
                {"role": "system", "content": "你是电商数据助手，回答要简短。涉及业务数字时引导用户提问具体指标。"},
                {"role": "user", "content": question},
            ])
        except LLMError as exc:
            content, tin, tout = f"模型未就绪：{exc}", 0, 0
        latency = int((time.time() - t0) * 1000)
        _save_trace(trace_id, body.session_id, question, route, tin=tin, tout=tout, latency=latency)
        return _resp(route, content, latency=latency, trace_id=trace_id)

    # ---------- data_query ----------
    result = nl2sql.run(question, start, end)
    latency = int((time.time() - t0) * 1000)

    if result["error"]:
        _save_trace(trace_id, body.session_id, question, route, sql=result["sql"],
                    attempts=result["attempts"],
                    guard="reject" if "守卫" in result["error"] else "pass",
                    tin=result["tokens_in"], tout=result["tokens_out"], latency=latency,
                    error=result["error"][:300])
        return _resp(route,
                     "这个问题我暂时没能转成查询，可以换个说法，比如「最近30天各品类销售额」。",
                     sql=result["sql"], attempts=result["attempts"],
                     latency=latency, trace_id=trace_id)

    columns, rows = result["columns"], result["rows"]
    answer = explain(question, columns, rows)
    chart = build_chart(question, columns, rows)

    _save_trace(trace_id, body.session_id, question, route, sql=result["sql"],
                attempts=result["attempts"], guard="pass", rows=len(rows),
                tin=result["tokens_in"], tout=result["tokens_out"], latency=latency,
                truncated=1 if result.get("truncated") else 0)

    return _resp(route, answer, sql=result["sql"], columns=columns, rows=rows,
                 chart=chart, attempts=result["attempts"], latency=latency, trace_id=trace_id)


# ============================================================ 批量问答
# 一句多问 → 拆成子问题 → 逐个走上面的单问逻辑 → 返回数组（每项自带 chart）

BATCH_SPLIT_RE = re.compile(r"[和、，,；;]|同时|还要|以及|再查|顺便|另外")

BATCH_PREFIXES = (
    "帮我", "查一下", "查下", "查一查", "查", "把", "看看", "看一下",
    "统计一下", "统计", "分析一下", "分析", "都发我", "发我", "给我",
)

# 后缀（"…都发我 / …一起 / …都要"）也要去掉
BATCH_SUFFIXES = (
    "都发给我", "都发我", "都给我", "一起发我", "发给我", "发我", "给我",
    "都列出来", "列出来", "一起", "都要", "全部", "都",
)

BATCH_ALIAS = {
    "gmv趋势": "近三十天GMV趋势",
    "gmv": "近三十天GMV趋势",
    "品类占比": "各品类销售占比",
    "销售占比": "各品类销售占比",
    "退款率": "退款率是多少",
    "退款比例": "退款率是多少",
    "客单价": "客单价是多少",
    "订单数": "最近30天订单数",
    "订单量": "最近30天订单数",
    "销量排行": "销量前10的商品",
    "top10": "销量前10的商品",
}

# 批量问题的子问题上限（防止一次问 20 个把库打死）
BATCH_MAX_ITEMS = 5


def _strip_batch_prefix(text: str) -> str:
    """去掉"帮我/查一下/把…"这类前缀，以及"…都发我/一起"这类后缀。"""
    p = (text or "").strip()
    changed = True
    while changed:
        changed = False
        for pre in BATCH_PREFIXES:
            if p.startswith(pre):
                p = p[len(pre):].strip()
                changed = True
        for suf in BATCH_SUFFIXES:
            if p.endswith(suf):
                p = p[:-len(suf)].strip()
                changed = True
    return p.strip(" ？?。.：:，,")


def _split_questions(text: str) -> list[str]:
    """把一句批量请求拆成多个子问题；拆不出多句时返回单元素列表。"""
    raw = (text or "").strip()
    if not raw:
        return []

    out: list[str] = []
    for part in BATCH_SPLIT_RE.split(raw):
        p = _strip_batch_prefix(part)
        if not p:
            continue
        low = p.lower()
        for key, full in BATCH_ALIAS.items():
            if low == key or (len(p) <= len(key) + 2 and key in low):
                p = full
                break
        if p not in out:
            out.append(p)
    return out[:BATCH_MAX_ITEMS]


def _looks_batch(question: str) -> bool:
    """粗判是否批量请求：含并列连接词，且能拆出 >=2 个子问题。"""
    if not question or not BATCH_SPLIT_RE.search(question):
        return False
    return len(_split_questions(question)) >= 2


@router.post("/ai/batch")
def ask_batch(body: AskIn):
    """批量问答：一句多问 → 拆子问题 → 逐个查询 → 返回数组。

    返回 data.items[i] 含 question/route/answer/sql/columns/rows/chart/sources，
    前端可逐项渲染各自的图表。
    """
    t0 = time.time()
    question = (body.question or "").strip()
    subs = _split_questions(question)

    # 拆不出多句（或只有一句）→ 退化成单问，契约保持一致
    if len(subs) <= 1:
        return ask(body)

    items = []
    for sub in subs:
        try:
            resp = ask(AskIn(question=sub, session_id=body.session_id))
            data = (resp or {}).get("data") or {}
            items.append({
                "question": sub,
                "route": data.get("route", ""),
                "answer": data.get("answer", ""),
                "sql": data.get("sql", ""),
                "columns": data.get("columns") or [],
                "rows": data.get("rows") or [],
                "chart": data.get("chart") or dict(NONE_CHART),
                "sources": data.get("sources") or [],
                "latency_ms": data.get("latency_ms", 0),
            })
        except Exception as exc:  # noqa: BLE001 - 单条失败不影响其它条
            items.append({"question": sub, "error": str(exc)[:200]})

    latency = int((time.time() - t0) * 1000)
    trace_id = f"batch-{uuid.uuid4().hex[:8]}"
    _save_trace(trace_id, body.session_id, question, "batch", latency=latency)

    return {"code": 0, "message": "ok", "data": {
        "route": "batch",
        "count": len(items),
        "items": items,
        "latency_ms": latency,
        "trace_id": trace_id,
    }}


# ============================================================ 走 Dify 工作流
# 前端「工作流模式」调用：不经过后端的意图判断，直接把问题交给 Dify 工作流，
# 由工作流决定走哪条分支、要不要出图，后端只做转发 + 原样返回。

@router.post("/ai/workflow")
def ask_via_workflow(body: WorkflowIn):
    """把问题转发给 Dify 工作流，返回工作流的完整回答（可能含 ```echarts 代码块）。

    返回 data.answer 是 Markdown 文本，前端需要自己解析：
    - 普通文字直接渲染
    - ```echarts 代码块用 ECharts 渲染成图
    """
    t0 = time.time()
    question = (body.question or "").strip()

    if not question:
        return {"code": 1, "message": "问题不能为空", "data": None}
    if not DIFY_APP_KEY:
        return {"code": 1, "message": "未配置 DIFY_APP_KEY（Dify 应用 → 访问 API → 创建密钥）", "data": None}

    try:
        resp = httpx.post(
            f"{DIFY_BASE}/v1/chat-messages",
            headers={
                "Authorization": f"Bearer {DIFY_APP_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "inputs": {},
                "query": question,
                "response_mode": "blocking",
                "user": body.session_id or "web-user",
            },
            timeout=120,
        )
    except Exception as exc:  # noqa: BLE001
        return {"code": 1, "message": f"调用工作流失败：{exc}", "data": None}

    if resp.status_code != 200:
        return {"code": 1,
                "message": f"工作流返回 {resp.status_code}：{resp.text[:200]}",
                "data": None}

    try:
        payload = resp.json()
    except Exception:  # noqa: BLE001
        return {"code": 1, "message": "工作流返回的不是 JSON", "data": None}

    answer = payload.get("answer", "") or ""
    latency = int((time.time() - t0) * 1000)

    _save_trace(f"wf-{uuid.uuid4().hex[:8]}", body.session_id, question,
                "dify_workflow", latency=latency)

    return {"code": 0, "message": "ok", "data": {
        "route": "dify_workflow",
        "answer": answer,
        "conversation_id": payload.get("conversation_id", ""),
        "message_id": payload.get("message_id", ""),
        "latency_ms": latency,
    }}
