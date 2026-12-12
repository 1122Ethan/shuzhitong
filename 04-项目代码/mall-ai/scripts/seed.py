"""造数 v2：基于真实电商用户数据（data/users.csv）生成订单。

数据来源：电商项目数据源.xlsx（60,551 用户，订单量/消费金额/地区/渠道/性别/年龄都是真实的）

设计：
- 用户表：完全来自真实数据（含大区/省份/城市/渠道/性别/年龄/平台）
- 订单：按每个用户的真实「订单量」拆成 N 笔，金额围绕「实付金额 / 订单量」波动
- 订单明细：拆成 1~3 个 SKU（商品侧仍是合成的，因为原始数据没有商品维度）
- 退款/评价/行为日志：在真实订单上派生

用法：
    python -m scripts.seed --reset
"""
from __future__ import annotations

import argparse
import csv
import random
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pymysql

from app.core.config import settings

SEED = 20241130
USERS_CSV = Path(__file__).resolve().parents[1] / "data" / "users.csv"

CATEGORIES = ["3C数码", "服饰", "美妆个护", "家居家装", "母婴", "食品生鲜"]
CATEGORY_PROFILE = {
    "3C数码": ((800, 6000), 1.9),
    "服饰": ((80, 600), 1.8),
    "美妆个护": ((60, 800), 1.6),
    "家居家装": ((100, 1200), 1.3),
    "母婴": ((50, 500), 1.1),
    "食品生鲜": ((20, 300), 1.0),
}
BRAND_NAMES = ["华为", "小米", "苹果", "优衣库", "李宁", "花西子", "珀莱雅", "宜家",
               "南极人", "babycare", "三只松鼠", "良品铺子", "海尔", "格力", "安踏"]

TABLES = ["order_item", "payment", "refund", "review", "behavior_log", "cart_item",
          "orders", "inventory", "sku", "product", "brand", "category", "user_address", "user"]

MONTH_WEIGHT = {6: 3.6, 11: 4.0, 1: 1.3, 2: 1.3}


def _add_col(cur, table: str, col: str, ddl: str) -> None:
    """幂等加列（MySQL 不支持 ADD COLUMN IF NOT EXISTS）。"""
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.columns "
        "WHERE table_schema=DATABASE() AND table_name=%s AND column_name=%s",
        (table, col),
    )
    if cur.fetchone()[0] == 0:
        cur.execute(f"ALTER TABLE `{table}` ADD COLUMN `{col}` {ddl}")


def load_users() -> list[dict]:
    """读取真实用户 CSV；同一 user_id 出现多次时合并（累加订单量/销量/金额）。"""
    if not USERS_CSV.exists():
        raise SystemExit(f"找不到 {USERS_CSV}，请先导出真实用户数据")

    merged: dict[int, dict] = {}
    with open(USERS_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            uid = int(r["user_id"])
            if uid in merged:
                u = merged[uid]
                u["order_cnt"] += int(r["order_cnt"] or 0)
                u["qty"] += int(r["qty"] or 0)
                u["gmv"] += float(r["gmv"] or 0)
                u["pay"] += float(r["pay"] or 0)
                continue
            merged[uid] = {
                "user_id": uid,
                "nickname": (r["nickname"] or f"用户{uid}")[:40],
                "phone": r["phone"],
                "sex": r["sex"],
                "age": int(float(r["age"] or 0)),
                "platform": r["platform"],
                "system": r["system"],
                "region": r["region"],
                "province": r["province"],
                "city": r["city"],
                "channel_id": r["channel_id"],
                "channel_name": r["channel_name"],
                "created_at": r["created_at"],
                "order_cnt": int(r["order_cnt"] or 0),
                "qty": int(r["qty"] or 0),
                "gmv": float(r["gmv"] or 0),
                "pay": float(r["pay"] or 0),
            }
    return list(merged.values())


def rand_time(base: datetime, now: datetime) -> datetime:
    """过去 365 天内按月份加权取一天（6/11 月更高），排除今天。"""
    days, weights = [], []
    for i in range(1, 365):
        d = base + timedelta(days=i)
        days.append(d)
        weights.append(MONTH_WEIGHT.get(d.month, 1.0))
    day = random.choices(days, weights=weights, k=1)[0]
    hour = random.choices(range(24), weights=[1, 1, 1, 1, 1, 1, 3, 6, 9, 10, 10, 8,
                                              7, 7, 8, 9, 10, 11, 12, 11, 9, 6, 3, 2])[0]
    return day.replace(hour=hour, minute=random.randint(0, 59),
                       second=random.randint(0, 59), microsecond=0)


def parse_dt(s: str) -> datetime:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s.strip(), fmt)
        except Exception:
            continue
    return datetime.now() - timedelta(days=400)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()

    random.seed(SEED)
    users_src = load_users()
    print(f"读取真实用户：{len(users_src)} 人，"
          f"订单量合计 {sum(u['order_cnt'] for u in users_src)}，"
          f"实付合计 {sum(u['pay'] for u in users_src):,.0f}")

    conn = pymysql.connect(
        host=settings.db_host, port=settings.db_port, user=settings.db_user,
        password=settings.db_password, database=settings.db_name,
        charset="utf8mb4", autocommit=False,
    )
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM orders")
    if cur.fetchone()[0] > 0 and not args.reset:
        print("orders 表已有数据，未做任何操作。需要重建请加 --reset")
        return

    if args.reset:
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        for t in TABLES:
            try:
                cur.execute(f"TRUNCATE TABLE `{t}`")
            except Exception:
                pass
        cur.execute("SET FOREIGN_KEY_CHECKS=1")
        print("已清空旧数据")

    # ---------- 扩展字段（真实维度） ----------
    # 真实数据里 platform 最长 11 字符（MiniProgram），所以宽度要留够；
    # 列已存在时 ADD 不生效，统一再 MODIFY 一次保证宽度。
    _add_col(cur, "user", "region", "VARCHAR(20) DEFAULT ''")
    _add_col(cur, "user", "province", "VARCHAR(40) DEFAULT ''")
    _add_col(cur, "user", "channel_name", "VARCHAR(60) DEFAULT ''")
    _add_col(cur, "user", "age", "INT DEFAULT 0")
    _add_col(cur, "user", "platform", "VARCHAR(20) DEFAULT ''")
    _add_col(cur, "user", "order_cnt", "INT DEFAULT 0")
    _add_col(cur, "user", "pay_total", "DECIMAL(14,2) DEFAULT 0")
    _add_col(cur, "orders", "region", "VARCHAR(20) DEFAULT ''")
    _add_col(cur, "orders", "province", "VARCHAR(40) DEFAULT ''")
    _add_col(cur, "orders", "channel_name", "VARCHAR(60) DEFAULT ''")

    for tbl, col, ddl in [
        ("user", "region", "VARCHAR(20) DEFAULT ''"),
        ("user", "province", "VARCHAR(40) DEFAULT ''"),
        ("user", "channel_name", "VARCHAR(60) DEFAULT ''"),
        ("user", "platform", "VARCHAR(20) DEFAULT ''"),
        ("user", "city", "VARCHAR(60) DEFAULT ''"),
        ("user", "nickname", "VARCHAR(120) DEFAULT ''"),
        ("orders", "region", "VARCHAR(20) DEFAULT ''"),
        ("orders", "province", "VARCHAR(40) DEFAULT ''"),
        ("orders", "channel_name", "VARCHAR(60) DEFAULT ''"),
        ("orders", "city", "VARCHAR(60) DEFAULT ''"),
    ]:
        try:
            cur.execute(f"ALTER TABLE `{tbl}` MODIFY COLUMN `{col}` {ddl}")
        except Exception as exc:
            print(f"  跳过 {tbl}.{col} 放宽：{exc}")

    # 真实数据的手机号是脱敏的（如 138****2330），必然重复，唯一索引要去掉
    for idx_sql in (
        "ALTER TABLE `user` DROP INDEX `uk_phone`",
        "ALTER TABLE `user` DROP INDEX `phone`",
    ):
        try:
            cur.execute(idx_sql)
            print(f"  已移除唯一索引：{idx_sql}")
        except Exception:
            pass
    conn.commit()

    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    base = now - timedelta(days=365)

    # ---------- 类目 / 品牌 / 商品 / SKU ----------
    cur.executemany("INSERT INTO category (parent_id, name, level) VALUES (0, %s, 1)",
                    [(c,) for c in CATEGORIES])
    cur.execute("SELECT id, name FROM category ORDER BY id")
    cat_by_name = {name: cid for cid, name in cur.fetchall()}

    cur.executemany("INSERT INTO brand (name, country) VALUES (%s, '中国')",
                    [(b,) for b in BRAND_NAMES])
    conn.commit()

    products, skus, inventories, sku_meta = [], [], [], []
    pid, sid = 1, 1
    for i in range(1, 201):
        cname = random.choices(list(CATEGORY_PROFILE),
                               weights=[v[1] for v in CATEGORY_PROFILE.values()])[0]
        cid = cat_by_name[cname]
        (pmin, pmax), _ = CATEGORY_PROFILE[cname]
        brand_id = random.randint(1, len(BRAND_NAMES))
        products.append((pid, cid, brand_id, f"{cname}热销商品{i:03d}", f"{cname}精选", "",
                         Decimal(pmin), Decimal(pmax), 1))
        for k in range(4):
            price = Decimal(random.randint(int(pmin * 100), int(pmax * 100))) / 100
            skus.append((sid, pid, f'{{"规格":"{(k + 1) * 64}G"}}', price,
                         (price * Decimal("0.6")).quantize(Decimal("0.01")), ""))
            inventories.append((sid, random.randint(50, 500), 0, 0))
            sku_meta.append((sid, pid, cid, price, brand_id))
            sid += 1
        pid += 1

    cur.executemany("INSERT INTO product (id, category_id, brand_id, title, subtitle, main_image,"
                    " price_min, price_max, status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)", products)
    cur.executemany("INSERT INTO sku (id, product_id, spec_json, price, cost_price, barcode)"
                    " VALUES (%s,%s,%s,%s,%s,%s)", skus)
    cur.executemany("INSERT INTO inventory (sku_id, stock, locked_stock, version)"
                    " VALUES (%s,%s,%s,%s)", inventories)
    conn.commit()
    print(f"商品 {len(products)} / SKU {len(skus)}")

    # ---------- 用户（真实） ----------
    gender_map = {"男": 1, "女": 2}
    user_rows, addr_rows = [], []
    for u in users_src:
        reg = parse_dt(u["created_at"])
        user_rows.append((
            u["user_id"], u["phone"], u["nickname"],
            gender_map.get(u["sex"], 0), u["city"], reg, None, 1,
            u["region"], u["province"], u["channel_name"], u["age"],
            u["platform"], u["order_cnt"], Decimal(str(round(u["pay"], 2))),
        ))
        addr_rows.append((u["user_id"], f"收件人{u['user_id']}", u["phone"],
                          u["province"], u["city"], "", f"{u['city']}某路{u['user_id']}号", 1))

    cur.executemany(
        "INSERT INTO user (id, phone, nickname, gender, city, register_at, first_order_at, status,"
        " region, province, channel_name, age, platform, order_cnt, pay_total)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", user_rows)
    cur.executemany(
        "INSERT INTO user_address (user_id, receiver, phone, province, city, district, detail, is_default)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", addr_rows)
    conn.commit()
    print(f"用户 {len(user_rows)}")

    # ---------- 订单（按真实订单量拆分） ----------
    orders, items, payments, refunds = [], [], [], []
    item_id, oid, refund_total = 1, 1, Decimal("0")
    refund_cnt = 0
    first_order: dict[int, datetime] = {}

    for u in users_src:
        n = u["order_cnt"]
        if n <= 0 or u["pay"] <= 0:
            continue
        avg = u["pay"] / n
        reg = parse_dt(u["created_at"])
        for _ in range(n):
            created = rand_time(base, now)
            if created < reg:
                created = reg + timedelta(days=random.randint(0, 20))
            if created > now - timedelta(hours=2):
                created = now - timedelta(hours=2)

            roll = random.random()
            if roll < 0.80:
                status = 4
            elif roll < 0.88:
                status = 3
            elif roll < 0.90:
                status = 2
            else:
                status = 7                      # 已退款

            paid_at = created + timedelta(minutes=random.randint(2, 60))
            finished_at = paid_at + timedelta(days=random.randint(2, 6)) if status == 4 else None

            # 本单金额围绕该用户客单价波动
            amount = Decimal(str(round(avg * random.uniform(0.7, 1.3), 2)))
            n_items = random.choices([1, 2, 3], weights=[70, 25, 5])[0]
            picked = random.sample(sku_meta, n_items)

            # 把金额按比例摊到各明细
            ratios = [random.random() + 0.5 for _ in picked]
            s = sum(ratios)
            total = Decimal("0")
            for (sku_id, prod_id, cat_id, price, brand_id), ratio in zip(picked, ratios):
                part = (amount * Decimal(str(ratio / s))).quantize(Decimal("0.01"))
                qty = max(1, int(part / price)) if price > 0 else 1
                line_amount = (price * qty).quantize(Decimal("0.01"))
                total += line_amount
                items.append((item_id, oid, sku_id, prod_id, cat_id, brand_id,
                              price, qty, line_amount))
                item_id += 1

            freight = Decimal("0") if total >= 99 else Decimal("8")
            orders.append((oid, f"{paid_at:%Y%m%d}{oid:08d}", u["user_id"], total, freight,
                           Decimal("0"), total + freight, status, u["city"],
                           created, paid_at, finished_at,
                           u["region"], u["province"], u["channel_name"]))

            if status in (1, 2, 3, 4):
                payments.append((oid, f"PAY{oid:012d}", random.choice(["wechat", "alipay"]),
                                 total + freight, 1, paid_at))
            if status == 7:
                refunds.append((oid, None, total, random.choice(
                    ["quality", "size", "logistics", "no_reason"]), 3,
                    paid_at + timedelta(days=random.randint(1, 5)),
                    paid_at + timedelta(days=random.randint(6, 10))))
                refund_cnt += 1
                refund_total += total

            if u["user_id"] not in first_order or created < first_order[u["user_id"]]:
                first_order[u["user_id"]] = created
            oid += 1

    cur.executemany("INSERT INTO orders (id, order_no, user_id, total_amount, freight_amount,"
                    " discount_amount, pay_amount, status, city, created_at, paid_at, finished_at,"
                    " region, province, channel_name)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", orders)
    cur.executemany("INSERT INTO order_item (id, order_id, sku_id, product_id, category_id,"
                    " brand_id, price, quantity, amount)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)", items)
    conn.commit()
    print(f"订单 {len(orders)} / 明细 {len(items)} / 退款 {refund_cnt}")

    if payments:
        cur.executemany("INSERT INTO payment (order_id, out_trade_no, channel, amount, status, paid_at)"
                        " VALUES (%s,%s,%s,%s,%s,%s)", payments)
    if refunds:
        cur.executemany("INSERT INTO refund (order_id, order_item_id, amount, reason_code, status,"
                        " created_at, refunded_at) VALUES (%s,%s,%s,%s,%s,%s,%s)", refunds)
    conn.commit()

    # ---------- 回填首单时间 ----------
    for uid, t in first_order.items():
        cur.execute("UPDATE user SET first_order_at=%s WHERE id=%s", (t, uid))
    conn.commit()

    # ---------- 评价 / 行为日志 ----------
    cur.execute("SELECT o.id, o.user_id, oi.product_id, oi.sku_id"
                " FROM order_item oi JOIN orders o ON o.id = oi.order_id"
                " WHERE o.status = 4 LIMIT 30000")
    rows = cur.fetchall()
    reviews = []
    for rid, (order_id, uid, prod_id, sku_id) in enumerate(rows, 1):
        score = random.choices([5, 4, 3, 2, 1], weights=[45, 30, 15, 7, 3])[0]
        reviews.append((rid, prod_id, sku_id, uid, order_id, score,
                        f"评分 {score} 的自动生成评价",
                        now - timedelta(days=random.randint(0, 180),
                                        hours=random.randint(0, 23))))
    cur.executemany("INSERT INTO review (id, product_id, sku_id, user_id, order_id, score, content, created_at)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", reviews)
    conn.commit()
    print(f"评价 {len(reviews)}")

    events = []
    uids = [u["user_id"] for u in users_src]
    eid = 1
    for _ in range(200000):
        t = now - timedelta(days=random.randint(0, 90), seconds=random.randint(0, 86399))
        events.append((eid, random.choice(uids), f"s{random.randint(1, 50000)}",
                       random.choices(["expose", "click", "cart", "order"],
                                      weights=[70, 20, 7, 3])[0],
                       random.randint(1, 200), t))
        eid += 1
    cur.executemany("INSERT INTO behavior_log (id, user_id, session_id, event_type, product_id, created_at)"
                    " VALUES (%s,%s,%s,%s,%s,%s)", events)
    conn.commit()
    print(f"行为日志 {len(events)}")

    # ---------- 数据质量报告 ----------
    cur.execute("SELECT COUNT(*), SUM(oi.amount) FROM orders o JOIN order_item oi ON oi.order_id=o.id"
                " WHERE o.status IN (1,2,3,4)")
    cnt, gmv = cur.fetchone()
    gmv = Decimal(gmv or 0)
    cur.execute("SELECT COUNT(DISTINCT user_id) FROM orders WHERE status IN (1,2,3,4)")
    pay_users = cur.fetchone()[0]
    cur.execute("""SELECT COUNT(*) FROM (
                     SELECT user_id FROM orders WHERE status IN (1,2,3,4)
                     GROUP BY user_id HAVING COUNT(*) >= 2) t""")
    repeat_users = cur.fetchone()[0]

    print("\n===== 数据质量报告 =====")
    print(f"订单总数      : {cnt}")
    print(f"GMV           : {gmv:,.2f}")
    print(f"客单价        : {(gmv / cnt):,.2f}" if cnt else "客单价        : -")
    print(f"退款率        : {float(refund_total / gmv) * 100:.2f}%" if gmv else "退款率        : -")
    print(f"支付用户      : {pay_users}")
    print(f"复购用户      : {repeat_users}（{repeat_users / pay_users * 100:.1f}%）")
    print(f"商品/SKU      : {len(products)} / {len(skus)}")
    print(f"行为日志      : {len(events)}")
    print("提示：复购率来自真实订单量分布（原始数据人均 1.09 单，以新客为主）")


if __name__ == "__main__":
    main()
