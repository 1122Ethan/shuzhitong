"""图表 spec：后端决定画什么图，前端只负责渲染。

契约（前后端唯一约定）：
{type, title, xField, yField, series:[{name,data}], data:[{...}], unit}
"""
DATE_HINTS = ("date", "day", "period", "month", "week", "日期", "月份", "周")
PIE_HINTS = ("占比", "比例", "分布", "构成", "份额")


def _to_table(title: str, columns, rows, unit: str = "") -> dict:
    data = [dict(zip(columns, r)) for r in rows][:200]
    return {"type": "table", "title": title, "xField": "", "yField": "",
            "series": [], "data": data, "unit": unit}


def build_chart(question: str, columns: list, rows: list, unit: str = "") -> dict:
    if not columns or not rows:
        return _to_table(question, columns or [], rows, unit)

    if len(columns) < 2:
        return _to_table(question, columns, rows, unit)

    x_field, y_field = columns[0], columns[1]

    try:
        values = [float(r[1]) for r in rows]
    except (TypeError, ValueError):
        return _to_table(question, columns, rows, unit)

    x_text = str(x_field).lower()
    is_time = any(h in x_text for h in DATE_HINTS)

    if is_time and len(rows) >= 3:
        return {
            "type": "line", "title": question, "xField": x_field, "yField": y_field,
            "series": [{"name": str(y_field), "data": values}],
            "data": [dict(zip(columns, r)) for r in rows], "unit": unit,
        }

    if len(rows) <= 8 and any(h in question for h in PIE_HINTS):
        return {
            "type": "pie", "title": question, "xField": x_field, "yField": y_field,
            "series": [{"name": str(y_field), "data": values}],
            "data": [dict(zip(columns, r)) for r in rows], "unit": unit,
        }

    if len(rows) <= 50:
        return {
            "type": "bar", "title": question, "xField": x_field, "yField": y_field,
            "series": [{"name": str(y_field), "data": values}],
            "data": [dict(zip(columns, r)) for r in rows], "unit": unit,
        }

    return _to_table(question, columns, rows, unit)
