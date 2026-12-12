"""数据库连接：读写引擎（项目库）+ 只读引擎（NL2SQL 专用）。

为什么要两个引擎：
- 读写引擎给业务接口用（下单、退款、分析）；
- 只读引擎给 AI 生成的 SQL 用，账号 mall_ro 只有 SELECT 权限，
  守卫被绕过也写不了库——这是最后一道门。
"""
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.core.config import settings


def _url(user: str, password: str) -> str:
    return (
        f"mysql+pymysql://{user}:{password}@{settings.db_host}:{settings.db_port}/"
        f"{settings.db_name}?charset=utf8mb4"
    )


@lru_cache(maxsize=1)
def engine() -> Engine:
    return create_engine(
        _url(settings.db_user, settings.db_password),
        pool_pre_ping=True,
        pool_size=5,
        pool_recycle=1800,
    )


@lru_cache(maxsize=1)
def ro_engine() -> Engine:
    return create_engine(
        _url(settings.db_ro_user or settings.db_user,
             settings.db_ro_password or settings.db_password),
        pool_pre_ping=True,
        pool_size=5,
        pool_recycle=1800,
    )


TRACE_DDL = """
CREATE TABLE IF NOT EXISTS ai_trace (
  id           BIGINT PRIMARY KEY AUTO_INCREMENT,
  trace_id     CHAR(12)    NOT NULL,
  session_id   VARCHAR(64),
  question     TEXT,
  route        VARCHAR(16),
  sql_text     TEXT,
  attempts     TINYINT,
  guard_result VARCHAR(32),
  fallback     TINYINT DEFAULT 0,
  truncated    TINYINT DEFAULT 0,
  rows_count   INT,
  tokens_in    INT,
  tokens_out   INT,
  latency_ms   INT,
  cache_hit    TINYINT DEFAULT 0,
  error        TEXT,
  created_at   DATETIME NOT NULL,
  KEY idx_trace (trace_id),
  KEY idx_time (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='每次 AI 调用全链路'
"""


def ensure_trace_table() -> None:
    """启动时保证 ai_trace 存在（正式项目用 Alembic 迁移，这里为 MVP 简化）。"""
    with engine().begin() as conn:
        conn.execute(text(TRACE_DDL))
