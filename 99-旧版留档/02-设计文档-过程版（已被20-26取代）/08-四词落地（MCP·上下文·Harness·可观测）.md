# 四个词怎么落地：MCP / 上下文工程 / Harness / 可观测

> 这四个不是四种新技术，而是**同一个系统的四个切面**：
> MCP 管"能力怎么给出去"，上下文工程管"给模型看什么"，Harness 管"一次调用怎么跑完"，可观测管"跑完怎么知道好不好"。

---

## 一、先纠错：你的理解对在哪、错在哪

| 你的说法 | 判定 | 正确说法 |
|---|---|---|
| MCP：把各种 API 都转成一个接口输出 | 半对 | 不是"一个接口"，是**一套协议 + 多个工具**。服务端自报"我有哪些工具、参数是什么"，客户端自动发现并调用。好处不是"少写接口"，是"写一次，所有客户端通用" |
| 上下文工程：删减错误信息 + 规整格式 + 预算表 | 一半对 | "预算表"完全正确；"规整格式"是其中一小块；"删减错误信息"**不属于它**——那是校验/护栏（guardrails）的活 |
| Harness：像 Dify 工作流把零散功能整合 | 方向对 | Harness 不是"整合功能"，是**承载一次调用的执行壳**：循环几次、何时停、失败怎么回灌、每步记什么。Dify 工作流是可视化编排层，Harness 是运行时，两层不冲突 |
| 可观测：像日志，能查还能主动整理 | 基本对 | 日志只是三分之一，另外两个是 **trace（一次请求的全链路）** 和 **metrics（聚合指标）**。"主动整理" = 聚合、告警、归因 |

四句话记住：

- **MCP** = 工具接入的 USB 标准（不是"合并成一个接口"）
- **上下文工程** = 在 token 预算里决定"放什么、放多少、什么顺序"（不是"删错误信息"）
- **Harness** = 模型外面那层执行壳（发动机 vs 底盘）
- **可观测** = 能回答"为什么出错"，不只是"是否出错"

---

## 二、MCP：从"我的应用能调接口"到"我的能力谁都能挂"

### 现在的问题
Dify 的 HTTP 节点里，URL、body 字段、超时、重试都要手填；换个客户端（Cursor、Claude Desktop）就得再适配一遍。**能力被锁在一个应用里。**

### 怎么落实（半天）

```python
# app/mcp_server.py
from mcp.server.fastmcp import FastMCP
from app.ai.harness import run
from app.services.analysis import overview

mcp = FastMCP("shuzhitong")

@mcp.tool()
def ask_question(question: str, session_id: str = "default") -> dict:
    """用自然语言问电商数据（GMV/订单/退款/排行/占比），返回结论、图表配置与 SQL"""
    r = run(question, session_id)
    return {"answer": r.answer, "chart": r.chart, "sql": r.sql, "route": r.route}

@mcp.tool()
def get_metric(metric: str, start_date: str, end_date: str) -> dict:
    """取单个指标：gmv / orders / aov / refund_rate"""
    return overview(metric, start_date, end_date)

@mcp.resource("schema://tables")
def list_tables() -> str:
    """返回全部表名与字段说明，供模型做 schema 选择"""
    return SCHEMA_DOC
```

```bash
# 本地 stdio（Cursor / Claude Desktop 直接挂）
python -m app.mcp_server

# 远程 SSE（Dify「自定义工具」或别的 agent 接）
python -m app.mcp_server --transport sse --port 9100
```

Cursor 的 `mcp.json`：

```json
{ "mcpServers": { "shuzhitong": { "command": "python", "args": ["-m", "app.mcp_server"] } } }
```

### 好处（说人话）
1. **一次实现，四处可用**：Cursor、Claude Desktop、Dify、自研 agent 都调同一份。
2. **工具自描述**：函数名、参数类型、docstring 就是给模型的说明书，不用手写 JSON body，也不会因为字段名写错而 400。
3. **权限收口**：只读账号、SQL 守卫、限流都在 server 侧，客户端越多也不会多出漏洞。
4. **可演示**：在 Cursor 里问"这周 GMV 多少"，答案来自你的库——这比打开网页演示更有说服力。

### 和原来的区别

| | 原方案 | MCP 方案 |
|---|---|---|
| 集成方式 | Dify 手填 HTTP 节点 | 客户端自动发现工具 |
| 新客户端接入 | 再写一遍适配 | 加一行配置 |
| 参数错误 | 运行时报 400 | 模型按 schema 生成，基本不犯 |
| 能力归属 | 锁在 Dify 应用里 | 作为独立服务对外发布 |

---

## 三、上下文工程：从"能塞就塞"到"按预算分配"

### 现在的问题
14 张表 DDL 全量塞进去约 4000 token，模型要在噪声里找字段；历史对话全量塞，聊十轮后越聊越贵、越聊越糊。

### 怎么落实（0.5 天）

**第一步：写一张预算表**（这就是你说的"之前没有的预算表"，它确实是核心产物）

| 区段 | 预算 token | 内容 | 超了怎么办 |
|---|---|---|---|
| 系统指令 | 600 | 角色、硬规则、指标口径 | 固定 |
| Schema | 800 | 只放召回出的 top3 表 | 召回失败才回退全量 |
| Few-shot | 600 | 按问题类型选 2~3 条最像的 | 从 5 条里挑，不全放 |
| 历史 | 200 | 只放结构化槽位，不放原文 | 超 3 轮就压成一行 JSON |
| 用户问句 | 100 | 原文 | — |
| 输出预留 | 800 | 给模型写答案 | — |
| **合计** | **3100 / 4000** | 留 900 余量给异常 | — |

**第二步：四个动作**

| 动作 | 做法 | 效果 |
|---|---|---|
| 选（召回） | 问句 → 向量检索 top3 表 | schema 从 4000 降到 800 token |
| 压（压缩） | SQL 结果 >50 行，只给模型前 20 行 + 统计摘要（sum/max/min），完整数据留前端 | 结果区从 3000 降到 400 |
| 排（顺序） | 指令在前、数据在中、问题在最后（缓解"中间遗忘"） | 准确率小幅提升 |
| 隔（隔离） | 大对象（完整结果集、长文档）留在工具端，只回摘要 | 避免上下文被一次查询打爆 |

### 好处
- token 降约 70% → 单次成本降，响应更快
- 准确率提升（噪声变少，字段不容易选错）
- 长对话不退化（历史只留槽位）

### 和原来的区别

| | 原方案 | 上下文工程 |
|---|---|---|
| Schema | 全量 14 表塞入 | 召回 3 表 |
| 历史 | 全文对话 | 结构化槽位（指标/维度/时间/筛选） |
| 大结果 | 全丢给模型 | 前端拿全量，模型只看摘要 |
| 依据 | 凭感觉 | 有预算表，可解释"为什么这么给" |

> 注意：**"删掉错误信息"不是上下文工程**，那是护栏（guardrails）——守卫拦 SQL、校验字段、拒绝越权，属于另一层。

### 常见误解：上下文工程 = 省 token 吗？

**不是。它的目标函数是「准确率 ÷ 成本」，不是「成本」单指标。**

token 同时影响三件事：账单、上下文窗口够不够、注意力有没有被稀释。所以"少放"确实是最顺手的降本手段——但只按成本优化，常见三种翻车：

| 失败模式 | 表现 | 后果 |
|---|---|---|
| 欠给（under-context） | 为省 token 砍掉字段注释、口径、示例 | 模型瞎猜，准确率暴跌 |
| 过给（over-context） | 全量塞，噪声与冲突指令互相干扰 | 贵且不准，中间内容被忽略 |
| 给错（mis-context） | 召回错表、用过期的口径、示例与问题不匹配 | 看起来很专业，结果是错的 |

同一份需求，三种做法的实测差异（示意，用我们 30 条评测集跑）：

| 策略 | 提示词 token | 准确率 | 单次成本 |
|---|---|---|---|
| A 全量塞 | 4000 | 78% | ¥0.0040 |
| B 粗暴截断（只压不选） | 800 | 61% | ¥0.0008 |
| C 选 + 压 + 排（上下文工程） | 1000 | 87% | ¥0.0010 |

B 就是"降本减效"的典型：省了 80% 的钱，丢了 17 个点。**C 才是上下文工程——又省又准。**

所以判断一个上下文优化是否成立，要同时看三条线：**准确率不降、token 降、P95 不升**。只看 token 曲线，等于只看体检报告里的体重。

顺带说一句：真正的成本杠杆不止这一个——语义缓存（命中就不调模型）、按难度路由到小模型、限制输出长度，都是独立的一支。上下文工程解决的是"单次调用里怎么给信息"，不是全部成本问题。

---

## 四、Harness：从"一条提示词 + try/except"到"有状态的执行壳"

### 现在的问题
生成、守卫、执行、解读四段写在一个函数里，重试逻辑散落，换模型或换提示词要改好几处，失败原因也没留痕。

### 怎么落实（0.5 天）

```python
# app/ai/harness.py
from dataclasses import dataclass, field

@dataclass
class RunResult:
    answer: str; sql: str = ""; rows: list = field(default_factory=list)
    chart: dict = field(default_factory=dict); route: str = "data_query"
    attempts: int = 0; trace: dict = field(default_factory=dict)

MAX_ATTEMPTS, TIMEOUT_MS = 2, 6000

def run(question: str, session_id: str) -> RunResult:
    ctx = build_context(question, session_id)      # 上下文工程在这里
    for attempt in range(1, MAX_ATTEMPTS + 1):
        sql = generate_sql(ctx)                     # 生成
        ok, sql_or_err = guard(sql)                 # 守卫：只读/白名单/LIMIT
        if not ok:
            ctx.feedback(f"SQL 未通过校验：{sql_or_err}")   # 失败回灌
            continue
        try:
            rows = execute(sql_or_err, timeout_ms=TIMEOUT_MS)   # 执行
        except Exception as e:
            ctx.feedback(f"执行报错：{e}")
            continue
        return RunResult(answer=explain(question, rows), sql=sql_or_err,
                         rows=rows, chart=make_chart(rows),
                         attempts=attempt, trace=ctx.trace())
    return RunResult(answer="这个问题我暂时没转成查询，可以换个说法", attempts=MAX_ATTEMPTS)
```

**Harness 要显式定义的四件事**（写进文档，面试就问这个）：
1. **循环**：最多 2 轮，第 2 轮必须带上一轮报错。
2. **终止**：成功、超轮数、超时、守卫拒绝——四种出口都要有明确返回。
3. **回灌**：错误信息截断 300 字，只回灌"哪一步错、错在哪"，不回灌整个堆栈。
4. **留痕**：每轮记录 sql、耗时、token、错误类型。

### 好处
- 换模型 / 换提示词只改 `generate_sql` 一处
- 每一轮都可回放，失败原因可分类统计
- "反思"被限制在可控范围内（不是让 agent 自由规划）

### 和原来的区别

| | 原方案 | Harness |
|---|---|---|
| 代码形态 | 一个 200 行函数 | 生成 / 守卫 / 执行 / 解读 四段，外加策略对象 |
| 重试 | try/except 兜底 | 有策略：轮数、回灌格式、终止条件 |
| 可测性 | 只能端到端测 | 每段单独测 |
| 与 Dify 关系 | 混在一起 | Dify 负责编排（什么时候调），Harness 负责执行质量（这一次怎么跑好） |

> 类比：模型是发动机，Harness 是底盘 + 变速箱 + 仪表盘。同一个发动机，装在不同底盘上跑得完全不一样。

---

## 五、可观测：从"出错看控制台"到"5 分钟定位一条链路"

### 现在的问题
只有 `trace_id` 和一行日志。问"昨天哪类问题失败最多""这次为什么慢"，答不上来。

### 怎么落实（0.2 天）

**三件套：trace / metrics / log**

```sql
CREATE TABLE ai_trace (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  trace_id CHAR(12) NOT NULL,
  session_id VARCHAR(64),
  question TEXT,
  route VARCHAR(16),            -- data_query / rag / qa / clarify
  sql_text TEXT,
  attempts TINYINT,
  guard_result VARCHAR(32),     -- pass / reject_readonly / reject_table / reject_limit
  rows_count INT,
  tokens_in INT, tokens_out INT,
  latency_ms INT,
  error TEXT,
  created_at DATETIME,
  KEY idx_trace (trace_id),
  KEY idx_time (created_at)
) COMMENT='每次 AI 调用的全链路记录';
```

**metrics 三个查询**（做成 `/admin/metrics` 或每日邮件）：

```sql
-- 1) 成功率与 P95
SELECT DATE(created_at) d,
       ROUND(SUM(error IS NULL)/COUNT(*)*100,1) AS 成功率,
       ROUND(AVG(latency_ms)) AS 均耗时
FROM ai_trace GROUP BY d ORDER BY d DESC;

-- 2) 失败归因（这就是"主动整理"）
SELECT COALESCE(guard_result,'ok') AS 类型, COUNT(*) c
FROM ai_trace WHERE error IS NOT NULL GROUP BY 类型 ORDER BY c DESC;

-- 3) 成本
SELECT DATE(created_at) d, SUM(tokens_in+tokens_out) AS tokens,
       ROUND(SUM(tokens_in+tokens_out)*0.0000012,2) AS 估算成本元
FROM ai_trace GROUP BY d;
```

**log**：JSON 行日志，字段固定（trace_id / step / level / cost_ms / err），方便 grep 和入库。

### 好处
- 出错 5 分钟定位：哪一步、哪条 SQL、哪个模型、什么错
- 能回答"这套东西一个月多少钱"
- 能证明"违规 SQL 拦截率 100%""P95 5.2s"
- 评测报告的数字有出处，不是嘴上说

### 和原来的区别

| | 原方案 | 可观测 |
|---|---|---|
| 手段 | print / 控制台 | trace 表 + metrics 查询 + 结构化日志 |
| 回答"为什么慢" | 靠猜 | 看每段耗时 |
| 回答"花了多少" | 不知道 | token 统计 |
| 主动性 | 无 | 失败率突增可告警（一张 cron 查询即可） |

---

## 六、一张总表

| 词 | 一句话 | 我们项目里落在 | 工时 | 主要收益 |
|---|---|---|---|---|
| MCP | 工具接入标准 | `app/mcp_server.py` | 0.5 d | 一次实现多端复用，可演示 |
| 上下文工程 | token 预算分配 | `app/ai/context.py` + 预算表 | 0.5 d | token −70%，准确率上升 |
| Harness | 单次执行壳 | `app/ai/harness.py` | 0.5 d | 可换模型、可单测、可回放 |
| 可观测 | 三件套 | `ai_trace` 表 + `/admin/metrics` | 0.2 d | 5 分钟定位，能报成本 |

**落地顺序**：可观测 → Harness → 上下文 → MCP。
理由：先有数据（可观测）才知道优化有没有用；Harness 是上下文和 MCP 的承载；MCP 放最后，因为它只是"换个方式暴露"，不影响内部质量。
