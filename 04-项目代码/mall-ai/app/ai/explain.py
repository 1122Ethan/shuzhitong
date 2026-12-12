"""把查询结果讲成人话：结论 → 变化 → 建议。

硬规则：不许出现结果集之外的数字。模型失败时降级为模板化描述。
"""
from app.ai.llm import LLMError, chat

SYSTEM = (
    "你是电商数据分析师。只根据给定的查询结果写 2~4 句中文结论。"
    "要求：先给结论数字，再说变化或差异，最后给一条可执行建议。"
    "禁止使用结果集之外的任何数字，禁止猜测原因，禁止说'可能/大概'。"
)


def _fallback(columns: list, rows: list) -> str:
    if not rows:
        return "没有查到符合条件的数据，可以换个时间范围或指标再试。"
    head = "，".join(f"{c}={rows[0][i]}" for i, c in enumerate(columns))
    return f"共返回 {len(rows)} 行数据。首行为：{head}。"


def explain(question: str, columns: list, rows: list) -> str:
    if not rows:
        return "没有查到符合条件的数据，可以换个时间范围或指标再试。"

    sample = [dict(zip(columns, r)) for r in rows[:50]]
    user = (
        f"问题：{question}\n"
        f"列：{columns}\n"
        f"数据（最多 50 行）：{sample}\n"
        f"请写 2~4 句结论。"
    )
    try:
        content, _, _ = chat(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
            temperature=0.2,
        )
        return content or _fallback(columns, rows)
    except LLMError:
        return _fallback(columns, rows)
