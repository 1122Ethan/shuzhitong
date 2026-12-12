# mall-ai ｜ 数智通（商城数据底座 + Dify 电商智能分析）

> 一句话：运营用大白话问一句 → 系统判意图 → 查 MySQL 或查知识库 → LLM 解读 → 自动出图 → 全程可看 SQL。

## 技术栈

| 层 | 选型 |
|---|---|
| 数据库 | MySQL 8.0（`utf8mb4_general_ci`） |
| 后端 | Python 3.11+ / FastAPI / SQLAlchemy 2.0 / sqlglot |
| AI 平台 | Dify（本地部署，工作流 + 知识库） |
| 前端 | Vue3 + Element Plus + ECharts |

## 目录

```
mall-ai/
├─ db/01_schema.sql        # 15 表 + 2 视图 + 只读账号 mall_ro（可直接执行）
├─ app/
│  ├─ main.py              # 入口：/healthz、/admin/metrics
│  ├─ core/config.py       # .env 读取
│  ├─ db/session.py        # 读写引擎 + 只读引擎 + ai_trace
│  ├─ api/analysis.py      # 7 个分析接口
│  ├─ api/ai.py            # /api/v1/ai/ask 统一入口
│  └─ ai/
│     ├─ nl2sql.py         # schema 召回 → 生成 → 守卫 → 执行 → 重试
│     ├─ sql_guard.py      # 只读 / 单条 / 白名单 / 强制 LIMIT
│     ├─ chart.py          # 图表 spec
│     ├─ explain.py        # 把结果讲成人话
│     └─ llm.py            # OpenAI 兼容调用
├─ scripts/seed.py         # 造数：10 万订单，含 618/双11 峰值
└─ tests/test_sql_guard.py # 守卫单测（不需要数据库）
```

## 快速开始

```bash
# 1. 建库建表
mysql -uroot -p < db/01_schema.sql

# 2. 环境
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 3. 配置
cp .env.example .env               # 填 DB_PASSWORD / LLM_API_KEY

# 4. 造数（10 万订单，约 1~3 分钟）
python -m scripts.seed

# 5. 起服务
uvicorn app.main:app --reload --port 8000
```

打开 <http://127.0.0.1:8000/docs>。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/healthz` | 健康检查（含 db ping） |
| POST | `/api/v1/ai/ask` | 统一入口：`{question, session_id}` |
| GET | `/api/v1/analysis/overview` | GMV/订单数/客单价/退款率 |
| GET | `/api/v1/analysis/trend` | 趋势（metric, granularity） |
| GET | `/api/v1/analysis/rank` | 排行（dim, metric, top_n） |
| GET | `/api/v1/analysis/distribution` | 占比 |
| GET | `/api/v1/analysis/funnel` | 漏斗 |
| GET | `/api/v1/analysis/retention` | 复购率 / 新老客 |
| GET | `/api/v1/analysis/replenish` | 补货建议（窗口函数） |
| GET | `/api/v1/analysis/metadata` | 可用指标/维度（喂给提示词） |
| GET | `/admin/metrics` | 成功率 / P95 / token 花费 / 拦截数 |

## 已验证 / 待补

| 项 | 状态 |
|---|---|
| 建表脚本（15 表 + 2 视图 + mall_ro） | ✅ 可执行 |
| 造数脚本（10 万订单、峰值、三个异常） | ✅ 已实现，需在 MySQL 上跑一次 |
| SQL 守卫（只读/单条/白名单/LIMIT） | ✅ 有单测 |
| NL2SQL 四段式 + 报错回灌 | ✅ 已实现 |
| 7 个分析接口 | ✅ 已实现 |
| ai_trace + /admin/metrics | ✅ 已实现 |
| 商城主链路（下单/支付/退款） | ⬜ S4 待补 |
| JWT + RBAC | ⬜ S5 待补 |
| 前端工作台 | ⬜ S8 待补 |
| Dify 工作流 DSL + 知识库 | ⬜ S9 待补 |

## 三条安全红线

1. **只读账号**：NL2SQL 用 `mall_ro`，即使守卫被绕过也写不了库。
2. **守卫在前**：所有 AI 生成的 SQL 先过 sqlglot，再执行。
3. **可溯源**：每次调用写 `ai_trace`，前端可展开看 SQL 与结果。

## 常见问题

| 现象 | 解决 |
|---|---|
| `cryptography package is required` | `pip install cryptography`（MySQL 8 默认 caching_sha2_password） |
| `Unknown collation` | 全库统一 `utf8mb4_general_ci`，不要用 `0900_ai_ci` |
| `Access denied for mall_ro` | `01_schema.sql` 末尾有建号授权语句，重新执行一次 |
| LLM 调用失败 | `.env` 里 `LLM_BASE_URL` / `LLM_API_KEY` 没填 |
