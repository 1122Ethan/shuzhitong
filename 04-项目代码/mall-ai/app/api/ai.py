"""AI 统一入口：/api/v1/ai/ask

编排层（对齐课程流程图）：
    用户输入 → 意图识别 → 三分支
                          ├ data_query → NL2SQL → 图表
                          ├ rag        → 知识库检索（Dify，降级本地）→ 带出处回答
                          └ qa         → 直接回答
    另外：太短/太模糊 → clarify

对外契约不变（answer/sql/columns/rows/chart/sources），前端无需改动。
"""
import re
import time
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from app.ai import kb, nl2sql
from app.ai.chart import build_chart
from app.ai.explain import explain
from app.ai.llm import LLMError, chat
from app.db.session import engine

router = APIRouter(tags=["ai"])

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
