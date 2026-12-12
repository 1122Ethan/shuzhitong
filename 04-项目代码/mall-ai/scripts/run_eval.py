"""评测脚本：跑 30 条评测集，输出准确率与失败归因。

用法（服务器上）：
    cd /opt/mall-ai/backend
    ./.venv/bin/python -m scripts.run_eval

输出：
    eval/report.md      可读报告
    eval/report.json    明细（每条的路由/耗时/SQL/判定）

判定三项：
    1. 路由是否命中期望（route）
    2. 回答是否包含关键词（kw，空表示跳过）
    3. 图表类型是否符合（chart：line/bar/pie/none/any）
"""
from __future__ import annotations

import json
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

BASE = "http://127.0.0.1:8000/api/v1/ai/ask"
ROOT = Path(__file__).resolve().parents[1]
EVAL_SET = ROOT / "eval" / "eval_set.jsonl"
OUT_MD = ROOT / "eval" / "report.md"
OUT_JSON = ROOT / "eval" / "report.json"


def ask(question: str) -> dict:
    body = json.dumps({"question": question}).encode()
    req = urllib.request.Request(
        BASE, data=body, method="POST", headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode())["data"]


def judge(item: dict, data: dict) -> tuple[bool, list[str]]:
    reasons = []

    want_route = item.get("route", "any")
    if want_route != "any" and data.get("route") != want_route:
        reasons.append(f"路由 {data.get('route')} ≠ {want_route}")

    for kw in item.get("kw") or []:
        text = (data.get("answer") or "") + (data.get("sql") or "")
        if kw.lower() not in text.lower():
            reasons.append(f"缺关键词「{kw}」")

    want_chart = item.get("chart", "any")
    got_chart = (data.get("chart") or {}).get("type", "none")
    if want_chart != "any" and got_chart != want_chart:
        reasons.append(f"图表 {got_chart} ≠ {want_chart}")

    return (len(reasons) == 0), reasons


def main() -> None:
    items = [json.loads(line) for line in EVAL_SET.read_text(encoding="utf-8").splitlines() if line.strip()]
    results = []

    for it in items:
        t0 = time.time()
        try:
            data = ask(it["q"])
            err = ""
        except Exception as exc:                      # 接口挂了也算失败
            data = {"route": "", "answer": "", "sql": "", "chart": {"type": "none"}, "rows": []}
            err = str(exc)[:120]

        ok, reasons = judge(it, data)
        results.append({
            "id": it["id"], "cat": it["cat"], "q": it["q"],
            "route": data.get("route", ""), "want_route": it.get("route", "any"),
            "chart": (data.get("chart") or {}).get("type", "none"),
            "rows": len(data.get("rows") or []),
            "latency_ms": int((time.time() - t0) * 1000),
            "ok": ok, "reasons": reasons, "error": err,
            "sql": (data.get("sql") or "")[:200],
            "answer": (data.get("answer") or "")[:200],
        })
        flag = "PASS" if ok else "FAIL"
        print(f"[{flag}] #{it['id']} {it['q'][:24]}  route={data.get('route')} chart={results[-1]['chart']}")

    # ---------------- 统计 ----------------
    total = len(results)
    passed = sum(1 for r in results if r["ok"])
    by_cat = defaultdict(lambda: [0, 0])
    for r in results:
        by_cat[r["cat"]][1] += 1
        if r["ok"]:
            by_cat[r["cat"]][0] += 1

    # 失败归因：路由错 / 图表错 / 关键词缺 / 接口错 / 空结果
    reasons = Counter()
    for r in results:
        if r["ok"]:
            continue
        if r["error"]:
            reasons["接口异常"] += 1
        elif not r["rows"] and r["chart"] == "none" and r["route"] == "data_query":
            reasons["查询无结果"] += 1
        for x in r["reasons"]:
            if x.startswith("路由"):
                reasons["路由判定错"] += 1
            elif x.startswith("图表"):
                reasons["图表类型错"] += 1
            elif x.startswith("缺关键词"):
                reasons["回答缺关键信息"] += 1

    lat = sorted(r["latency_ms"] for r in results)
    p95 = lat[int(len(lat) * 0.95) - 1] if lat else 0
    avg = sum(lat) / len(lat) if lat else 0

    # ---------------- 报告 ----------------
    lines = []
    lines.append("# NL2SQL / RAG 评测报告\n")
    lines.append(f"- 评测时间：{time.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 用例数：{total}")
    lines.append(f"- 通过：{passed}（{passed / total * 100:.1f}%）")
    lines.append(f"- 平均耗时：{avg / 1000:.2f}s ｜ P95：{p95 / 1000:.2f}s\n")

    lines.append("## 分类通过率\n")
    lines.append("| 类别 | 通过 / 总数 | 通过率 |")
    lines.append("|---|---|---|")
    for cat, (p, t) in by_cat.items():
        lines.append(f"| {cat} | {p} / {t} | {p / t * 100:.0f}% |")

    lines.append("\n## 失败归因\n")
    if reasons:
        lines.append("| 原因 | 次数 |")
        lines.append("|---|---|")
        for k, v in reasons.most_common():
            lines.append(f"| {k} | {v} |")
    else:
        lines.append("无失败用例。")

    lines.append("\n## 明细\n")
    lines.append("| # | 问题 | 期望路由 | 实际路由 | 图表 | 耗时 | 结果 | 原因 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in results:
        lines.append(
            f"| {r['id']} | {r['q'][:18]} | {r['want_route']} | {r['route']} | {r['chart']} | "
            f"{r['latency_ms']}ms | {'✅' if r['ok'] else '❌'} | {'；'.join(r['reasons']) or r['error'] or '—'} |"
        )

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n通过率 {passed}/{total} = {passed / total * 100:.1f}%")
    print(f"报告：{OUT_MD}")


if __name__ == "__main__":
    main()
