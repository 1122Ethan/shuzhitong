# 数智通 · 基于 Dify 的电商智能分析系统

> **给不会写 SQL 的人用的数据分析助手。**
> 一句话提问 → 自动判断要"数据"还是"知识" → 查库 / 查文档 → 出图 + 结论 + 出处。

---

## 效果展示

### 主界面：一句话提问，指标卡 + 对话 + 图表

![主界面](docs/images/01-home.png)

### 数据查询：自动生成 SQL，出折线图，还给结论

![GMV 趋势](docs/images/02-trend.png)

### 占比类问题：自动选饼图

![品类占比](docs/images/03-pie.png)

### 点开 SQL：能看到模型真实生成的语句

![SQL 抽屉](docs/images/04-sql.png)

### 知识问答：回答带出处，可溯源

![RAG 出处](docs/images/05-rag.png)

### Dify 工作流：意图识别 → 4 分支 → 迭代

![工作流](docs/images/06-workflow.png)

### 批量问答：一句多问，自动拆分

问「把GMV趋势和品类占比都发我」，拆成 2 个子问题分别查询：左边放文字结论，右边逐项出图。

![批量问答](docs/images/07-batch.png)

---

## 它解决什么问题

| 痛点 | 现状 | 本系统 |
|---|---|---|
| 取数等排期 | 不会 SQL，找数据组要等 3 天 | 自然语言提问，秒级出数 |
| 口径不统一 | 财务/运营/技术三个 GMV | 口径写死一处，三处引用 |
| 规则找不到 | 退款政策在 Word 里靠人传 | 知识库检索，答完带出处 |
| 只给数字不解释 | BI 只给图，看不懂 | 自动解读 + 自动选图 |

---

## 核心能力

### 1. NL2SQL 五步流水线

```
召回（15 表挑 3 张）→ 生成 SQL → AST 守卫 → 只读执行 → 报错回灌重写（≤2 轮）
```

三道安全锁：
- **入口预检**：命中写操作特征直接拒绝
- **sqlglot 守卫**：单条 SELECT + 表白名单 + 强制 LIMIT
- **只读账号**：`mall_ro` 只有 SELECT，守卫被绕过也写不了库

### 2. RAG 知识库

- 5 篇 Markdown 文档，按 `##` 切块（18 块）
- `BAAI/bge-m3` 向量检索
- 回答带 `[1][2]` 出处，可溯源
- **实测对比**：全文检索 2/6 ｜ 混合检索 3/6 ｜ **向量检索 6/6**

### 3. 意图路由

```
用户提问 → data_query / rag / qa / clarify 四类分流
```

### 4. 图表自动推荐

后端根据数据形状决定图表类型，前端只负责渲染：

| 条件 | 图表 |
|---|---|
| X 轴是日期 且 ≥3 行 | 折线图 |
| ≤8 行 且问"占比" | 饼图 |
| ≤50 行 | 柱状图 |
| 其他 | 表格 |

### 5. 全程可观测

每次 AI 调用写 `ai_trace`：问题、路由、SQL、重试次数、token、耗时、错误。

### 6. 批量问答：一句多问

一句话里带"和 / 、 / 同时"等多个指标时，自动拆成独立子问题，分别查询、分别出图：

```
「把GMV趋势和品类占比都发我」
      ↓ 拆
  ┌───────────────┬─────────────────┐
  「近三十天GMV趋势」 「各品类销售占比」
  └───────────────┴─────────────────┘
      ↓ 各自走一遍单问链路
  折线图 + 饼图，左边放结论、右边放图
```

拆句逻辑做了三层清洗：去动词前后缀（"帮我/把…都发我"）、简写补全（"GMV趋势"→"近三十天GMV趋势"）、上限 5 个子问题防打库。

### 7. Agent 形态（Dify Agent）

除了 Workflow，同一个能力也做成了 Agent：模型自己决定调几次工具、怎么组织回答。

| Agent | 干什么 | 亮点 |
|---|---|---|
| **数智通分析** | 查数据 / 查规则，自主判断 | 多步工具调用 |
| **SQL 讲解** | 给结果 + 真实 SQL + 三句解释 | 会主动指出口径差异（如"滚动30天 ≠ 自然月"） |

> Agent 在私有化部署下有额外依赖链（`api → agent_backend → local_sandbox`），
> 环境坑见 [25-踩坑大全](02-设计文档/25-踩坑大全（现象·原因·解决）.md) 5.1 节。

---

## 架构

```mermaid
flowchart TB
    A["Dify 工作流 :8080<br/>意图识别 → 4 分支 → 迭代"]
    B["数智通工作台 :8081<br/>Vue3 + ECharts"]
    C["FastAPI 后端 :8000<br/>意图路由"]
    D["NL2SQL 五步"]
    E["RAG 检索"]
    G["ai_trace 留痕"]
    F[("MySQL 8 · mall<br/>15 表 + 2 视图")]
    H[("Dify 知识库<br/>bge-m3 向量检索")]

    A -->|HTTP| C
    B -->|/api 反代| C
    C --> D
    C --> E
    C --> G
    D --> F
    E --> H
```

### 两个入口，一个后端

| 入口 | 地址 | 走 Dify 工作流吗 | Dify 在里面干什么 |
|---|---|---|---|
| **数智通前端** | `:8081` | ❌ 不走 | 只提供**知识库检索 API** |
| **Dify** | `:8080` | ✅ 走 | 工作流编排 + 知识库 |

```mermaid
flowchart LR
    subgraph EA["入口 A：数智通前端 :8081"]
        A1["点按钮 / 打字"] --> A2["nginx /api 反代"]
    end

    subgraph EB["入口 B：Dify :8080"]
        B1["打字"] --> B2["工作流<br/>意图识别 → 4 分支"]
    end

    A2 --> C["后端 :8000<br/>/api/v1/ai/ask"]
    B2 -->|HTTP 节点| C

    C --> D["意图路由<br/>关键词规则，不调模型"]
    D --> E["NL2SQL → MySQL"]
    D --> F["RAG → Dify 知识库 API"]
```

**四个关键事实**：

1. 前端**不连** Dify，只连后端
2. 后端**连** Dify 知识库（`/v1/datasets/{id}/retrieve`），RAG 靠它
3. Dify 工作流是**可选的第二入口**，方向是「工作流 → 后端」，不是反过来
4. 两条路命中同一个接口，数据源相同（同一个 MySQL、同一个知识库）

### 意图识别为什么不用模型

后端的 `_route()` 是**关键词规则匹配**，不是 LLM 判断：

```python
def _route(question: str) -> str:
    q = question.strip().lower()
    if not q:                     return "clarify"
    if any(w in q for w in SUSPICIOUS):  return "data_query"
    if any(q.startswith(g) for g in GREETINGS): return "qa"
    if len(q) < 3:                return "clarify"
    if any(w in q for w in RAG_WORDS):   return "rag"
    if any(w in q for w in DATA_WORDS):  return "data_query"
    return "qa"
```

| 理由 | 说明 |
|---|---|
| 不依赖模型可用性 | 模型挂了，路由不能挂 |
| 快 | 微秒级 vs 模型 1-3 秒 |
| 免费 | 0 token |
| 可预测 | 测试结果稳定 |

代价是准确率不如 LLM。Dify 工作流里用 LLM 做意图识别，是另一条路的取舍——**两套方案并存，不是重复**。

### 一条问句的完整链路

```mermaid
sequenceDiagram
    participant U as 用户
    participant API as FastAPI
    participant LLM as 大模型
    participant DB as MySQL
    participant KB as 知识库

    U->>API: "最近30天GMV趋势"
    API->>API: 意图路由 → data_query
    API->>API: 召回 3 张表
    API->>LLM: 生成 SQL
    LLM-->>API: SELECT ...
    API->>API: sqlglot 守卫校验
    API->>DB: 只读账号执行
    DB-->>API: 结果行
    API->>LLM: 解读结果
    LLM-->>API: 结论文字
    API-->>U: 结论 + 图表 + SQL
```

---

## 技术栈

| 层 | 选型 | 为什么 |
|---|---|---|
| AI 平台 | Dify 1.x（私有化） | 工作流编排 + 知识库 |
| 后端 | FastAPI + SQLAlchemy 2.0 | 同步够用，异步是过度设计 |
| 校验 | Pydantic v2 | 类型安全 |
| SQL 解析 | sqlglot | 正则挡不住，AST 能 |
| 数据库 | MySQL 8（utf8mb4） | — |
| 前端 | Vue 3 + Vite + ECharts | 按需引入，600KB |
| 部署 | Docker + nginx + systemd | — |

---

## 快速开始

### 1. 准备数据库

```bash
# 建库
mysql -e "CREATE DATABASE mall DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_general_ci;"

# 建表 + 只读账号
mysql mall < 04-项目代码/mall-ai/db/01_schema.sql
```

> ⚠️ `01_schema.sql` 里的密码是占位符 `CHANGE_ME_RO_PASSWORD`，请自行修改。

### 2. 准备数据

本项目**不包含真实用户数据**（涉及隐私）。

请自行准备 CSV（字段见 `db/01_schema.sql`），或用你自己的数据。

### 3. 启动后端

```bash
cd 04-项目代码/mall-ai
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# 编辑 .env：填数据库密码、LLM Key

uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 4. 启动前端

```bash
cd 04-项目代码/frontend
npm install
npm run dev
```

### 5. 验证

```bash
curl http://127.0.0.1:8000/healthz
curl -X POST http://127.0.0.1:8000/api/v1/ai/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"最近30天GMV趋势"}'
```

---

## 评测结果

自建 30 条用例，覆盖 9 类场景：

| 指标 | 结果 |
|---|---|
| 通过率 | 30/30 |
| 平均耗时 | 1.8 s |
| P95 | 2.7 s |

> **局限**：用例自建、判据偏宽松（路由+图型+关键词），不等于线上准确率。

---

## 目录结构

```
├── 01-给AI的提示词/      驱动 AI 写代码的提示词（v1→v2→v3 演进）
├── 02-设计文档/          设计文档 + 验证矩阵 + 评测报告 + 重建指南
├── 03-服务器部署/        部署步骤、运维、知识库 5 篇
├── 04-项目代码/
│   ├── mall-ai/         后端（FastAPI + NL2SQL + RAG）
│   └── frontend/        前端（Vue3 + ECharts）
├── 05-图表/              架构图
└── 06-代码学习/          逐步讲解 + 练习骨架
```

---

## 关键设计决策

| 决策 | 理由 |
|---|---|
| 双引擎（读写 + 只读） | AI 生成的 SQL 用只读账号，纵深防御 |
| schema 召回不调 Dify | 避免循环依赖（Dify 挂了 NL2SQL 不能挂） |
| 温度设 0 | SQL 生成要确定性，便于测试 |
| 不为 15 张表上向量库 | 词表打分够用，且不引入额外依赖 |
| 不用 LangChain / 多 Agent | 一条主线三分支，Dify 工作流够用，上框架是过度设计 |

---

## License

MIT
