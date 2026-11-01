"""
Unit tests cho module src/ai/chat_helper.py và hàm delete_cached_query trong src/ai/cache.py.
Kiểm tra các hàm logic thuần:
1. Đếm số lượt gọi LLM trong phiên (count_session_llm_calls, can_make_llm_call).
2. Xây dựng biểu đồ Plotly từ chart_spec (build_agent_chart) và ánh xạ nhãn bang/danh mục.
3. Nhận diện huy hiệu nguồn gốc (get_source_badge).
4. Xóa câu hỏi khỏi cache (delete_cached_query).
"""

import pandas as pd
import pytest

from src.ai.cache import delete_cached_query, get_cached_sql, set_cached_sql
from src.ai.chat_helper import (
    SESSION_LLM_LIMIT,
    build_agent_chart,
    can_make_llm_call,
    count_session_llm_calls,
    format_axis_labels,
    get_source_badge,
)


# ==============================================================================
# 1. TEST ĐẾM LƯỢT GỌI LLM TRONG PHIÊN
# ==============================================================================

def test_count_session_llm_calls_empty():
    """Danh sách tin nhắn rỗng trả về 0 lượt gọi LLM."""
    assert count_session_llm_calls([]) == 0


def test_count_session_llm_calls_filters_user_and_samples_and_cache():
    """Bỏ qua tin nhắn user, câu hỏi mẫu (sample) và cache hit."""
    messages = [
        {"role": "user", "content": "Câu hỏi 1"},
        {"role": "assistant", "sql": "SELECT 1;", "from_sample": True, "llm_calls": 0},
        {"role": "user", "content": "Câu hỏi 2"},
        {"role": "assistant", "sql": "SELECT 2;", "cached": True, "llm_calls": 0},
        {"role": "user", "content": "Câu hỏi 3"},
        {"role": "assistant", "sql": "SELECT 3;", "llm_calls": 1},  # Lần gọi 1
        {"role": "user", "content": "Câu hỏi 4"},
        {"role": "assistant", "sql": "SELECT 4;", "llm_calls": 2},  # Lần gọi 2 (có retry)
    ]
    # Tổng số lượt gọi LLM trong phiên phải là 2
    assert count_session_llm_calls(messages) == 2


def test_can_make_llm_call_enforces_limit():
    """Kiểm tra giới hạn lượt gọi LLM trong phiên (SESSION_LLM_LIMIT)."""
    # Ban đầu chưa gọi câu nào
    can_call, used, remaining = can_make_llm_call([])
    assert can_call is True
    assert used == 0
    assert remaining == SESSION_LLM_LIMIT

    # Đã gọi 4 lượt
    mock_msgs_4 = [{"role": "assistant", "llm_calls": 1} for _ in range(4)]
    can_call, used, remaining = can_make_llm_call(mock_msgs_4)
    assert can_call is True
    assert used == 4
    assert remaining == 1

    # Đã gọi đủ 5 lượt (chạm giới hạn)
    mock_msgs_5 = [{"role": "assistant", "llm_calls": 1} for _ in range(5)]
    can_call, used, remaining = can_make_llm_call(mock_msgs_5)
    assert can_call is False
    assert used == 5
    assert remaining == 0


# ==============================================================================
# 2. TEST XÂY DỰNG BIỂU ĐỒ PLOTLY & ÁNH XẠ NHÃN
# ==============================================================================

def test_format_axis_labels_state_and_category():
    """Ánh xạ nhãn hiển thị cho bang và danh mục sản phẩm."""
    # Bang
    s_states = pd.Series(["SP", "RJ", "MG"])
    s_labels = format_axis_labels(s_states, "customer_state")
    assert "São Paulo (SP)" in list(s_labels)

    # Danh mục
    s_cats = pd.Series(["health_beauty", "watches_gifts"])
    s_labels_cat = format_axis_labels(s_cats, "product_category_name_english")
    assert "Sức khỏe & Làm đẹp" in list(s_labels_cat)
    assert "Đồng hồ & Quà tặng" in list(s_labels_cat)

    # Cột thông thường giữ nguyên
    s_nums = pd.Series([100, 200])
    s_same = format_axis_labels(s_nums, "order_count")
    assert list(s_same) == [100, 200]


def test_build_agent_chart_invalid_inputs():
    """Trả về None khi dữ liệu hoặc chart_spec không hợp lệ."""
    assert build_agent_chart(None, {"type": "bar", "x": "a", "y": "b"}) is None
    assert build_agent_chart(pd.DataFrame(), {"type": "bar", "x": "a", "y": "b"}) is None
    assert build_agent_chart(pd.DataFrame({"x": [1]}), None) is None

    # Tên cột không khớp
    df = pd.DataFrame({"col_x": [1, 2], "col_y": [10, 20]})
    assert build_agent_chart(df, {"type": "bar", "x": "wrong_x", "y": "col_y"}) is None


def test_build_agent_chart_creates_bar_line_pie():
    """Tạo thành công biểu đồ dạng bar, line và pie/donut."""
    df = pd.DataFrame({
        "customer_state": ["SP", "RJ"],
        "orders": [40000, 12000],
    })

    # 1. Bar chart
    fig_bar = build_agent_chart(df, {"type": "bar", "x": "customer_state", "y": "orders"})
    assert fig_bar is not None
    assert len(fig_bar.data) > 0
    assert fig_bar.data[0].type == "bar"

    # 2. Line chart
    fig_line = build_agent_chart(df, {"type": "line", "x": "customer_state", "y": "orders"})
    assert fig_line is not None
    assert fig_line.data[0].type == "scatter"

    # 3. Pie/Donut chart
    fig_pie = build_agent_chart(df, {"type": "pie", "x": "customer_state", "y": "orders"})
    assert fig_pie is not None
    assert fig_pie.data[0].type == "pie"


# ==============================================================================
# 3. TEST HUY HIỆU NGUỒN GỐC DỮ LIỆU (BADGE)
# ==============================================================================

def test_get_source_badge():
    """Xác định chính xác loại huy hiệu cho từng nguồn phản hồi."""
    # Câu hỏi mẫu
    b_sample = get_source_badge({"from_sample": True})
    assert b_sample["label"] == "Câu mẫu"
    assert b_sample["type"] == "sample"

    # Từ Cache
    b_cache = get_source_badge({"cached": True})
    assert b_cache["label"] == "Từ cache"
    assert b_cache["type"] == "cache"

    # Từ AI trực tiếp
    b_ai = get_source_badge({"llm_calls": 1})
    assert b_ai["label"] == "AI"
    assert b_ai["type"] == "ai"


# ==============================================================================
# 4. TEST XÓA CÂU HỎI KHỎI CACHE (DELETE_CACHED_QUERY)
# ==============================================================================

def test_delete_cached_query_removes_item(tmp_path):
    """delete_cached_query xóa chính xác bản ghi trong cache SQLite."""
    cache_db = str(tmp_path / "test_delete_cache.db")
    q = "Doanh thu năm 2017"
    sql = "SELECT 1;"

    # Lưu vào cache
    set_cached_sql(q, sql, db_path=cache_db)
    assert get_cached_sql(q, db_path=cache_db) == sql

    # Xóa khỏi cache
    deleted = delete_cached_query(q, db_path=cache_db)
    assert deleted is True

    # Tra cứu lại phải là None (Cache Miss)
    assert get_cached_sql(q, db_path=cache_db) is None

    # Xóa lần 2 (không còn trong DB) trả về False
    assert delete_cached_query(q, db_path=cache_db) is False
