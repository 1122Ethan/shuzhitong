# 数智通 · 基于 Dify 的电商智能分析系统

> **给不会写 SQL 的人用的电商数据分析助手。**
> 一句话提问 → 自动判断要「数据」还是「知识」→ 查库 / 查文档 → 图表 + 结论 + 明细表 + SQL + 出处。

---

## 效果截图

**主界面（空状态 + 快捷问题 + 输入框）**

![主界面](docs/images/01-home.png)

**按天的GMV趋势：左侧结论 + 右侧折线图**

![趋势图](docs/images/02-trend.png)

**同一回答的三个标签：数据（明细表）、SQL、出处**

| 数据 | SQL |
|---|---|
| ![明细表](docs/images/03-trend-data.png) | ![SQL](docs/images/04-trend-sql.png) |

**销量前10的商品（柱状图）**

![柱状图](docs/images/05-bar.png)

**各品类销售占比（饼图）· 各城市销售额对比（柱状图）**

| 饼图 | 城市对比 |
|---|---|
| ![饼图](docs/images/11-pie.png) | ![城市对比](docs/images/10-city-bar.png) |

**知识问答的出处（退款规则 → 03-业务规则.md；商品卖点 → PDF）**

| 规则出处 | 商品出处 |
|---|---|
| ![规则出处](docs/images/12-sources-rules.png) | ![商品出处](docs/images/13-sources-product.png) |

**Dify 原生界面（iframe 嵌入官方 Web App）**

![原生界面](docs/images/14-native.png)

**Dify 工作流（数智通 4 路分支；NL2SQL 子工作流）**

![数智通工作流](docs/images/15-dify-workflow.png)

![NL2SQL工作流](docs/images/16-nl2sql-workflow.png)

**知识库：9 篇文档 / 召回测试 / 混合检索 + Rerank**

| 文档列表 | 召回测试 | 检索设置 |
|---|---|---|
| ![文档](docs/images/17-kb-docs.png) | ![召回](docs/images/18-kb-recall-product.png) | ![设置](docs/images/20-kb-settings.png) |

> 更早版本的截图留在 `docs/images/legacy-*.png`。

---

## 先看这个：哪些是官方教材的，哪些是本项目拓展的

> 官方教材：`就业班学习资料3/01-讲义/⑦ [项目] Dify电商智析系统/`
> （01-MySQL_数据准备 … 08-项目总结，共 8 讲 + 附录）
> 本项目在**官方流程的基础上**实现、扩展并补齐了前后端与测试。

| 模块 | 官方教材 | 本项目（官方原样） | 本项目**拓展** |
|---|---|---|---|
| **数据** | 01：建 `sales_analysis_db`，4 张表 | 同库同表同样例数据（user 120 / product 120 / orders 150 / order_item 305） | 只读账号 `mall_ro`（官方用 root）；数据时间范围 2025-01-01 ~ 2026-04-01 |
| **知识库** | 03：4 份商品说明 PDF | 4 份 PDF 原样收入 | **+5 篇 md**（表结构说明 / 指标口径 / 业务规则 / 常见问法映射 / 拒答清单）；分段 `\n\n` 且不替换换行；**混合检索 + bge-reranker-v2-m3**；01 里加「字段速查」问答段；召回测试 |
| **NL2SQL** | 04：13 节点（迭代读 schema → 生成 SQL → 执行 → 总结） | 同样的 13 节点流程 | **+打包输出**节点（把结论 + SQL + 明细表拼成一段 answer）；时间字段改用 `order_time`；只生成 SELECT |
| **图表** | 05：ECharts 三图 | 三图（line/bar/pie） | 判图型改为**结构化 JSON**（`output_type/title/data/classify`）→ 4 个 JSON 解析 → 条件分支；单值问题不出图 |
| **意图分类** | 06：LLM 分类，3 路 | LLM 意图识别 | **5 类**（data_query / rag / batch / qa / clarify）→ **4 路**，新增 `batch` 与引导分支；结构化输出，温度 0 |
| **回复** | 02：直接回复 | 直接回复 | 回复里带 ```echarts / ```sql / ```table / ```sources 四种块，前端分标签展示 |
| **发布** | 07：Web App / 嵌入 / API / DSL | 发布为 Web App、可嵌入、可导出 DSL | **自研 Vue3 前端**直连 Dify `/v1/chat-messages`，右侧「图表 / 数据 / SQL / 出处」四标签；顶栏「Dify 原生界面」iframe 嵌入官方 Web App |
| **批量多图** | — | — | **拆句 LLM → 迭代**（每个子问题跑一遍 NL2SQL+判图型+出图）→ 汇总 → 多图 |
| **引导** | — | — | ELSE 分支：打招呼 / 问得模糊 / 无关问题 → 给可复制的示例问句 |
| **可追溯** | — | — | 每条回答都带 SQL、明细表、出处（`sources`） |

**简单记忆**：
- **官方给的是「单条链路」**：4 表数据 → 知识库 → NL2SQL → 出图 → 意图分类 → 发布。
- **本项目做的是「把它变成能用的产品」**：5 类意图 / 4 路、批量多图、四标签前端、出处、只读账号、引导与兜底。

---

## 核心能力

### 1. 意图识别（5 类 → 4 路）

```
用户提问
  ↓ 意图识别（LLM 结构化输出 intent，温度 0）
CASE1 data_query → NL2SQL 子工作流 → 判图型 → 图表 → 回复（文字+图+SQL+表）
CASE2 rag        → 问题改写 → 知识检索 → 提取出处 → 知识问答 → 回复（文字+出处）
CASE3 batch      → 拆句 → 批量迭代 → 汇总 → 回复（多段、多图）
ELSE  qa/clarify → 闲聊引导 → 回复（示例问句）
```

### 2. NL2SQL（官方 04 流程）

```
用户问题 → 查 information_schema 拿表清单 → 迭代每张表（字段 + 2 行样例 + 表描述）
        → 整合 schema → LLM 生成 SELECT（温度 0）→ 提取 SQL → 只读账号执行
        → LLM 总结 → 打包输出（结论 + ```sql + ```table）
```

### 3. 图表（官方 05 + 拓展）

- LLM 判图型输出 JSON：`{"output_type":"line|bar|pie|\"\", "title":"…", "data":"a;b", "classify":"x;y"}`
- 4 个 JSON 解析节点各取一个字段 → 条件分支 → ECharts 节点 → 整合图输出
- **只有 1 条数据 / 分类为空 → 不出图**（`output_type` 为空，走 ELSE）

### 4. RAG 知识库

- 9 篇文档：5 篇规则 md + 4 份商品 PDF
- 高质量索引，Embedding `BAAI/bge-m3`
- 检索：**混合检索 + Rerank（bge-reranker-v2-m3）**，TopK 5
- 回答带出处（`sources` 块 → 前端「出处」标签）

### 5. 批量多图（拓展）

```
「把GMV趋势和品类占比都发我」
      ↓ 拆句 LLM（补全维度、每行一条）
  按天的GMV趋势 / 各品类销售占比
      ↓ 批量迭代（每项：NL2SQL → 判图型 → 出图 → 汇总单题结果）
      ↓ 汇总多题结果
  左侧文字 + 右侧两张图、两条 SQL、两张表
```

### 6. 前端（纯 Dify 渲染）

- `04-项目代码/frontend`：Vue3 + Vite + ECharts
- 直连 Dify `/v1/chat-messages`（`src/api.js`）
- 解析 answer 中的 4 种代码块 → 右侧四个标签（图表 / 数据 / SQL / 出处）
- 聊天区与结果区各自滚动；图表随容器尺寸自适应

---

## 快速开始（别人拿到怎么跑起来）

### 1. 准备数据库

```bash
# 官方 4 表 + 样例数据
mysql < 04-项目代码/sql/98-官方数据准备.sql

# 只读账号授权
mysql -e "GRANT SELECT ON sales_analysis_db.* TO 'mall_ro'@'%'; FLUSH PRIVILEGES;"
```

### 2. 导入 Dify 应用

```
Dify → 工作室 → 导入 DSL
  1) 04-项目代码/dify/NL2SQL数据分析.ifpkg
  2) 04-项目代码/dify/数智通-first_chat.ifpkg
按提示安装插件：langgenius/deepseek、json_process、echarts、junjiem/db_query
```

### 3. 建知识库（DSL 不含知识库，要自己建一次）

```
Dify → 知识库 → 创建「数智通知识库」
上传 03-服务器部署/知识库/ 里的 9 个文件（5 md + 4 PDF）
分段：\n\n，最大 1024 / 重叠 50，取消勾选「替换换行」
索引：高质量，Embedding BAAI/bge-m3
检索：混合检索 + Rerank（bge-reranker-v2-m3），TopK 5
```

### 4. 改连接

- NL2SQL 的 4 个数据库节点：`db_host=172.20.0.1`、`db_name=sales_analysis_db`、`db_user=mall_ro`
- 3 条 SQL 里的 schema 改成 `sales_analysis_db`
- 数智通 → `知识检索` 节点 → 选刚建的知识库

### 5. 启动前端

```bash
cd 04-项目代码/frontend
npm install
npm run dev     # 或 build 后用 nginx 发布
```

> 前端 `src/api.js` 里有 Dify 地址与 App Key，换成你自己的。

---

## 目录结构

```
├── 00-从这里开始.md          ← 第一次看这个：目录地图 + 官方/拓展
├── 01-给AI的提示词/          驱动 AI 写代码的提示词（v1→v2→v3 演进）
├── 02-设计文档/             设计文档 + 验证矩阵 + 评测 + 踩坑 + 答辩
├── 03-服务器部署/           部署/运维文档 + 知识库 9 个源文件
├── 04-项目代码/
│   ├── dify/               两个应用 DSL（ifpkg + yaml）+ README
│   ├── frontend/           Vue3 前端（纯 Dify 渲染）
│   ├── mall-ai/            早期后端（现不在聊天链路，可停用）
│   └── sql/                98-官方数据准备.sql / 99-迁移脚本
├── 05-图表/                 架构图
├── 06-代码学习/             逐步讲解 + 练习骨架
└── docs/images/             界面截图
```

---

## 架构

```
浏览器 ──→ 自研前端 :8081 ──→ Dify /v1/chat-messages ──→ 数智通（Chatflow）
                                                          ├ 意图识别
                                                          ├ NL2SQL 子工作流（读 sales_analysis_db）
                                                          ├ 知识库检索（数智通知识库）
                                                          ├ 批量迭代
                                                          └ 引导
Dify 工作流也可单独在 :8080 的 Web App 使用（前端「Dify 原生界面」即嵌它）
```

**注意**：聊天链路里没有自建后端。`mall-ai/` 是早期版本，留作参考与学习材料。

---

## 评测与验收

**核心问句（8 条）**

| 问句 | 期望 |
|---|---|
| 按天的GMV趋势 | 折线图 + SQL + 表 |
| 销量前10的商品 | 柱状图 |
| 各品类销售占比 | 饼图 |
| 各城市销售额对比 | 柱状图 |
| 把GMV趋势和品类占比都发我 | 两张图（批量） |
| 退款规则是什么 | 文字 + 出处 |
| iPhone 15 Pro 有什么卖点 | 文字 + 出处（PDF） |
| 你好 | 引导 + 示例问句 |

**召回测试（知识库）**

| 问句 | Top1 分数 |
|---|---|
| GMV 怎么算 | 1.00 |
| 退款规则是什么 | 0.97 |
| iPhone 15 Pro 有什么卖点 | 1.00 |
| 表结构是什么 | 0.88 |
| 退款率是多少 | **0.11（正确低分：库里没有退款数据）** |

---

## 已知局限

- 官方 4 表**没有 refund / inventory / brand / payment / behavior_log / review**，所以「退款率」「库存」「品牌」等问题查不到，系统会说明而不是编造。
- 数据是课程样例（2025-01 ~ 2026-04），按当前日期问「近30天」会为空 → 示例统一用「按天的GMV趋势」。
- 图表为前端 ECharts 渲染，Dify 端只给 echarts 配置文本。
- 纯 Dify 模式下没有 SQL AST 守卫，只有「只读账号 + 提示词只许 SELECT」。

---

## License

MIT
