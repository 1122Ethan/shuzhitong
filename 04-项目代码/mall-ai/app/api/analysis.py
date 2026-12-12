"""分析接口：固定口径的聚合查询，同时也是 NL2SQL 的「标准答案库」。"""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Query
from sqlalchemy import text

from app.db.session import ro_engine

router = APIRouter(prefix="/analysis", tags=["analysis"])

# 维度 → SQL 列（白名单，禁止直接拼用户输入）
DIM_SQL = {
    "product": "oi.product_id",
    "category": "c.name",
    "brand": "b.name",
    "city": "o.city",
}
DIM_JOIN = {
    "product": "",
    "category": " JOIN category c ON c.id = oi.category_id ",
    "brand": " JOIN brand b ON b.id = oi.brand_id ",
    "city": "",
}
METRIC_SQL = {
    "gmv": "SUM(oi.amount)",
    "qty": "SUM(oi.quantity)",
}


def _range(start: str | None, end: str | None) -> tuple[str, str]:
    today = date.today()
    e = end or today.isoformat()          # 不含今天，避免半截数据
    s = start or (today - timedelta(days=30)).isoformat()
    return s, e


def _rows(sql: str, **params) -> list[dict]:
    with ro_engine().connect() as conn:
        result = conn.execute(text(sql), params)
        cols = list(result.keys())
        return [dict(zip(cols, r)) for r in result.fetchall()]


HV = "o.status IN (1,2,3,4)"


@router.get("/overview")
def overview(start_date: str | None = None, end_date: str | None = None):
    s, e = _range(start_date, end_date)
    data = _rows(
        f"""SELECT
              (SELECT COALESCE(SUM(oi.amount),0) FROM orders o JOIN order_item oi ON oi.order_id=o.id
                WHERE {HV} AND o.paid_at >= :s AND o.paid_at < :e) AS gmv,
              (SELECT COUNT(DISTINCT o.id) FROM orders o
                WHERE {HV} AND o.paid_at >= :s AND o.paid_at < :e) AS order_cnt,
              (SELECT COUNT(DISTINCT o.user_id) FROM orders o
                WHERE {HV} AND o.paid_at >= :s AND o.paid_at < :e) AS pay_user_cnt,
              (SELECT COALESCE(SUM(r.amount),0) FROM refund r
                WHERE r.status = 3 AND r.refunded_at >= :s AND r.refunded_at < :e) AS refund_amt""",
        s=s, e=e,
    )[0]

    gmv = float(data["gmv"] or 0)
    order_cnt = int(data["order_cnt"] or 0)
    refund_amt = float(data["refund_amt"] or 0)

    return {
        "start_date": s, "end_date": e,
        "gmv": round(gmv, 2),
        "order_cnt": order_cnt,
        "aov": round(gmv / order_cnt, 2) if order_cnt else 0,
        "refund_amt": round(refund_amt, 2),
        "refund_rate": round(refund_amt / gmv, 4) if gmv else 0,
        "pay_user_cnt": int(data["pay_user_cnt"] or 0),
    }


@router.get("/trend")
def trend(metric: str = "gmv", granularity: str = "day",
          start_date: str | None = None, end_date: str | None = None):
    s, e = _range(start_date, end_date)
    fmt = {"day": "%Y-%m-%d", "week": "%x-W%v", "month": "%Y-%m"}.get(granularity, "%Y-%m-%d")

    if metric in ("gmv", "orders"):
        value = "SUM(oi.amount)" if metric == "gmv" else "COUNT(DISTINCT o.id)"
        sql = f"""SELECT DATE_FORMAT(o.paid_at, '{fmt}') AS period, {value} AS value
                  FROM orders o JOIN order_item oi ON oi.order_id = o.id
                  WHERE {HV} AND o.paid_at >= :s AND o.paid_at < :e
                  GROUP BY period ORDER BY period"""
    elif metric == "refund":
        sql = f"""SELECT DATE_FORMAT(r.refunded_at, '{fmt}') AS period, SUM(r.amount) AS value
                  FROM refund r
                  WHERE r.status = 3 AND r.refunded_at >= :s AND r.refunded_at < :e
                  GROUP BY period ORDER BY period"""
    else:
        return {"error": f"不支持的指标：{metric}"}

    return {"metric": metric, "granularity": granularity, "points": _rows(sql, s=s, e=e)}


@router.get("/rank")
def rank(dim: str = "product", metric: str = "gmv", top_n: int = 10,
         start_date: str | None = None, end_date: str | None = None):
    if dim not in DIM_SQL or metric not in METRIC_SQL:
        return {"error": "不支持的维度或指标"}
    s, e = _range(start_date, end_date)
    sql = f"""SELECT {DIM_SQL[dim]} AS name, {METRIC_SQL[metric]} AS value
              FROM orders o JOIN order_item oi ON oi.order_id = o.id {DIM_JOIN[dim]}
              WHERE {HV} AND o.paid_at >= :s AND o.paid_at < :e
              GROUP BY name ORDER BY value DESC LIMIT :n"""
    return {"dim": dim, "metric": metric, "items": _rows(sql, s=s, e=e, n=int(top_n))}


@router.get("/distribution")
def distribution(dim: str = "category", metric: str = "gmv",
                 start_date: str | None = None, end_date: str | None = None):
    if dim not in DIM_SQL or metric not in METRIC_SQL:
        return {"error": "不支持的维度或指标"}
    s, e = _range(start_date, end_date)
    sql = f"""SELECT {DIM_SQL[dim]} AS name, {METRIC_SQL[metric]} AS value
              FROM orders o JOIN order_item oi ON oi.order_id = o.id {DIM_JOIN[dim]}
              WHERE {HV} AND o.paid_at >= :s AND o.paid_at < :e
              GROUP BY name ORDER BY value DESC LIMIT 200"""
    items = _rows(sql, s=s, e=e)
    total = sum(float(i["value"] or 0) for i in items) or 1
    for i in items:
        i["ratio"] = round(float(i["value"] or 0) / total, 4)
    return {"dim": dim, "items": items}


@router.get("/funnel")
def funnel(start_date: str | None = None, end_date: str | None = None):
    s, e = _range(start_date, end_date)
    sql = """SELECT event_type AS stage, COUNT(DISTINCT user_id) AS users
             FROM behavior_log
             WHERE created_at >= :s AND created_at < :e
             GROUP BY event_type"""
    rows = _rows(sql, s=s, e=e)
    order = {"expose": 1, "click": 2, "cart": 3, "order": 4}
    rows.sort(key=lambda r: order.get(r["stage"], 9))
    base = next((r["users"] for r in rows if r["stage"] == "expose"), None) or rows[0]["users"] if rows else 0
    for r in rows:
        r["rate"] = round(r["users"] / base, 4) if base else 0
    return {"stages": rows}


@router.get("/retention")
def retention(start_date: str | None = None, end_date: str | None = None):
    s, e = _range(start_date, end_date)
    sql = f"""SELECT
                COUNT(DISTINCT o.user_id) AS users,
                COUNT(DISTINCT CASE WHEN t.cnt >= 2 THEN o.user_id END) AS repeat_users
              FROM orders o
              JOIN (SELECT user_id, COUNT(*) AS cnt FROM orders
                    WHERE {HV} GROUP BY user_id) t ON t.user_id = o.user_id
              WHERE {HV} AND o.paid_at >= :s AND o.paid_at < :e"""
    row = _rows(sql, s=s, e=e)[0]
    users = int(row["users"] or 0)
    repeat_users = int(row["repeat_users"] or 0)

    new_sql = """SELECT COUNT(DISTINCT o.user_id) AS new_users
                 FROM orders o JOIN user u ON u.id = o.user_id
                 WHERE o.status IN (1,2,3,4) AND o.paid_at >= :s AND o.paid_at < :e
                   AND u.first_order_at >= :s AND u.first_order_at < :e"""
    new_users = int(_rows(new_sql, s=s, e=e)[0]["new_users"] or 0)

    return {
        "users": users,
        "repurchase_rate": round(repeat_users / users, 4) if users else 0,
        "new_users": new_users,
        "new_ratio": round(new_users / users, 4) if users else 0,
        "old_ratio": round(1 - new_users / users, 4) if users else 0,
    }


@router.get("/replenish")
def replenish(days: int = 7, lead_time: int = 3, cover_days: int = 7, factor: float = 1.2):
    """可解释的补货建议：日均销量 ×（提前期 + 覆盖天数）× 系数 − 现有库存。"""
    days = max(1, min(int(days), 90))
    sql = """SELECT s.sku_id AS sku_id,
                    ROUND(SUM(oi.quantity) / :days, 2) AS avg_daily,
                    COALESCE(i.stock, 0) AS stock,
                    CEIL(SUM(oi.quantity) / :days * :span * :factor - COALESCE(i.stock, 0)) AS suggest_qty
             FROM orders o
             JOIN order_item oi ON oi.order_id = o.id
             JOIN sku s ON s.id = oi.sku_id
             LEFT JOIN inventory i ON i.sku_id = s.id
             WHERE o.status IN (1,2,3,4) AND o.paid_at >= DATE_SUB(NOW(), INTERVAL :days DAY)
             GROUP BY s.sku_id, i.stock
             HAVING suggest_qty > 0
             ORDER BY suggest_qty DESC
             LIMIT 100"""
    span = int(lead_time) + int(cover_days)
    return {"days": days, "lead_time": lead_time, "cover_days": cover_days,
            "items": _rows(sql, days=days, span=span, factor=float(factor))}


@router.get("/metadata")
def metadata():
    return {
        "metrics": ["gmv", "order_cnt", "aov", "refund_rate", "pay_user_cnt",
                    "repurchase_rate", "conversion_rate", "stock_rate"],
        "dims": list(DIM_SQL.keys()),
        "granularities": ["day", "week", "month"],
        "notes": {
            "gmv": "SUM(order_item.amount)，orders.status IN (1,2,3,4)，按 paid_at 归日",
            "refund_rate": "退款额 / GMV，退款额按 refunded_at 归日",
        },
    }
