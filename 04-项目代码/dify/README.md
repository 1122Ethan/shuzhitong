# Dify 应用交付物（DSL）

本目录存放两个 Dify 应用的导出包，用于交付、迁移、复现。

| 文件 | 应用 | 类型 |
|---|---|---|
| `数智通-first_chat.ifpkg` | 数智通 | Chatflow（advanced-chat） |
| `数智通-first_chat.yaml` | 同上，解包后的可读 DSL | — |
| `NL2SQL数据分析.ifpkg` | NL2SQL数据分析 | Workflow |
| `NL2SQL数据分析.yaml` | 同上，解包后的可读 DSL | — |

> `.ifpkg` 是 Dify 1.x 的应用包格式（ZIP），内含 `app.yaml`（DSL）+ `manifest.yaml`。
> `.yaml` 是从包里解出来的纯 DSL，便于阅读和 diff。
> **以导出包为准**；每次改完工作流都应重新导出覆盖。

---

## 一、怎么导入

```
Dify → 工作室 → 创建空白应用 → 右上角「导入 DSL 文件」
    ↓
选 .ifpkg（推荐，会带上依赖的子工作流）
    ↓
按提示安装缺失插件
```

**先导入 `NL2SQL数据分析.ifpkg`，再导入 `数智通-first_chat.ifpkg`**（后者引用了前者作为工作流工具）。

---

## 二、依赖插件

| 插件 | 用途 | 必需 |
|---|---|---|
| `langgenius/deepseek` | 大模型（deepseek-v4-flash） | ✅ |
| `langgenius/json_process` | JSON 解析（`parse`） | ✅ |
| `langgenius/echarts` | 图表生成（line_chart / bar_chart / pie_chart） | ✅ |
| `junjiem/db_query` | MySQL 查询（`sql_query`） | ✅ |

> 已装版本比官方 DSL 里钉的版本新（echarts / json_process 0.1.5），导入时若提示版本不符，选「忽略/安装最新」即可。

---

## 三、导入后必须改的 4 处

### ① 4 个数据库节点（NL2SQL 应用内）

节点：`SQL查询所有数据表`、`SQL查询表结构`、`SQL查询表例子`、`执行SQL`

| 参数 | 本项目值 |
|---|---|
| db_type | `mysql` |
| db_host | `172.20.0.1`（Docker 网关，指向宿主机 MySQL） |
| db_port | `3306` |
| db_username | `mall_ro`（只读账号） |
| db_password | 见后端 `.env` 的 `DB_RO_PASSWORD` |
| db_name | **`sales_analysis_db`**（官方 4 表） |

> 为什么用 `172.20.0.1` 而不是 `host.docker.internal`：
> 后者在 Linux 服务器上常解析不到，用 Docker 网关 IP 更稳（已验证）。

**3 条 SQL 里的 schema 也要改成 `sales_analysis_db`**：

```sql
-- SQL查询所有数据表
SELECT TABLE_NAME, TABLE_COMMENT FROM information_schema.TABLES WHERE TABLE_SCHEMA = 'sales_analysis_db' ORDER BY TABLE_NAME

-- SQL查询表结构（一行，引号紧跟变量）
SELECT COLUMN_NAME, COLUMN_TYPE, COLUMN_COMMENT FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = 'sales_analysis_db' AND TABLE_NAME = '{{#迭代 item#}}' ORDER BY ORDINAL_POSITION

-- SQL查询表例子（一行）
SELECT * FROM sales_analysis_db.`{{#迭代 item#}}` LIMIT 2
```

### ② 知识库（**DSL / ifpkg 里不含知识库，需要自己建一次**）

> Dify 导出的 `.ifpkg` / DSL 只带应用和工作流，**不带知识库文档和向量索引**。
> 知识库的原始文件都在 `03-服务器部署/知识库/`：
> - 5 篇 md：`01-表结构说明`、`02-指标口径`、`03-业务规则`、`04-常见问法映射`、`05-拒答清单`
> - 4 份 PDF：iPhone 15 Pro、MacBook Air M3、美的空调、Python编程书

**建库步骤**：

1. Dify → 知识库 → 创建知识库 → 名称填「数智通知识库」
2. 上传这 9 个文件
3. **分段设置**：通用；分段标识符 `\n\n`；分段最大长度 1024、重叠 50；
   **取消勾选**「替换掉连续的空格、换行符和制表符」（否则表格会被压成一行）
4. 索引方式：**高质量**；Embedding 模型 `BAAI/bge-m3`
5. **检索设置**：**混合检索**；重排方式 **Rerank** → `Pro/BAAI/bge-reranker-v2-m3`；
   Top K **5**；Score 阈值关
6. 等索引完成（文档状态变「可用」）
7. 打开数智通 → `知识检索` 节点 → 重新选「数智通知识库」

**召回测试（验收用）**：

| 问句 | Top1 | 分数 |
|---|---|---|
| GMV 怎么算 | 02-指标口径 | 1.00 |
| 退款规则是什么 | 03-业务规则 | 0.97 |
| iPhone 15 Pro 有什么卖点 | 该 PDF | 1.00 |
| 表结构是什么 | 01-表结构说明 | 0.88（字段速查 0.52 也进 Top3） |
| 退款率是多少 | 03-业务规则 | **0.11（低分=正确，库里没有退款数据）** |

### ③ 所有 LLM 节点的模型与参数

若目标环境没有 `deepseek-v4-flash`，逐个换成可用模型，并保持：

| 参数 | 值 | 原因 |
|---|---|---|
| 温度 | 意图/判图型/生成SQL/拆句 = 0；总结 = 0.2；闲聊引导 = 0.7 | 结构化输出必须确定 |
| 思考模式 | **False** | 开着会把思考过程写进输出，导致 JSON/图表解析失败 |

### ④ 数据库数据（官方 4 表）

需要先建库并导入样例数据：`04-项目代码/sql/98-官方数据准备.sql`

| 表 | 行数 |
|---|---|
| user | 120 |
| product | 120 |
| orders | 150 |
| order_item | 305 |

数据时间范围：`2025-01-01 ~ 2026-04-01`。
> 官方 schema 没有 refund / inventory / brand / payment 等表，
> 所以「退款率」「库存」「品牌」这类问题查不到数据（要说明，不要编）。

---

## 四、数智通（first_chat）节点清单

```
用户输入
  ↓
意图识别（LLM，结构化输出 intent：data_query / rag / batch / qa / clarify）
  ↓
意图分流（条件分支，按 structured_output.intent）
  ├ CASE1 data_query → 数据分析（NL2SQL 子工作流）
  │     ├→ answer ─────────────────────────────────────────┐
  │     └→ table_md → 图表决策（LLM 判图型）               │
  │                     ↓                                    │
  │          解析图表类型 / 数据 / 标题 / 分类（4 个 JSON 解析）│
  │                     ↓                                    │
  │             图表分支（条件分支）                          │
  │               ├ line → 折线图 ─┐                          │
  │               ├ bar  → 柱状图 ─┼→ 整合图表 ──┐            │
  │               └ pie  → 饼图   ─┘            │            │
  │                                             ↓            ↓
  │                                      回复·数据分析（文字 + 图表 + SQL + 表）
  ├ CASE2 rag → 问题改写 → 知识检索 → 提取出处 → 知识问答（LLM）
  │             → 组装·知识问答（拼 sources 块）→ 回复·知识问答
  ├ CASE3 batch → 拆句（LLM）→ 拆句解析（代码）→ 批量迭代
  │       └ 迭代内：数据分析 → 图表决策 → 4 JSON 解析 → 图表分支 → 三图
  │                  → 汇总单题结果（拼 answer+图）
  │     → 汇总多题结果（拼多段）→ 回复·批量
  └ ELSE（qa / clarify）→ 闲聊引导（LLM）→ 回复·引导
```

**设计要点：**

| 设计 | 说明 |
|---|---|
| 意图 5 类 → 4 路 | `data_query` / `rag` / `batch` / ELSE（qa+clarify）；官方是 3 路，`batch` 是本项目拓展 |
| 数据分析走子工作流 | 用「工作流作为工具」调 `NL2SQL数据分析`，而不是把节点复制进来 |
| 图表判断用 LLM + JSON 解析 | 判图型输出 `{"output_type","title","data","classify"}` → 4 个 JSON 解析 → 条件分支 |
| 图和文字一起回 | 回复节点同时收 `answer`（含 ```sql / ```table）和 `整合图表.result`（```echarts） |
| 批量 = 迭代里复用同一套 | 拆句 → 迭代（每项跑一遍数据分析+判图型+出图）→ 汇总 |
| 纯 Dify | 前端直接调 Dify `/v1/chat-messages`，没有自建后端在链路里 |

---

## 五、NL2SQL数据分析 节点清单（14 个）

```
用户输入(question)
  ↓
SQL查询所有数据表（information_schema.TABLES，4 张表）
  ↓
代码执行（拆成 table_name_list + 表名→注释字典）
  ↓
迭代（每张表一次）
  ├ SQL查询表结构（information_schema.COLUMNS）
  ├ SQL查询表例子（SELECT * LIMIT 2）
  └ 生成表描述（拼 Markdown：字段表 + 样例）
  ↓
整合表描述（4 段合成一份 schema 文本）
  ↓
生成SQL（LLM，温度 0，只允许 SELECT；时间字段用 order_time）
  ↓
提取SQL（JSON 解析 field=sql）
  ↓
执行SQL（只读账号执行，输出 markdown）
  ↓
总结结果（LLM，温度 0.2，只用查询结果、不出 SQL 术语）
  ↓
打包输出（代码：结论 + ```sql + ```table）
  ↓
Answer（输出 answer / table_md / sql）
```

**为什么先读表结构和样例：**

| 只给表名 | 给字段 + 2 行样例 |
|---|---|
| 模型猜 `orders` 有 `paid_at` | 看到只有 `order_time` |
| 猜金额字段叫 `amount` | 看到 `orders.total_amount`、`order_item.total_price` |
| 猜 `product` 有 `category_id` | 看到只有 `category` 字符串 |

**实测对比**：不传 schema 时 prompt_tokens≈565，生成的 SQL 字段不存在；
传了之后 ≈2877，SQL 正确。

---

## 六、和官方参考 DSL 的差异

本项目参考了官方参考包 `电商智能问数项目_京顺7期.yml`（32 节点）。对齐与差异如下：

| 项 | 官方参考 | 本项目 | 说明 |
|---|---|---|---|
| 插件 | db_query / json_process / echarts | **相同** | 已对齐 |
| 数据库 | `sales_analysis_db` 4 表 | **同一个库、同一套表** | 与讲义一致 |
| 图表字段名 | `pic_type/pic_y/pic_title/pic_x` | `output_type/data/title/classify` | 功能等价，命名不同 |
| 图表提示词 | 15 行极简 | 较长（含 JSON 硬约束与示例） | 我们遇到 LLM 输出未加引号 key，加了约束 |
| 意图分类 | LLM → JSON解析(intent) → 3 路 | LLM 结构化输出 → 5 类 / 4 路 | 多 `batch` 与 `clarify` |
| 迭代内部 | 查表结构 + 查数据 **并行** | 串行三步 | 官方更快，我们更直观 |
| 数据分析调用 | 节点全铺在一个应用 | **子工作流工具调用** | 分层清晰，便于复用 |
| 数据库账号 | `root` | **`mall_ro` 只读** | 纵深防御 |
| 模型 | qwen-plus（通义） | deepseek-v4-flash | 受可用性限制 |

**结论**：功能覆盖 100%，插件层与数据层已和官方对齐，命名与提示词风格保留本项目的加强版本。

---

## 七、复现步骤（从零）

```bash
# 1. 建库导数据（官方 4 表）
mysql < 98-官方数据准备.sql
mysql -e "GRANT SELECT ON sales_analysis_db.* TO 'mall_ro'@'%'; FLUSH PRIVILEGES;"

# 2. 导入应用
Dify → 工作室 → 导入 DSL → NL2SQL数据分析.ifpkg → 数智通-first_chat.ifpkg

# 3. 装插件（按提示）
langgenius/deepseek, langgenius/json_process, langgenius/echarts, junjiem/db_query

# 4. 改数据库连接（4 个节点）
db_host=172.20.0.1, db_user=mall_ro, db_name=sales_analysis_db
（3 条 SQL 里的 schema 也改成 sales_analysis_db）

# 5. 改知识库（1 个节点）
知识检索 → 选「数智通知识库」

# 6. 发布 → 访问 API → 拿 app-xxx 密钥
```

---

## 八、前端怎么调这两个应用

| 应用 | 接口 | 用途 |
|---|---|---|
| 数智通（chatflow） | `POST /v1/chat-messages` | 前端直连；返回文字 + ```echarts / ```sql / ```table / ```sources 块 |
| NL2SQL数据分析（workflow） | `POST /v1/workflows/run` | 单独调试，输入 `{question}`，输出 `{answer, table_md, sql}` |

前端（`frontend/`）用 `src/api.js` 里的 `askWorkflow()` 直接 POST 到 Dify，
解析 `answer` 里的 4 种代码块 → 右侧「图表 / 数据 / SQL / 出处」四个标签。
**没有自建后端参与聊天链路**（`mall-ai/` 仅保留作历史/诊断用，可停）。
