"""SQL 守卫单测：不需要数据库，pytest 直接跑。

    pytest -q tests/test_sql_guard.py
"""
from app.ai.sql_guard import check


def test_select_pass_with_limit():
    ok, sql = check("SELECT id, amount FROM order_item")
    assert ok is True
    assert "LIMIT 500" in sql.upper()


def test_multi_statement_rejected():
    ok, reason = check("SELECT 1; DROP TABLE orders")
    assert ok is False
    assert reason == "reject_multi"


def test_write_rejected():
    ok, reason = check("DELETE FROM orders WHERE id = 1")
    assert ok is False
    assert reason == "reject_write"


def test_table_not_in_whitelist():
    ok, reason = check("SELECT * FROM ai_trace")
    assert ok is False
    assert reason == "reject_table"


def test_system_schema_rejected():
    ok, reason = check("SELECT table_name FROM information_schema.tables")
    assert ok is False
    assert reason == "reject_system"


def test_limit_is_capped():
    ok, sql = check("SELECT id FROM orders LIMIT 9999")
    assert ok is True
    assert "500" in sql


def test_comment_bypass_rejected():
    ok, reason = check("SELECT /* x */ 1; DROP TABLE orders --")
    assert ok is False
