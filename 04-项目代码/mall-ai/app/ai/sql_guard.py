"""SQL 守卫：只读、单条、表白名单、强制 LIMIT。

为什么用 sqlglot 而不是正则：
- 正则挡不住 `SELECT 1; DROP TABLE orders`、注释绕过、子查询里藏写操作；
- AST 能判断语句类型、涉及哪些表、有没有 LIMIT。
"""
from typing import Tuple

import sqlglot
from sqlglot import exp

# 允许 AI 查询的表（不含 ai_trace / audit_log 这类运维表）
ALLOWED_TABLES = {
    "orders", "order_item", "payment", "refund",
    "product", "sku", "category", "brand", "inventory", "review",
    "user", "user_address", "cart_item", "behavior_log",
    "dw_order_daily", "dw_sku_sales",
}

BLOCKED_SCHEMAS = {"information_schema", "mysql", "performance_schema", "sys"}

MAX_ROWS = 500


def check(sql: str, max_rows: int = MAX_ROWS) -> Tuple[bool, str]:
    """返回 (是否通过, 通过时是补好 LIMIT 的 SQL / 拒绝时是原因码)。"""
    sql = (sql or "").strip().strip("`").strip()
    if sql.startswith("```"):
        sql = sql.strip("`")
        if sql.lower().startswith("sql"):
            sql = sql[3:]
        sql = sql.strip()
    sql = sql.rstrip(";").strip()

    if not sql:
        return False, "reject_parse"

    try:
        statements = sqlglot.parse(sql, dialect="mysql")
    except Exception:
        return False, "reject_parse"

    if len(statements) != 1 or statements[0] is None:
        return False, "reject_multi"

    stmt = statements[0]

    if not isinstance(stmt, (exp.Select, exp.Union)):
        return False, "reject_write"

    for table in stmt.find_all(exp.Table):
        db = (table.db or "").lower()
        name = (table.name or "").lower()
        if db in BLOCKED_SCHEMAS:
            return False, "reject_system"
        if name and name not in ALLOWED_TABLES:
            return False, "reject_table"

    # 强制 LIMIT：没有则补，有但超过上限则改小
    limit_val = None
    limit_node = stmt.args.get("limit")
    if limit_node is not None:
        try:
            if isinstance(limit_node.expression, exp.Literal):
                limit_val = int(limit_node.expression.this)
        except Exception:
            limit_val = None

    if limit_val is None or limit_val > max_rows:
        stmt = stmt.limit(max_rows)

    return True, stmt.sql(dialect="mysql")
