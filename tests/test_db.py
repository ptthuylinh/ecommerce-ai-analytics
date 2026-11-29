"""
Smoke and security tests checking DB connection, read-only URI enforcement, and get_kpi_metrics.
"""

import sqlite3
import pytest

from src.db import get_connection, get_kpi_metrics


def test_database_connection(mini_db):
    """Verify connection to SQLite database and presence of all 6 core tables."""
    conn = get_connection()
    assert conn is not None
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [row[0] for row in cursor.fetchall()]
    conn.close()

    assert "orders" in tables
    assert "order_payments" in tables
    assert "order_items" in tables
    assert "products" in tables
    assert "customers" in tables
    assert "order_reviews" in tables


def test_get_connection_enforces_readonly(mini_db):
    """Verify get_connection() strictly enforces SQLite read-only mode (?mode=ro)."""
    conn = get_connection()
    try:
        for stmt in [
            "CREATE TABLE hack (id INT);",
            "DELETE FROM orders;",
            "UPDATE orders SET order_status = 'canceled';",
            "INSERT INTO customers VALUES ('x', 'y', 0, 'city', 'SP');",
            "DROP TABLE orders;",
        ]:
            with pytest.raises(sqlite3.OperationalError):
                conn.execute(stmt)
    finally:
        conn.close()


def test_kpi_metrics_output(mini_db):
    """Verify get_kpi_metrics returns valid positive business metrics."""
    kpi = get_kpi_metrics()
    assert kpi["total_orders"] > 0
    assert kpi["total_revenue"] > 0
    assert 1.0 <= kpi["avg_review_score"] <= 5.0
