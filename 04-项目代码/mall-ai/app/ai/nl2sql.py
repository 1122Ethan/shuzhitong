"""NL2SQL：schema 召回 → 生成 → 守卫 → 执行 → 报错回灌重试。

设计要点：
1. schema 从 db/01_schema.sql 解析（不调用 Dify，避免循环依赖）；
2. 只把召回到的 3 张表塞进提示词（token 从 ~4000 降到 ~800）；
3. 生成的 SQL 必须过 sql_guard；执行失败把 MySQL 报错回灌重写。
"""
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text

from app.ai.llm import LLMError, chat
from app.ai.sql_guard import check
from app.db.session import ro_engine

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "db" / "01_schema.sql"

MAX_ATTEMPTS = 2
MAX_ROWS = 500

# 关键词 → 表 的粗粒度映射（本地召回，不依赖向量库）
SYNONYMS = {
    "orders": ["订单", "单量", "销售额", "gmv", "成交", "客单价", "退款率", "支付",
               "华东", "华北", "华中", "华南", "西南", "西北", "东北", "中南",
               "大区", "region", "省份", "省", "渠道", "城市"],
    "order_item": ["销量", "件数", "商品", "品类", "品牌", "明细", "小计"],
    "refund": ["退款", "退货", "售后", "退款原因"],
    "payment": ["支付", "流水", "渠道"],
    "product": ["商品", "产品", "在架", "上下架"],
    "sku": ["规格", "单价", "价格"],
    "category": ["类目", "品类", "一级"],
    "brand": ["品牌"],
    "user": ["用户", "会员", "新客", "老客", "复购", "年龄", "年龄段", "性别", "男女", "人群"],
    "user_address": ["城市", "地区", "收货", "地址"],
    "behavior_log": ["曝光", "点击", "加购", "转化", "漏斗", "访问"],
    "review": ["评价", "评分", "口碑"],
    "inventory": ["库存", "补货", "缺货", "断货"],
    "dw_order_daily": ["每天", "每日", "日趋势", "日粒度"],
    "dw_sku_sales": ["销量排行", "sku 排行"],
}

FEW_SHOT = """示例1（时间序列）：
问：最近30天每天GMV
答：SELECT DATE(o.paid_at) AS 日期, SUM(oi.amount) AS GMV
    FROM orders o JOIN order_item oi ON oi.order_id = o.id
    WHERE o.status IN (1,2,3,4) AND o.paid_at >= '{start}' AND o.paid_at < '{end}'
    GROUP BY DATE(o.paid_at) ORDER BY 日期 LIMIT 500

示例2（排行）：
问：销量前10的商品
答：SELECT oi.product_id AS 商品ID, SUM(oi.quantity) AS 销量
    FROM orders o JOIN order_item oi ON oi.order_id = o.id
    WHERE o.status IN (1,2,3,4) AND o.paid_at >= '{start}' AND o.paid_at < '{end}'
    GROUP BY oi.product_id ORDER BY 销量 DESC LIMIT 10

示例3（占比）：
问：各品类销售占比
答：SELECT c.name AS 品类, SUM(oi.amount) AS 销售额
    FROM orders o JOIN order_item oi ON oi.order_id = o.id
    JOIN category c ON c.id = oi.category_id
    WHERE o.status IN (1,2,3,4) AND o.paid_at >= '{start}' AND o.paid_at < '{end}'
    GROUP BY c.name ORDER BY 销售额 DESC LIMIT 500
"""

SYSTEM_TMPL = """你是 MySQL 8 数据分析专家，根据问题生成一条可直接执行的 SELECT。

硬规则：
1. 只输出 SQL，不要解释、不要 markdown 围栏。
2. 只能查这些表：{tables}
3. 只允许单条 SELECT；禁止 INSERT/UPDATE/DELETE/DDL/多语句。
4. 必须带 LIMIT（不超过 500）；禁止 SELECT *；每列用中文别名。
5. 时间条件必须直接写成具体日期字符串（下面会给出），禁止使用占位符、禁止用 STR_TO_DATE。
6. 指标口径必须与下面定义一致，不要自创。
7. 排行/分组类问题，优先输出名称列（product.title / brand.name / category.name / user.city），
   需要时 JOIN 对应表；不要只输出 id，否则前端图表无法读懂。

指标定义：
- GMV = SUM(order_item.amount)，orders.status IN (1,2,3,4)，按 orders.paid_at 归日
- 支付订单数 = COUNT(DISTINCT orders.id)，同上状态
- 客单价 = GMV / 支付订单数
- 退款额 = SUM(refund.amount)，refund.status = 3，按 refund.refunded_at 归日
- 退款率 = 退款额 / GMV

表结构：
{schema}
"""

_cache_schema: dict | None = None


def load_schema() -> dict:
    """解析 01_schema.sql，得到 {表名: {comment, columns:[(列, 类型, 注释)]}}。"""
    global _cache_schema
    if _cache_schema is not None:
        return _cache_schema

    if not SCHEMA_PATH.exists():
        _cache_schema = {}
        return _cache_schema

    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    tables: dict = {}

    for m in re.finditer(
        r"CREATE TABLE\s+`(\w+)`\s*\((.*?)\n\)\s*ENGINE[^;]*?(?:COMMENT='([^']*)')?;",
        sql,
        re.S,
    ):
        name, body, comment = m.group(1), m.group(2), m.group(3) or ""
        cols = []
        for line in body.splitlines():
            cm = re.match(r"\s{2}(\w+)\s+([\w(),]+)(.*)$", line)
            if not cm:
                continue
            col, ctype, rest = cm.group(1), cm.group(2), cm.group(3)
            if col.upper() in ("PRIMARY", "UNIQUE", "KEY", "INDEX", "CONSTRAINT"):
                continue
            cmt = re.search(r"COMMENT\s+'([^']*)'", rest)
            cols.append((col, ctype, cmt.group(1) if cmt else ""))
        if cols:
            tables[name] = {"comment": comment, "columns": cols}

    _cache_schema = tables
    return tables


def recall(question: str, k: int = 3) -> list[str]:
    """本地关键词召回，返回最相关的表（保证 orders/order_item 优先）。"""
    schema = load_schema()
    q = question.lower()

    scores: dict[str, int] = {}
    for name, meta in schema.items():
        score = 0
        if name.lower() in q:
            score += 5
        for kw in SYNONYMS.get(name, []):
            if kw.lower() in q:
                score += 3
        if meta["comment"] and meta["comment"].lower() in q:
            score += 2
        for col, _t, cmt in meta["columns"]:
            if col.lower() in q:
                score += 2
            if cmt and cmt[:4] and cmt[:4] in q:
                score += 1
        scores[name] = score

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    picked = [n for n, s in ranked if s > 0][:k]
    if not picked:
        picked = ["orders", "order_item", "user"][:k]

    # 金额/销量/品类类问题必须带 order_item（GMV 在明细表，不在 orders）
    amount_words = ("gmv", "销售额", "金额", "客单价", "销量", "品类", "品牌", "退款率")
    if "order_item" in schema and any(w in q for w in amount_words) and "order_item" not in picked:
        picked = (picked[: k - 1] + ["order_item"]) if len(picked) >= k else picked + ["order_item"]
    return picked


def schema_text(tables: list[str]) -> str:
    schema = load_schema()
    blocks = []
    for name in tables:
        meta = schema.get(name)
        if not meta:
            continue
        lines = [f"表 {name}（{meta['comment']}）："]
        for col, ctype, cmt in meta["columns"]:
            lines.append(f"  {col} {ctype}" + (f"  -- {cmt}" if cmt else ""))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _strip_fence(s: str) -> str:
    s = (s or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    return s.strip().rstrip(";").strip()


def generate(question: str, schema: str, start: str, end: str, feedback: str = "") -> tuple[str, int, int]:
    system = SYSTEM_TMPL.format(tables=" ".join(recall(question)), schema=schema)
    user = (
        FEW_SHOT.format(start=start, end=end)
        + f"\n本次时间范围：paid_at >= '{start}' AND paid_at < '{end}'（直接用这两个日期，不要占位符）"
        + f"\n问：{question}\n答："
    )
    if feedback:
        user += f"\n\n上一次生成的 SQL 执行失败，错误信息：\n{feedback}\n请修正后重新输出一条 SQL。"

    content, tin, tout = chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.0,
    )
    sql = _strip_fence(content)
    sql = sql.replace("{{start_date}}", f"'{start}'").replace("{{end_date}}", f"'{end}'")
    return sql, tin, tout


def _json_safe(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat()
    return v


def execute(sql: str) -> tuple[list[str], list[list], bool]:
    with ro_engine().connect() as conn:
        conn.execute(text("SET SESSION MAX_EXECUTION_TIME=5000"))
        result = conn.execute(text(sql))
        columns = list(result.keys())
        rows = result.fetchmany(MAX_ROWS + 1)

    truncated = len(rows) > MAX_ROWS
    rows = [[_json_safe(v) for v in r] for r in rows[:MAX_ROWS]]
    return columns, rows, truncated


def run(question: str, start: str, end: str) -> dict:
    """完整流水线，返回 {sql, columns, rows, attempts, error, tokens_in, tokens_out}。"""
    tables = recall(question)
    schema = schema_text(tables)

    feedback = ""
    sql = ""
    attempts = 0
    tokens_in = tokens_out = 0

    for attempt in range(1, MAX_ATTEMPTS + 1):
        attempts = attempt
        try:
            sql, tin, tout = generate(question, schema, start, end, feedback)
            tokens_in += tin
            tokens_out += tout
        except LLMError as exc:
            return {"sql": "", "columns": [], "rows": [], "attempts": attempt,
                    "error": str(exc), "tokens_in": tokens_in, "tokens_out": tokens_out}

        ok, checked = check(sql)
        if not ok:
            feedback = f"守卫拒绝：{checked}（只允许单条 SELECT，表必须在白名单）"
            sql = ""
            continue

        # 兜底：模型偶尔仍会输出占位符或 STR_TO_DATE，直接判定失败并回灌
        if "start_date" in checked or "end_date" in checked:
            feedback = "SQL 里还有 {{start_date}} 之类占位符，请直接写具体日期字符串"
            sql = ""
            continue

        try:
            columns, rows, truncated = execute(checked)
            return {"sql": checked, "columns": columns, "rows": rows, "attempts": attempt,
                    "error": "", "truncated": truncated,
                    "tokens_in": tokens_in, "tokens_out": tokens_out}
        except Exception as exc:  # 数据库报错，回灌给模型重写
            feedback = str(exc)[:300]
            sql = checked

    return {"sql": sql, "columns": [], "rows": [], "attempts": attempts,
            "error": feedback or "生成失败", "tokens_in": tokens_in, "tokens_out": tokens_out}
