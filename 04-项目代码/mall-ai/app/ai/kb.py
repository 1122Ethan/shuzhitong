"""知识检索：优先调 Dify 知识库 API，失败降级为本地 md 关键词检索。

设计：
- Dify 是知识库「单一真源」，避免两份文档不同步；
- 但 Dify 不可用时不能整条链断掉，所以保留本地 md 兜底；
- 返回统一结构 [{doc, content, score}]，上层不关心来源。
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

KB_DIR = Path(__file__).resolve().parents[2] / "kb"

DIFY_BASE = os.getenv("DIFY_BASE_URL", "http://172.20.0.1:8080").rstrip("/")
DIFY_DATASET_ID = os.getenv("DIFY_DATASET_ID", "").strip()
DIFY_DATASET_KEY = os.getenv("DIFY_DATASET_API_KEY", "").strip()
# semantic_search（向量）/ full_text_search（关键词）/ hybrid_search（混合）
DIFY_SEARCH_METHOD = os.getenv("DIFY_SEARCH_METHOD", "semantic_search").strip()

_local_cache: list[tuple[str, str]] | None = None

# 文档优先级：问法映射表只是路由提示，不应盖过真正的规则正文
_DOC_WEIGHT = {
    "04-常见问法映射.md": 0.5,
    "05-拒答清单.md": 0.8,
}


# ---------------------------------------------------------------- 本地检索

def _split_sections(text: str) -> list[str]:
    """按 markdown 二级标题切段，标题与其后正文合并成一块。

    之前按空行切会把「## 退款政策」和下面的正文分开，
    导致检索只命中标题、答不出内容。
    """
    sections: list[str] = []
    cur: list[str] = []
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


def _load_local() -> list[tuple[str, str]]:
    """把 kb/ 下的 md 按小节切成块，返回 [(文档名, 小节内容)]。"""
    global _local_cache
    if _local_cache is not None:
        return _local_cache

    chunks: list[tuple[str, str]] = []
    if KB_DIR.exists():
        for f in sorted(KB_DIR.glob("*.md")):
            text = f.read_text(encoding="utf-8")
            for sec in _split_sections(text):
                chunks.append((f.name, sec))
    _local_cache = chunks
    return chunks


def _tokens(q: str) -> list[str]:
    """粗分词：中文取 2 字滑窗，英文/数字取整词。"""
    q = q.lower()
    toks = re.findall(r"[a-z0-9_]{2,}", q)
    zh = re.sub(r"[^\u4e00-\u9fff]", "", q)
    toks += [zh[i : i + 2] for i in range(max(0, len(zh) - 1))]
    return [t for t in set(toks) if t]


def _search_local(question: str, top_k: int) -> list[dict]:
    toks = _tokens(question)
    if not toks:
        return []
    scored = []
    for doc, para in _load_local():
        low = para.lower()
        score = sum(low.count(t) for t in toks) * _DOC_WEIGHT.get(doc, 1.0)
        if score > 0:
            scored.append((score, doc, para))
    scored.sort(key=lambda x: -x[0])
    return [
        {"doc": doc, "content": para, "score": round(s / 10, 3), "from": "local"}
        for s, doc, para in scored[:top_k]
    ]


# ---------------------------------------------------------------- Dify 检索

def _search_dify(question: str, top_k: int) -> list[dict]:
    if not (DIFY_DATASET_ID and DIFY_DATASET_KEY):
        return []

    url = f"{DIFY_BASE}/v1/datasets/{DIFY_DATASET_ID}/retrieve"
    body = json.dumps(
        {
            "query": question,
            "retrieval_model": {
                "search_method": DIFY_SEARCH_METHOD,   # 跟随环境变量，默认向量检索
                "reranking_enable": False,             # Dify 1.20 必填
                "reranking_model": {
                    "reranking_provider_name": "",
                    "reranking_model_name": "",
                },
                "top_k": top_k,
                "score_threshold_enabled": False,
                "score_threshold": 0.0,
            },
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {DIFY_DATASET_KEY}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError):
        return []

    out = []
    for rec in payload.get("records", [])[:top_k]:
        seg = rec.get("segment") or {}
        out.append(
            {
                "doc": seg.get("document", {}).get("name", "知识库"),
                "content": seg.get("content", ""),
                "score": round(float(rec.get("score") or 0), 3),
                "from": "dify",
            }
        )
    return out


# ---------------------------------------------------------------- 对外接口

def search(question: str, top_k: int = 3) -> list[dict]:
    """先 Dify，后本地兜底。"""
    chunks = _search_dify(question, top_k)
    if chunks:
        return chunks
    return _search_local(question, top_k)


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
