# 04 · Dify 知识库与工作流

> 目标：建知识库（向量检索）、搭工作流（意图→4 分支→迭代），并回填后端的知识库 id。

---

## 1. 建知识库

**文档**：`03-服务器部署\知识库\` 里的 5 篇。

| 文档 | 内容 |
|---|---|
| 01-表结构说明.md | 15 张表 + 常见问法 |
| 02-指标口径.md | GMV/客单价/退款率等公式 |
| 03-业务规则.md | 退款/优惠/发货/发票 |
| 04-常见问法映射.md | 28 组"这么问→查哪" |
| 05-拒答清单.md | 7 类不答 + 话术 |

**创建参数**：

| 项 | 值 |
|---|---|
| 分段模式 | 通用 |
| 分段标识符 | `\n\n` |
| 分段长度 | 500 |
| 重叠 | 50 |
| 「替换连续空格换行」 | **不勾** |
| 索引方式 | **高质量** |
| Embedding 模型 | `BAAI/bge-m3` |
| 检索方式 | **向量检索** |
| Top K | 5 |

**顺序**：创建 → 上传 5 篇 → 保存并处理 → 等全变「可用」。

---

## 2. 拿知识库 id 和 key（回填后端 .env）

1. 知识库左下「访问 API」→ 创建密钥，复制 `dataset-...`
2. dataset_id 在浏览器地址栏 `/datasets/<这一串>/documents`
3. 回填后端：

```bash
cd /opt/mall-ai/backend
sed -i 's|^DIFY_DATASET_ID=.*|DIFY_DATASET_ID=<id>|' .env
sed -i 's|^DIFY_DATASET_API_KEY=.*|DIFY_DATASET_API_KEY=<key>|' .env
systemctl restart mall-api
```

---

## 3. 检索方案（用哪个）

| 检索方式 | Top1 正确率（实测 6 题） |
|---|---|
| 全文检索 | 2/6（同义改写全失效） |
| 混合检索 | 3/6（映射表噪声） |
| **向量检索** | **6/6**（最终采用） |

选「**向量检索**」，Top K 5。

---

## 4. 搭工作流

**结构**：

```
开始
 └→ 意图识别(LLM + 结构化输出 intent)
     └→ 条件分支
          ├ CASE1 data_query → HTTP → 代码 → 回复
          ├ CASE2 rag        → 查询改写 → 知识检索 → LLM → 回复
          ├ CASE3 batch      → 代码(数组) → 迭代 → 汇总 → 回复
          └ ELSE             → LLM 直答 → 回复
```

### 节点 1：意图识别（LLM）

| 配置 | 值 |
|---|---|
| 模型 | deepseek-chat |
| 温度 | 0.1 |
| 推理标签分离 | 开 |
| 结构化输出 | 开，字段 `intent`（String），枚举 `data_query,rag,qa,clarify,batch` |

SYSTEM：

```
你是意图分类器。只输出 JSON，不要解释。
- data_query：涉及数字、GMV、销售额、订单、退款、销量、占比、排行、趋势、城市、品类、复购、库存
- rag：涉及规则、政策、口径定义、怎么算、能不能退、发货时效
- qa：寒暄、问你能做什么、与业务无关
- clarify：太模糊，缺关键信息
- batch：用户一次要求多个指标或批量查询
```

USER：`{{#sys.query#}}`（用 `{x}` 插入，别手打）。

### 节点 2：条件分支

| 分支 | 条件 |
|---|---|
| CASE1 | `intent` 是 `data_query` |
| CASE2 | `intent` 是 `rag` |
| CASE3 | `intent` 是 `batch` |
| ELSE | 其余 |

### CASE1：数据查询

HTTP 请求：

| 项 | 值 |
|---|---|
| 方法 | POST |
| URL | `http://172.20.0.1:8000/api/v1/ai/ask` |
| Headers | `Content-Type: application/json` |
| Body | `{"question":"{{#sys.query#}}"}` |

后接代码节点解析（Python）：

```python
def main(http_body: str) -> dict:
    import json
    d = json.loads(http_body).get("data", {})
    return {"answer": d.get("answer",""), "sql": d.get("sql",""),
            "chart": json.dumps(d.get("chart",{}), ensure_ascii=False)}
```

输入变量 `http_body` = HTTP 的 body；输出变量 `answer`/`sql`/`chart`（String）。

后接直接回复：

```
{{#代码.answer#}}

SQL：
{{#代码.sql#}}
```

### CASE2：RAG

① 查询改写（LLM，温度 0，推理分离开）：

```
SYSTEM：把用户问题改写成 3~5 个检索关键词，用空格分隔。只输出关键词，不要标点，不要解释。
USER：{{#sys.query#}}
```

② 知识检索：查询文本 = 改写节点的 text，知识库选上面建的。

③ LLM 回答（推理分离开）：

```
SYSTEM：根据资料回答用户问题。只用资料里的内容；找不到就说"资料里没有说明"。回答末尾列出出处。
USER：
资料：{{#context#}}
问题：{{#sys.query#}}
```

> 用「上下文」字段 + `{{#context#}}` 注入，别在 USER 里手插 result（该版本变量列表偶发不显示知识检索节点）。

④ 直接回复：该 LLM 的 text。

### CASE3：batch（迭代）

① 代码节点生成路径数组：

```python
def main() -> dict:
    return {"paths": [
        "/api/v1/analysis/overview",
        "/api/v1/analysis/trend?metric=gmv&granularity=day",
        "/api/v1/analysis/distribution?dim=category",
    ]}
```

输出变量 `paths`（Array[String]）。

② 迭代节点：输入数组 = `paths`，输出变量 `item`。

③ 迭代内部 HTTP：GET `http://172.20.0.1:8000` + `item`。

④ 汇总代码：

```python
def main(results: list) -> dict:
    import json
    lines = []
    for r in results:
        s = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
        d = json.loads(s) if s.strip().startswith("{") else {}
        if "gmv" in d:
            lines.append(f"【整体概览】GMV {d['gmv']:,.0f} 元，订单 {d['order_cnt']:,} 单")
        elif "points" in d:
            top = max(d["points"], key=lambda p: p["value"])
            lines.append(f"【GMV趋势】最高 {top['period']} {top['value']:,.0f} 元")
        elif "items" in d:
            seg = "、".join(f"{i['name']} {i['ratio']*100:.1f}%" for i in d["items"][:3])
            lines.append(f"【品类占比】TOP3：{seg}")
    return {"summary": "\n".join(lines)}
```

输入变量 `results` = 迭代输出，输出变量 `summary`（String）。

⑤ 直接回复：`summary`。

### ELSE：直答

LLM（SYSTEM：你是电商数据分析助手"数智通"。简短回答；涉及业务数字时引导用户问具体指标。USER：`sys.query`）→ 直接回复。

---

## 5. 发布

右上「发布」，得到 Web App 链接 `http://<IP>:8080/chat/xxx`。

---

## 验收（Web App 里问）

| 问句 | 期望 |
|---|---|
| 按天的GMV趋势 | CASE1，结论 + SQL |
| 退款规则是什么 | CASE2，带出处 |
| 你好 | ELSE，寒暄 |
| 把GMV趋势和品类占比都发我 | CASE3，三行报告 |

---

> 下一步：[05-前端构建与部署](05-前端构建与部署.md)
