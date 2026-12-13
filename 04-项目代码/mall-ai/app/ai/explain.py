"""把查询结果讲成人话：结论 → 变化 → 建议。

三条硬规则：
1. 不许出现结果集之外的数字
2. 单值结果直接给一句话，不调模型（省 token，也不啰嗦）
3. 模型失败时降级为模板化描述
"""
from app.ai.llm import LLMError, chat

SYSTEM = (
    "你是电商数据分析师。只根据给定的查询结果写 2~3 句中文结论。"
    "要求：第一句给核心数字，第二句说趋势或差异，第三句给一条可执行建议（可省略）。"
    "禁止使用结果集之外的任何数字，禁止猜测原因，禁止说'可能/大概'。"
    "禁止写'无法判断变化或差异''建议补充时间维度/分组维度'这类套话。"
)


def _fmt_num(v) -> str:
    """数字格式化：千分位 + 最多两位小数，去掉多余的 0。"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if f.is_integer():
        return f"{int(f):,}"
    if abs(f) >= 1000:
        return f"{f:,.2f}".rstrip("0").rstrip(".")
    return f"{f:.2f}".rstrip("0").rstrip(".")


def _unit_of(col) -> str:
    """按列名猜单位：率/占比 → %，金额类 → 元。"""
    c = str(col)
    if "率" in c or "占比" in c or "比例" in c:
        return "%"
    if any(k in c for k in ("额", "GMV", "gmv", "金额", "客单价", "销售额", "退款额")):
        return " 元"
    return ""


def _brief_single(columns: list, row) -> str:
    """单行结果 → 一句话，不调模型。"""
    parts = []
    for i, col in enumerate(columns):
        v = row[i] if i < len(row) else ""
        unit = _unit_of(col)
        # 百分比列可能是小数（0.1552）也可能是百分数（15.52），统一成百分数
        if unit == "%":
            try:
                f = float(v)
                if 0 <= abs(f) <= 1:
                    v = f * 100
            except (TypeError, ValueError):
                pass
        parts.append(f"{col} {_fmt_num(v)}{unit}")
    return "，".join(parts) + "。"


def _fallback(columns: list, rows: list) -> str:
    if not rows:
        return "没有查到符合条件的数据，可以换个时间范围或指标再试。"
    head = "，".join(f"{c}={rows[0][i]}" for i, c in enumerate(columns))
    return f"共返回 {len(rows)} 行数据。首行为：{head}。"


def explain(question: str, columns: list, rows: list) -> str:
    if not rows:
        return "没有查到符合条件的数据，可以换个时间范围或指标再试。"

    # 单行且列数不多 → 直接给一句话，省一次模型调用
    if len(rows) == 1 and len(columns) <= 4:
        return _brief_single(columns, rows[0])

    sample = [dict(zip(columns, r)) for r in rows[:50]]
    user = (
        f"问题：{question}\n"
        f"列：{columns}\n"
        f"数据（最多 50 行）：{sample}\n"
        f"请写 2~3 句结论。"
    )
    try:
        content, _, _ = chat(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
            temperature=0.2,
        )
        return content or _fallback(columns, rows)
    except LLMError:
        return _fallback(columns, rows)
