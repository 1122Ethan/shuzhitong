"""FastAPI 入口。启动时确保 ai_trace 表存在（MVP 简化，正式项目走 Alembic）。"""
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import ai, analysis
from app.db.session import engine, ensure_trace_table


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        ensure_trace_table()
    except Exception as exc:  # 数据库没就绪也不该阻止进程启动
        print(f"[warn] ai_trace 初始化失败：{exc}")
    yield


app = FastAPI(title="数智通 API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ai.router, prefix="/api/v1")
app.include_router(analysis.router, prefix="/api/v1")


@app.get("/healthz", tags=["system"])
def healthz():
    db = "down"
    try:
        with engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        db = "up"
    except Exception:
        pass
    return {"code": 0, "message": "ok", "data": {"db": db}}


@app.get("/admin/metrics", tags=["admin"])
def metrics(day: str | None = None):
    """可观测性：成功率、P95、token 花费、拦截数、失败归因。"""
    d = day or date.today().isoformat()
    sql = text(
        """SELECT
             COUNT(*) AS total,
             SUM(error IS NULL OR error = '') AS ok_cnt,
             SUM(cache_hit = 1) AS cache_cnt,
             SUM(guard_result LIKE 'reject%') AS reject_cnt,
             SUM(tokens_in) AS tin,
             SUM(tokens_out) AS tout,
             AVG(latency_ms) AS avg_ms,
             MAX(latency_ms) AS max_ms
           FROM ai_trace
           WHERE DATE(created_at) = :d"""
    )
    with engine().connect() as conn:
        row = conn.execute(sql, {"d": d}).mappings().first() or {}
        fail_rows = conn.execute(
            text("""SELECT guard_result AS kind, COUNT(*) AS c FROM ai_trace
                    WHERE DATE(created_at) = :d AND error IS NOT NULL AND error <> ''
                    GROUP BY guard_result ORDER BY c DESC"""),
            {"d": d},
        ).mappings().all()

    total = int(row.get("total") or 0)
    ok_cnt = int(row.get("ok_cnt") or 0)
    tin = int(row.get("tin") or 0)
    tout = int(row.get("tout") or 0)

    return {
        "date": d,
        "total": total,
        "success_rate": round(ok_cnt / total, 4) if total else 0,
        "cache_hit_rate": round(int(row.get("cache_cnt") or 0) / total, 4) if total else 0,
        "guard_reject": int(row.get("reject_cnt") or 0),
        "avg_latency_ms": round(float(row.get("avg_ms") or 0)),
        "max_latency_ms": int(row.get("max_ms") or 0),
        "tokens_in": tin,
        "tokens_out": tout,
        "cost_cny": round((tin + tout) / 1_000_000 * 2.0, 4),  # 粗估，按 2 元/百万 token
        "fail_by_type": {r["kind"] or "unknown": int(r["c"]) for r in fail_rows},
    }
