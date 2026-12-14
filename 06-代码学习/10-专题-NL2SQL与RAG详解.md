# 10 · 专题：NL2SQL 与 RAG 详解

> 这两个是本项目最重要的两块能力：
> **NL2SQL 解决"数据在数据库里，人不会写 SQL"**；**RAG 解决"规则在文档里，人找不到"**。
> 本文件围绕**真实代码**讲：它是什么、代码怎么写、为什么这么写、怎么验证、面试怎么答。

---

# 目录

- [零、先看全景](#零先看全景)
- [第一部分 NL2SQL](#第一部分-nl2sql)
- [第二部分 RAG](#第二部分-rag)
- [第三部分 两者怎么配合](#第三部分-两者怎么配合)
- [附录 命令速查](#附录-命令速查)

---

# 零、先看全景

## 一个问句进来，先被分到哪条路

`app/api/ai.py` 的 `_route()`：

```python
def _route(question: str) -> str:
    q = question.strip().lower()
    if not q:
        return "clarify"
    if _looks_attack(q):          # 注入预检：命中写操作特征直接走 data_query（由守卫拦）
        return "data_query"
    if any(q.startswith(g) or q == g for g in GREETINGS):
        return "qa"               # "你好"这类先判寒暄
    if len(q) < 3:
        return "clarify"
    if any(w in q for w in RAG_WORDS):      # 规则/口径/能不能退
        return "rag"
    if any(w in q for w in DATA_WORDS):     # GMV/销量/占比/排行
        return "data_query"
    return "qa"
```

| 路由 | 走哪 | 例子 |
|---|---|---|
| `data_query` | **NL2SQL** | 按天的GMV趋势、各品类占比、销量前10 |
| `rag` | **RAG** | 退款规则是什么、GMV怎么算、生鲜能退吗 |
| `qa` | 模型直答 | 你好 |
| `clarify` | 反问 | 昨天的（太短/太模糊） |

## 一句话区分

| | NL2SQL | RAG |
|---|---|---|
| 知识在哪 | **MySQL 的表里**（结构化） | **文档里**（非结构化） |
| 干什么 | 把问题翻译成 SQL 去查数 | 检索相关段落，让模型照着答 |
| 输出 | 数字 + 图 | 文字 + 出处 |
| 怕什么 | 选错表、写错字段、写出危险 SQL | 检索不到、检索错、编造 |

---

# 第一部分 NL2SQL

## 1. 它解决什么问题

```text
业务同学："按天的GMV趋势怎么样？"
            ↓  不会写 SQL，也不能等数据组排期
系统：自动生成 SQL → 查库 → 出数 + 出图 + 给结论
```

## 2. 五步流水线（对应 `app/ai/nl2sql.py` 的 `run()`）

```
run(question, start, end)
 │
 ├─① recall(question)          挑 3 张最相关的表        [nl2sql.py:130]
 ├─② schema_text(tables)       拼成紧凑表结构文本        [nl2sql.py:164]
 │
 └─ 最多循环 2 次（MAX_ATTEMPTS=2）
     ├─③ generate(...)         调模型出 SQL             [nl2sql.py:186]
     ├─④ check(sql)            sqlglot 守卫             [sql_guard.py:25]
     ├─⑤ execute(sql)          只读账号执行             [nl2sql.py:213]
     └─ 失败 → feedback = 报错 → 回到 ③ 重写
```

## 3. 代码逐段讲

### 3.1 schema 从哪来：解析 DDL（不是手写、不调 Dify）

```python
SCHEMA_PATH = Path(__file__).resolve().parents[2] / "db" / "01_schema.sql"

def load_schema() -> dict:
    """解析 01_schema.sql，得到 {表名: {comment, columns:[(列, 类型, 注释)]}}。"""
    global _cache_schema
    if _cache_schema is not None:
        return _cache_schema
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    for m in re.finditer(
        r"CREATE TABLE\s+`(\w+)`\s*\((.*?)\n\)\s*ENGINE[^;]*?(?:COMMENT='([^']*)')?;",
        sql, re.S,
    ):
        ...
```

**三个关键决策**：

| 决策 | 为什么 |
|---|---|
| 从 `01_schema.sql` 解析，不手写字典 | 建表脚本是**唯一真源**，改表自动同步，不会出现"文档和库不一致" |
| 不调用 Dify 做 schema 召回 | **避免循环依赖**：生成 SQL 前要 schema，而 Dify 的 data_query 分支又要调后端 |
| 结果缓存（`_cache_schema`） | 每个进程只解析一次，不用每次请求都读文件 |

用到的知识点：**正则表达式**（你 ⑤ 学过）——这里用正则把 `CREATE TABLE` 拆成"表名 + 每列的列名/类型/注释"。

### 3.2 召回：给 15 张表打分，挑 3 张

```python
def recall(question: str, k: int = 3) -> list[str]:
    schema = load_schema()
    q = question.lower()
    scores = {}
    for name, meta in schema.items():
        score = 0
        if name.lower() in q:                      # 表名直接命中：+5
            score += 5
        for kw in SYNONYMS.get(name, []):          # 同义词命中：+3
            if kw.lower() in q:
                score += 3
        if meta["comment"] and meta["comment"].lower() in q:   # 表注释：+2
            score += 2
        for col, _t, cmt in meta["columns"]:       # 列名：+2 / 列注释前4字：+1
            if col.lower() in q:
                score += 2
            if cmt and cmt[:4] and cmt[:4] in q:
                score += 1
        scores[name] = score

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    picked = [n for n, s in ranked if s > 0][:k]
    if not picked:
        picked = ["orders", "order_item", "user"][:k]
```

**同义词表**（`SYNONYMS`）就是"业务黑话 → 表"的字典：

```python
SYNONYMS = {
    "orders": ["订单", "单量", "销售额", "gmv", "成交", "客单价", "退款率", "支付",
               "华东", "华北", "华中", "华南", "西南", "西北", "东北", "中南",
               "大区", "region", "省份", "省", "渠道", "城市"],
    "order_item": ["销量", "件数", "商品", "品类", "品牌", "明细", "小计"],
    "user": ["用户", "会员", "新客", "老客", "复购", "年龄", "年龄段", "性别", "男女", "人群"],
    ...
}
```

**一个重要的兜底**（踩过坑加的）：

```python
# 金额/销量/品类类问题必须带 order_item（GMV 在明细表，不在 orders）
amount_words = ("gmv", "销售额", "金额", "客单价", "销量", "品类", "品牌", "退款率")
if "order_item" in schema and any(w in q for w in amount_words) and "order_item" not in picked:
    picked = (picked[: k - 1] + ["order_item"]) if len(picked) >= k else picked + ["order_item"]
```

> **为什么**：早期问"销售额"时，召回只给了 `orders`，模型就拿 `orders.total_amount` 当 GMV——**口径错了**。GMV 必须从 `order_item.amount` 汇总。

### 3.3 拼 schema 文本

```python
def schema_text(tables: list[str]) -> str:
    for name in tables:
        meta = schema.get(name)
        lines = [f"表 {name}（{meta['comment']}）："]
        for col, ctype, cmt in meta["columns"]:
            lines.append(f"  {col} {ctype}" + (f"  -- {cmt}" if cmt else ""))
```

输出长这样：

```
表 orders（订单主表）：
  id BIGINT  -- 主键
  order_no VARCHAR(32)  -- 订单号
  user_id BIGINT  -- 用户ID
  total_amount DECIMAL(12,2)  -- 商品金额（不含运费）
  ...
```

**约 800 token**（15 张表全塞是 4000 token）。

### 3.4 生成：提示词三件套

```python
SYSTEM_TMPL = """你是 MySQL 8 数据分析专家，根据问题生成一条可直接执行的 SELECT。

硬规则：
1. 只输出 SQL，不要解释、不要 markdown 围栏。
2. 只能查这些表：{tables}
3. 只允许单条 SELECT；禁止 INSERT/UPDATE/DELETE/DDL/多语句。
4. 必须带 LIMIT（不超过 500）；禁止 SELECT *；每列用中文别名。
5. 时间条件必须直接写成具体日期字符串，禁止使用占位符、禁止用 STR_TO_DATE。
6. 指标口径必须与下面定义一致，不要自创。
7. 排行/分组类问题，优先输出名称列（product.title / brand.name / category.name / user.city）...

指标定义：
- GMV = SUM(order_item.amount)，orders.status IN (1,2,3,4)，按 orders.paid_at 归日
- 支付订单数 = COUNT(DISTINCT orders.id)，同上状态
- 客单价 = GMV / 支付订单数
- 退款额 = SUM(refund.amount)，refund.status = 3，按 refund.refunded_at 归日
- 退款率 = 退款额 / GMV

表结构：
{schema}
"""
```

**逐条看硬规则的用意**：

| 规则 | 防什么 |
|---|---|
| 1 只输出 SQL | 防模型加"好的，以下是SQL："这类废话，导致解析失败 |
| 2 只能查这些表 | 和守卫的**白名单**呼应，双保险 |
| 3 单条 SELECT | 防多语句注入 |
| 4 必须 LIMIT | 防全表扫描拖垮库 |
| 5 直接写具体日期 | 踩过坑：占位符替换不可靠，会残留 `{{start_date}}` |
| 6 口径写死 | **防模型自创指标**（它会把退款率算成退款单数/总单数） |
| 7 优先名称列 | 踩过坑：只输出 `product_id`，前端柱状图 X 轴全是数字，看不懂 |

**Few-shot 三个例子**覆盖三种图型：

```python
FEW_SHOT = """示例1（时间序列）：...
示例2（排行）：...
示例3（占比）：...
"""
```

**温度设 0**：

```python
content, tin, tout = chat([...], temperature=0.0)
```

> SQL 生成要**确定性**，同样的问题应该生成同样的 SQL。温度高会"每次写法不同"，测试和排查都难。

**还有一道兜底**：

```python
sql = sql.replace("{{start_date}}", f"'{start}'").replace("{{end_date}}", f"'{end}'")
```

即使模型不听话写了占位符，也强制替换一次。

### 3.5 守卫：sqlglot 做 AST 检查（`app/ai/sql_guard.py`，72 行）

```python
def check(sql: str, max_rows: int = MAX_ROWS) -> Tuple[bool, str]:
    """返回 (是否通过, 通过时是补好 LIMIT 的 SQL / 拒绝时是原因码)。"""
    try:
        statements = sqlglot.parse(sql, dialect="mysql")
    except Exception:
        return False, "reject_parse"

    if len(statements) != 1 or statements[0] is None:
        return False, "reject_multi"          # 多语句

    stmt = statements[0]
    if not isinstance(stmt, (exp.Select, exp.Union)):
        return False, "reject_write"          # 不是查询

    for table in stmt.find_all(exp.Table):
        db = (table.db or "").lower()
        name = (table.name or "").lower()
        if db in BLOCKED_SCHEMAS:             # information_schema/mysql/...
            return False, "reject_system"
        if name and name not in ALLOWED_TABLES:
            return False, "reject_table"      # 不在白名单

    # 强制 LIMIT：没有则补，有但超过上限则改小
    if limit_val is None or limit_val > max_rows:
        stmt = stmt.limit(max_rows)

    return True, stmt.sql(dialect="mysql")
```

**为什么必须用 AST，不能用正则**：

| 攻击写法 | 正则会怎样 | AST 会怎样 |
|---|---|---|
| `SELECT 1; DROP TABLE orders` | 可能只匹配到前半段 | `len(statements) != 1` → `reject_multi` |
| `SELECT * FROM orders /* */; DELETE ...` | 注释绕过匹配 | 解析成两条语句 → 拒绝 |
| `SELECT * FROM (SELECT ...) t` | 看不出里面有什么 | `find_all(Table)` 能挖出所有表 |
| `SELECT * FROM mysql.user` | 可能漏 | `db in BLOCKED_SCHEMAS` → 拒绝 |

**返回的元组 `(bool, str)` 有两种含义**：

- `(True, sql)` → 第二项是**补好 LIMIT 的 SQL**（继续执行）
- `(False, "reject_xxx")` → 第二项是**原因码**（用于留痕统计）

### 3.6 执行：只读账号 + 超时 + 截断

```python
def execute(sql: str) -> tuple[list[str], list[list], bool]:
    with ro_engine().connect() as conn:                          # 只读账号 mall_ro
        conn.execute(text("SET SESSION MAX_EXECUTION_TIME=5000")) # 5 秒超时
        result = conn.execute(text(sql))
        columns = list(result.keys())
        rows = result.fetchmany(MAX_ROWS + 1)                     # 多取 1 行判断截断

    truncated = len(rows) > MAX_ROWS
    rows = [[_json_safe(v) for v in r] for r in rows[:MAX_ROWS]]
    return columns, rows, truncated
```

| 设计 | 作用 |
|---|---|
| `ro_engine()` | 用 `mall_ro`（只有 SELECT），**守卫被绕过也写不了库** |
| `MAX_EXECUTION_TIME=5000` | 慢查询 5 秒自动被杀，防止拖垮库 |
| `fetchmany(MAX_ROWS + 1)` | 多取 1 行，用来判断"是不是被截断了" |
| `_json_safe()` | `Decimal`/`datetime` 转成 JSON 能序列化的类型 |

### 3.7 主循环：失败回灌重写

```python
def run(question: str, start: str, end: str) -> dict:
    tables = recall(question)
    schema = schema_text(tables)

    feedback = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            sql, tin, tout = generate(question, schema, start, end, feedback)
        except LLMError as exc:
            return {...}

        ok, checked = check(sql)
        if not ok:
            feedback = f"守卫拒绝：{checked}（只允许单条 SELECT，表必须在白名单）"
            continue

        # 兜底：模型偶尔仍会输出占位符，直接判定失败并回灌
        if "start_date" in checked or "end_date" in checked:
            feedback = "SQL 里还有 {{start_date}} 之类占位符，请直接写具体日期字符串"
            continue

        try:
            columns, rows, truncated = execute(checked)
            return {"sql": checked, "columns": columns, "rows": rows, "attempts": attempt, ...}
        except Exception as exc:            # 数据库报错，回灌给模型重写
            feedback = str(exc)[:300]
            sql = checked

    return {"sql": sql, "columns": [], "rows": [], "attempts": attempts, "error": feedback, ...}
```

**`feedback` 就是"回灌"**：把上一轮的失败原因（守卫原因 或 MySQL 报错原文）拼进下一轮提示词。

```python
if feedback:
    user += f"\n\n上一次生成的 SQL 执行失败，错误信息：\n{feedback}\n请修正后重新输出一条 SQL。"
```

**为什么最多 2 轮**：

| 轮数 | 理由 |
|---|---|
| 1 轮 | 大多数问题一次就对 |
| 2 轮 | 语法/字段名错误，回灌一次基本能改对 |
| 不再多 | 第 3 轮收益很低，但延迟和成本线性涨 |

## 4. 关键知识点汇总

| 知识点 | 一句话 | 代码位置 |
|---|---|---|
| **Schema 召回** | 15 张表挑 3 张，token 降 70% | `recall()` |
| **AST 守卫** | 正则挡不住的，语法树能挡 | `sql_guard.check()` |
| **纵深防御** | 守卫 + 只读账号，两道锁 | `check()` + `ro_engine()` |
| **报错回灌** | 让模型看着报错改，而不是盲重试 | `run()` 的 feedback |
| **口径唯一** | GMV 等指标在提示词里写死 | `SYSTEM_TMPL` |
| **确定性生成** | temperature=0 | `generate()` |
| **截断保护** | LIMIT 500 + 多取 1 行判断 | `execute()` |
| **超时保护** | 5 秒杀慢查询 | `MAX_EXECUTION_TIME` |
| **占位符兜底** | 强制替换 + 检测重试 | `generate()` / `run()` |

## 5. 怎么用（三种方式）

### 方式 A：前端（最直观）

打开 `http://<YOUR_SERVER_IP>:8081`，问：

```
按天的GMV趋势
各品类销售占比
销量前10的商品
```

点右侧 **`SQL`** 标签，能看到它生成的 SQL。

### 方式 B：直接调接口

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/ai/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"各品类销售占比"}' | python3 -m json.tool | head -40
```

返回结构：

```json
{
  "answer": "结论：...",
  "sql": "SELECT ...",
  "columns": ["品类", "销售额"],
  "rows": [["生鲜", 123456.78], ...],
  "chart": {"type": "pie", "xField": "品类", "yField": "销售额", "data": [...]},
  "attempts": 1
}
```

### 方式 C：查 ai_trace（最硬的证据）

```sql
SELECT question, route, attempts, guard_result,
       rows_count, latency_ms, LEFT(sql_text, 150) AS sql
FROM ai_trace
WHERE route = 'data_query'
ORDER BY id DESC
LIMIT 10;
```

## 6. 踩过的坑（真实记录）

| 坑 | 现象 | 修法 |
|---|---|---|
| GMV 用错表 | 生成的 SQL 用 `orders.total_amount` | 召回强制带 `order_item` |
| 占位符残留 | SQL 里 `{{start_date}}`，MySQL 语法错 | 改成"直接写具体日期"+ 存活检测 |
| 大区词不认 | "华东地区销售额" 查无数据 | `SYNONYMS` 补 华东/华北/大区/省份 |
| 只输出 id | 柱状图 X 轴全是数字 | 提示词规则 7：优先名称列 |
| 注入被模型改写 | `; DROP TABLE` 返回了正常查询 | 入口预检 `_looks_attack()` 先拦 |

## 7. 面试问答

**Q：你的 NL2SQL 准确率多少？**
> 自建 30 条用例全通过，覆盖聚合/趋势/排行/占比/进阶五类。局限是用例规模小、判据偏宽松，不能等同于线上准确率。

**Q：怎么防止 AI 写库？**
> 三道：① 入口预检拦截危险关键词；② sqlglot 守卫只放行单条 SELECT + 白名单表；③ 执行用 `mall_ro` 只读账号，即便前两道被绕过也写不了。

**Q：SQL 生成错了怎么办？**
> 把 MySQL 报错原文回灌给模型重写，最多 2 轮。比如它写了 `paid_time`，报错告诉我们字段是 `paid_at`，第二轮就改对了。

**Q：为什么不把 15 张表全给模型？**
> 错误一半来自"选错表"。全量给不是信息多，而是信噪比低——模型要在 15 张表里分辨 `orders.total_amount` 和 `order_item.amount`，很容易拿错。

---

# 第二部分 RAG

## 1. 它解决什么问题

```text
客服："生鲜能退吗？"        → 以前翻 Word 文档
运营："GMV 到底含不含运费？" → 以前问人，三个人三个说法
            ↓
系统：检索知识库 → 找到相关段落 → 模型照着答 → 带出处
```

## 2. 全景流程图

```
用户问："退款规则是什么"
        ↓
api/ai.py  _route() → rag 分支
        ↓
   拆子问题（一次问多句时）
        ↓
kb.search(sub_question, top_k=2)
   ├─ _search_dify()   调 Dify 检索 API（向量检索）
   └─ 失败/空 → _search_local()  本地 md 关键词打分兜底
        ↓
合并去重 → build_context()（带 [1][2] 出处编号，1800 字截断）
        ↓
chat(系统提示 + 资料 + 问题) → answer
        ↓
返回 answer + sources（出处文档名）
```

## 3. 知识库怎么建（Dify 侧）

| 项 | 配置 | 为什么 |
|---|---|---|
| 文档 | 5 篇（表结构/指标口径/业务规则/常见问法/拒答清单） | 覆盖"数据字典 + 口径 + 规则 + 路由 + 边界" |
| 分段模式 | 通用，`\n\n` 分隔，500 字，重叠 50 | 一表一块/一节一块，语义完整 |
| 索引 | **高质量**（bge-m3，1024 维） | 经济模式关键词检索效果差 |
| 检索 | **向量检索**，Top K 5 | 实测 Top1 6/6（详见下表） |

### 三模式实测对比（我们的实验数据）

同一批 6 个问题：

| 检索方式 | Top1 正确 | 零命中 | 典型失效 |
|---|---|---|---|
| 全文检索 | 2/6 | 2 题 | 用户说"各渠道"，文档写"channel_name"，字面不重合 |
| 混合检索 | 3/6 | 0 | 关键词那路把"问法映射表"顶到第一 |
| **向量检索** | **6/6** | 0 | —— |

> 结论：本题集向量检索最优。`search_method` 做成环境变量，可随时切。

## 4. 代码逐段讲（`app/ai/kb.py`）

### 4.1 配置：三项环境变量

```python
DIFY_BASE = os.getenv("DIFY_BASE_URL", "http://172.20.0.1:8080").rstrip("/")
DIFY_DATASET_ID = os.getenv("DIFY_DATASET_ID", "").strip()
DIFY_DATASET_KEY = os.getenv("DIFY_DATASET_API_KEY", "").strip()
# semantic_search（向量）/ full_text_search（关键词）/ hybrid_search（混合）
DIFY_SEARCH_METHOD = os.getenv("DIFY_SEARCH_METHOD", "semantic_search").strip()
```

**关键**：`DIFY_SEARCH_METHOD` 让"检索方式"可配置，**换检索方式不用改代码**。

### 4.2 主入口：先 Dify，后本地

```python
def search(question: str, top_k: int = 3) -> list[dict]:
    """先 Dify，后本地兜底。"""
    chunks = _search_dify(question, top_k)
    if chunks:
        return chunks
    return _search_local(question, top_k)
```

**返回统一结构**，上层不关心来源：

```python
[{"doc": "03-业务规则.md", "content": "退款规则总览：...", "score": 0.97, "from": "dify"}]
```

### 4.3 Dify 检索：`POST /v1/datasets/{id}/retrieve`

```python
def _search_dify(question: str, top_k: int) -> list[dict]:
    if not (DIFY_DATASET_ID and DIFY_DATASET_KEY):
        return []                                    # 没配就跳过，走本地

    url = f"{DIFY_BASE}/v1/datasets/{DIFY_DATASET_ID}/retrieve"
    body = json.dumps({
        "query": question,
        "retrieval_model": {
            "search_method": DIFY_SEARCH_METHOD,     # 向量/关键词/混合
            "reranking_enable": False,               # Dify 1.20 必填
            "reranking_model": {
                "reranking_provider_name": "",
                "reranking_model_name": "",
            },
            "top_k": top_k,
            "score_threshold_enabled": False,
            "score_threshold": 0.0,
        },
    }).encode("utf-8")
    ...
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError):
        return []                                    # 任何异常都静默降级
```

**两个细节**：

| 细节 | 为什么 |
|---|---|
| `reranking_enable` 必填 | Dify 1.20 的 API 强制要求，不传报 400 |
| 异常返回 `[]` 而不是 raise | 检索失败不能把整条链断掉，交给本地兜底 |

### 4.4 本地兜底：按 markdown 二级标题切段

```python
def _split_sections(text: str) -> list[str]:
    """按 markdown 二级标题切段，标题与其后正文合并成一块。

    之前按空行切会把「## 退款政策」和下面的正文分开，
    导致检索只命中标题、答不出内容。
    """
    sections, cur = [], []
    for line in text.splitlines():
        if line.startswith("## ") and cur:
            sections.append("\n".join(cur).strip())
            cur = [line]
        elif line.startswith("# ") and not cur:
            continue          # 丢弃文档一级标题
        else:
            cur.append(line)
    if cur:
        sections.append("\n".join(cur).strip())
    return [s for s in sections if len(s) >= 12]
```

**这个函数是踩坑后的产物**：

| 错误做法 | 后果 |
|---|---|
| 按空行切 | `## 退款政策` 和正文被切成两块，检索只命中标题，答不出内容 |
| 按固定字数切 | 把一句话切断，语义破碎 |
| **按 `##` 切，标题+正文合并** | 每块语义完整（我们最终方案） |

### 4.5 中文粗分词

```python
def _tokens(q: str) -> list[str]:
    """粗分词：中文取 2 字滑窗，英文/数字取整词。"""
    q = q.lower()
    toks = re.findall(r"[a-z0-9_]{2,}", q)
    zh = re.sub(r"[^\u4e00-\u9fff]", "", q)
    toks += [zh[i : i + 2] for i in range(max(0, len(zh) - 1))]
    return [t for t in set(toks) if t]
```

**为什么用 2 字滑窗**：不引入 jieba 依赖，对"退款规则"→ `退款/款规/规则` 这种粗粒度够用。**这是兜底方案，不是主力**（主力是 Dify 向量检索）。

### 4.6 本地打分 + 文档权重

```python
_DOC_WEIGHT = {
    "04-常见问法映射.md": 0.5,   # 问法映射表只是路由提示，不应盖过真正的规则正文
    "05-拒答清单.md": 0.8,
}

def _search_local(question: str, top_k: int) -> list[dict]:
    toks = _tokens(question)
    scored = []
    for doc, para in _load_local():
        low = para.lower()
        score = sum(low.count(t) for t in toks) * _DOC_WEIGHT.get(doc, 1.0)
        ...
```

**`_DOC_WEIGHT` 的由来**：我们实测发现「问法映射表」字面和用户问题高度重合，会把真正的规则正文压下去（混合检索就是这个毛病）。所以给它降权。

### 4.7 拼上下文：带出处编号

```python
def build_context(chunks: list[dict], limit: int = 1800) -> str:
    """把片段拼成上下文，带出处编号，超出长度截断。"""
    parts, used = [], 0
    for i, c in enumerate(chunks, 1):
        block = f"[{i}] 来源：{c['doc']}\n{c['content']}"
        if used + len(block) > limit:
            break
        parts.append(block)
        used += len(block)
    return "\n\n".join(parts)
```

输出：

```
[1] 来源：03-业务规则.md
退款规则总览：七天无理由退货，食品生鲜不支持...

[2] 来源：02-指标口径.md
退款额 = SUM(refund.amount)，refund.status = 3 ...
```

**`[1][2]` 就是引用的锚点**，模型被要求回答末尾标出处。

### 4.8 `ai.py` 里的 rag 分支

```python
if route == "rag":
    # 一次问多句时拆开分别检索，避免长查询把向量稀释掉
    sub_questions = [s.strip(" ?？。;；") for s in
                     re.split(r"[\n；;。]+", question) if len(s.strip()) >= 3][:3]
    if not sub_questions:
        sub_questions = [question]

    chunks, seen_ids = [], set()
    for sub in sub_questions:
        for c in kb.search(sub, top_k=2):
            key = (c["doc"], c["content"][:40])     # 去重键
            if key not in seen_ids:
                seen_ids.add(key)
                chunks.append(c)

    sources = []
    if chunks:
        context = kb.build_context(chunks)
        answer, tin, tout = chat([
            {"role": "system", "content": RAG_SYSTEM},
            {"role": "user", "content": f"资料：\n{context}\n\n问题：{question}"},
        ], temperature=0.2)
        for c in chunks:
            if c["doc"] not in sources:
                sources.append(c["doc"])
    else:
        answer, tin, tout = "资料里没有说明这个问题，可以换个说法，或问我数据类问题。", 0, 0
```

**系统提示词**：

```python
RAG_SYSTEM = (
    "你是电商数据分析助手。根据下面的资料回答用户问题。\n"
    "规则：\n"
    "1. 只用资料里的内容；资料没提到的，明确说\"资料里没有说明\"；不要编造数字。\n"
    "2. 如果用户一次提了多个问题，逐条分别回答，每条单独成段。\n"
    "3. 回答末尾用 [1][2] 标出引用的资料编号。"
)
```

**三个设计点**：

| 设计 | 为什么 |
|---|---|
| 拆子问题分别检索 | 三句一起检索会被"稀释"，实测第三问答不出来 |
| 逐条回答 | 用户在气泡里换行问三句，期望三条答案 |
| 强制标 `[1][2]` | 可溯源，用户能核对 |

## 5. 关键知识点汇总

| 知识点 | 一句话 | 代码/配置位置 |
|---|---|---|
| **Embedding** | 文本 → 向量（bge-m3，1024 维） | Dify 索引配置 |
| **向量检索** | 按语义相似度找，不靠字面 | `search_method=semantic_search` |
| **混合检索** | 语义 + 关键词加权，可能引入噪声 | 已实测，本题集不如纯向量 |
| **Top K** | 取前几条，我们取 5（Dify）/ 2（后端每子问题） | 配置 + `search()` |
| **分段策略** | 按 `##` 切，标题+正文合并 | `_split_sections()` |
| **降级兜底** | Dify 挂了走本地 | `search()` |
| **出处引用** | `build_context` 加 `[n]`，提示词要求标注 | `build_context()` + `RAG_SYSTEM` |
| **多问题拆分** | 长查询会稀释向量 | `ai.py` rag 分支 |
| **文档权重** | 映射表类文档降权 | `_DOC_WEIGHT` |

## 6. 怎么用（三种方式）

### 方式 A：前端

```
退款规则是什么
生鲜能退吗
GMV 怎么算
```

回答下方会显示**出处 chip**（`03-业务规则.md` 等）。

### 方式 B：直接调接口

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/ai/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"退款规则是什么"}' | python3 -m json.tool
```

返回里 `sources` 就是出处列表。

### 方式 C：Dify 的「召回测试」

Dify → 知识库 → 召回测试，输入问题能看到**命中的段落和分数**（0~1）。

## 7. 踩过的坑

| 坑 | 现象 | 修法 |
|---|---|---|
| 按空行切段 | 只命中标题，答不出内容 | 改按 `##` 切，标题+正文合并 |
| 混合检索反而不准 | 映射表被顶到第一 | 改向量检索 + 映射表降权 |
| 后端写死 `keyword_search` | Dify 里选向量，后端还走关键词 | 改环境变量 |
| 三句一起问只答两句 | 长查询稀释向量 | 拆子问题分别检索 |
| Dify 报 `reranking_enable` 必填 | 400 invalid_param | 补上该字段 |

## 8. 面试问答

**Q：你的 RAG 怎么做的？**
> Dify 知识库 + bge-m3 向量检索，5 篇文档按 `##` 切成 18 块，Top K 5。后端优先调 Dify 检索 API，失败降级本地 md 关键词检索。回答带 `[1][2]` 出处。

**Q：为什么不用混合检索？**
> 我实测过三种：全文 2/6、混合 3/6、向量 6/6。混合反而不好，因为知识库里有一篇"问法映射表"，字面和用户问题高度重合，关键词那一路把它顶到第一，压过了真正的规则段落。

**Q：怎么防止模型编造？**
> 三层：① 提示词要求"只用资料内容，没有就说没有"；② 回答必须标 `[1][2]`；③ 温度 0.2，不鼓励发散。

**Q：检索不准怎么排查？**
> 先看召回（Dify 召回测试看 Top1 是不是正确段落），再看生成。如果 Top1 错，是检索/分段问题；如果 Top1 对但答错，是生成/提示词问题。

**Q：知识库更新了怎么办？**
> 目前是静态 5 篇，改完重新上传即可。生产上应该做增量索引 + 软删标记（避免"删了但向量还在"）。

---

# 第三部分 两者怎么配合

## 1. 路由表

| 用户问 | 关键词命中 | 走哪条 | 输出 |
|---|---|---|---|
| 按天的GMV趋势 | GMV/趋势 | NL2SQL | 折线图 + SQL |
| 各品类销售占比 | 占比/品类 | NL2SQL | 饼图 + SQL |
| 销量前10的商品 | 销量/排行 | NL2SQL | 柱状图 + SQL |
| 退款规则是什么 | 规则 | RAG | 文字 + 出处 |
| GMV 怎么算 | 怎么算 | RAG | 口径定义 + 出处 |
| 生鲜能退吗 | 能退 | RAG | 规则 + 出处 |
| 你好 | 问候 | qa | 寒暄 |
| 昨天的 | 太短 | clarify | 反问 |

## 2. 各自的失效场景

| | NL2SQL 会怎么错 | RAG 会怎么错 |
|---|---|---|
| 召回层 | 选错表（如 GMV 用 orders 不用 order_item） | 检索不到正确段落 |
| 生成层 | 字段名写错、口径自创 | 编造资料里没有的内容 |
| 我们怎么防 | 词表 + 强制带表 + 口径写死 + 回灌重试 | 提示词禁编 + 出处 + 温度低 |

## 3. 为什么拆成两条而不是一条

> **"知识在哪，就用哪种检索"**。
> 数字在表里 → SQL 精确聚合；规则在文档里 → 语义检索。
> 硬把两者塞进一条链，会出现"用 SQL 查规则"或"用 RAG 算 GMV"的荒谬结果。

---

# 附录 命令速查

```bash
# 1. 看 NL2SQL 生成过什么
mysql mall -e "SELECT question, LEFT(sql_text,120), attempts, guard_result FROM ai_trace WHERE route='data_query' ORDER BY id DESC LIMIT 5\G"

# 2. 看 RAG 被问过什么
mysql mall -e "SELECT question, LEFT(sql_text,50) FROM ai_trace WHERE route='rag' ORDER BY id DESC LIMIT 5\G"

# 3. 看守卫拦截记录
mysql mall -e "SELECT question, guard_result FROM ai_trace WHERE guard_result LIKE 'reject%'"

# 4. 看重试记录（自纠生效的证据）
mysql mall -e "SELECT question, attempts, LEFT(error,80) FROM ai_trace WHERE attempts>1 ORDER BY id DESC LIMIT 5\G"

# 5. 直接测 NL2SQL
curl -s -X POST http://127.0.0.1:8000/api/v1/ai/ask \
  -H "Content-Type: application/json" -d '{"question":"各品类销售占比"}' | python3 -m json.tool | head -30

# 6. 直接测 RAG
curl -s -X POST http://127.0.0.1:8000/api/v1/ai/ask \
  -H "Content-Type: application/json" -d '{"question":"退款规则是什么"}' | python3 -m json.tool

# 7. 看知识库配置（Dify 侧）
#    浏览器 → :8080 → 知识库 → 数智通知识库 → 设置 → 检索设置
```

---

## 最后：这两块怎么讲给面试官

> **"我的系统有两条知识通道：结构化数据走 NL2SQL，非结构化规则走 RAG，由意图识别路由。
> NL2SQL 是五步流水线——召回、生成、守卫、执行、报错回灌，安全和正确性各有一道锁：守卫用 sqlglot 做 AST 检查，执行用只读账号。
> RAG 是 Dify 知识库 + bge-m3 向量检索，我做过全文/向量/混合三种方式的对比实验，本题集向量 Top1 是 6/6，所以最终选向量。
> 两边都有评测和留痕——30 条用例、ai_trace 表、每次调用都能回放。"**
