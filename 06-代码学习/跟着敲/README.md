# 跟着敲 · 说明

> 这里是你的**练习区**：目录结构和真实项目一样，但文件全是**空的（0 字节）**。
> 你对着每课的讲解，把完整代码敲进去。

---

## 目录结构（已建好，与真实项目一致）

```
跟着敲/mall-ai/
├── app/
│   ├── __init__.py          （空，保持空即可）
│   ├── main.py              ← 第 08 课
│   ├── core/
│   │   ├── __init__.py      （空）
│   │   └── config.py        ← 第 01 课
│   ├── db/
│   │   ├── __init__.py      （空）
│   │   └── session.py       ← 第 02 课
│   ├── ai/
│   │   ├── __init__.py      （空）
│   │   ├── llm.py           ← 第 03 课
│   │   ├── sql_guard.py     ← 第 04 课
│   │   ├── nl2sql.py        ← 第 05 课
│   │   ├── chart.py         ← 第 06 课
│   │   ├── explain.py       ← 第 06 课
│   │   └── kb.py            ← 第 06 课（补充）
│   └── api/
│       ├── __init__.py      （空）
│       ├── ai.py            ← 第 07 课
│       └── analysis.py      ← 第 07 课（补充）
├── scripts/
│   ├── __init__.py          （空）
│   ├── seed.py              ← 第 09 课
│   └── run_eval.py          ← 第 09 课（补充）
└── tests/
    ├── __init__.py          （空）
    └── test_sql_guard.py    ← 第 04 课（补充）
```

---

## 使用流程（每课重复）

| 步骤 | 干什么 | 看哪 |
|---|---|---|
| 1 | 打开对应空文件 | `跟着敲/mall-ai/...` |
| 2 | 对着讲解敲完整代码 | `06-代码学习/0X-xxx.md` |
| 3 | 运行验证 | 讲解里的「验证」小节 |

---

## 进度表

| 课 | 文件 | 状态 |
|---|---|---|
| 01 配置层 | `app/core/config.py` | ⏳ 待敲 |
| 02 数据库层 | `app/db/session.py` | 空文件已建 |
| 03 模型调用 | `app/ai/llm.py` | 空文件已建 |
| 04 SQL 守卫 | `app/ai/sql_guard.py` | 空文件已建 |
| 05 核心五步 | `app/ai/nl2sql.py` | 空文件已建 |
| 06 图表解读 | `app/ai/chart.py` `explain.py` `kb.py` | 空文件已建 |
| 07 编排层 | `app/api/ai.py` `analysis.py` | 空文件已建 |
| 08 入口 | `app/main.py` | 空文件已建 |
| 09 造数评测 | `scripts/seed.py` `run_eval.py` | 空文件已建 |
