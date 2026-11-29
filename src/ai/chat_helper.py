"""
Module trợ giúp giao diện Chat AI Agent (Pure Logic & Utilities).
Chứa các hàm thuần túy (pure functions) để dễ dàng kiểm thử đơn vị:
1. Đếm giới hạn lượt gọi LLM trong phiên (SESSION_LLM_LIMIT = 5).
2. Xây dựng biểu đồ Plotly từ chart_spec với bảng màu dashboard và nhãn bản địa hóa.
3. Xác định huy hiệu nguồn dữ liệu (Từ cache, Câu mẫu, AI).
"""

from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src.ui.labels import category_label, state_label

# ==============================================================================
# HẰNG SỐ CẤU HÌNH GIAO DIỆN CHAT
# ==============================================================================

# Giới hạn số lượt gọi LLM tối đa trong một phiên làm việc (mỗi session Streamlit)
SESSION_LLM_LIMIT: int = 5

# Bảng màu chuẩn đồng bộ với Dashboard (app/pages/01_dashboard.py & src/ui/theme.py)
PRIMARY_COLOR = "#1E88E5"      # Xanh dương chính
SECONDARY_COLOR = "#00897B"    # Xanh ngọc phụ trợ
DONUT_COLORS = ["#1E88E5", "#00897B", "#FB8C00", "#D81B60", "#8E24AA", "#3949AB"]


# ==============================================================================
# 1. ĐẾM & KIỂM TRA GIỚI HẠN LƯỢT GỌI LLM TRONG PHIÊN
# ==============================================================================

def count_session_llm_calls(messages: List[Dict[str, Any]]) -> int:
    """
    Đếm số lượt truy vấn đã thực sự kích hoạt gọi Gemini LLM trong phiên chat hiện tại.
    Quy tắc nghiệp vụ:
    - Bỏ qua tin nhắn của người dùng (role == 'user').
    - Bỏ qua câu hỏi mẫu (from_sample == True).
    - Bỏ qua các lượt lấy kết quả từ Cache (cached == True).
    - Bỏ qua các lượt bị chặn bởi từ khóa (blocked_by == 'pattern') hoặc lỗi thiếu API key trước khi gọi LLM.
    - Chỉ tính các lượt có llm_calls > 0 (hoặc tin nhắn assistant có sql thực thi qua LLM).
    """
    if not messages:
        return 0

    llm_count = 0
    for msg in messages:
        # Bỏ qua câu hỏi người dùng
        if msg.get("role") == "user":
            continue

        # Câu hỏi mẫu và cache không tính vào hạn mức LLM của phiên
        if msg.get("from_sample") is True or msg.get("cached") is True:
            continue

        # Kiểm tra lượt gọi LLM
        calls = msg.get("llm_calls")
        if calls is not None:
            if int(calls) > 0:
                llm_count += 1
        elif msg.get("sql") is not None:
            # Fallback nếu dict không có trường llm_calls rõ ràng
            llm_count += 1

    return llm_count


def can_make_llm_call(
    messages: List[Dict[str, Any]],
    limit: int = SESSION_LLM_LIMIT,
) -> Tuple[bool, int, int]:
    """
    Kiểm tra xem phiên hiện tại có còn quyền gửi câu hỏi tới LLM hay không.
    Trả về: (can_call: bool, used_calls: int, remaining_calls: int)
    """
    used = count_session_llm_calls(messages)
    remaining = max(0, limit - used)
    return remaining > 0, used, remaining


# ==============================================================================
# 2. XÂY DỰNG BIỂU ĐỒ PLOTLY TỪ CHART_SPEC & BẢN ĐỊA HÓA NHÃN
# ==============================================================================

def format_axis_labels(series: pd.Series, col_name: str) -> pd.Series:
    """
    Áp dụng ánh xạ nhãn hiển thị tiếng Việt (state_label hoặc category_label)
    nếu tên cột liên quan đến Bang hoặc Danh mục sản phẩm.
    """
    col_lower = str(col_name).lower()

    if any(keyword in col_lower for keyword in ("state", "uf", "bang")):
        return series.apply(state_label)

    if any(keyword in col_lower for keyword in ("category", "danh_muc", "nganh_hang")):
        return series.apply(category_label)

    return series


def build_agent_chart(
    df: Optional[pd.DataFrame],
    chart_spec: Optional[Dict[str, Any]],
) -> Optional[go.Figure]:
    """
    Khởi tạo biểu đồ Plotly từ chart_spec do Agent đề xuất:
    - Loại biểu đồ hỗ trợ: 'bar', 'line', 'pie' (donut).
    - Tự động áp dụng state_label/category_label khi tương ứng cột bang hoặc danh mục.
    - Định dạng nền trong suốt và font chữ phù hợp Dark Analytics.
    - Trả về None nếu chart_spec rỗng hoặc tên cột không tồn tại trong df.
    """
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return None

    if not chart_spec or not isinstance(chart_spec, dict):
        return None

    chart_type = str(chart_spec.get("type", "")).lower()
    x_col = chart_spec.get("x")
    y_col = chart_spec.get("y")

    # Kiểm tra cột có trong DataFrame không
    if not x_col or not y_col or x_col not in df.columns or y_col not in df.columns:
        return None

    # Tạo bản sao dữ liệu vẽ biểu đồ (tối đa 20 dòng để biểu đồ thoáng đẹp)
    df_chart = df.head(20).copy()

    # Ánh xạ nhãn hiển thị nếu là bang hoặc danh mục
    x_display_col = f"{x_col}_display"
    df_chart[x_display_col] = format_axis_labels(df_chart[x_col], str(x_col))

    try:
        fig = None
        if chart_type == "bar":
            fig = px.bar(
                df_chart,
                x=x_display_col,
                y=y_col,
                color_discrete_sequence=[PRIMARY_COLOR],
                template="plotly_white",
            )
            fig.update_traces(
                marker_line_color=SECONDARY_COLOR,
                marker_line_width=1,
                opacity=0.92,
            )

        elif chart_type == "line":
            fig = px.line(
                df_chart,
                x=x_display_col,
                y=y_col,
                markers=True,
                color_discrete_sequence=[PRIMARY_COLOR],
                template="plotly_white",
            )
            fig.update_traces(
                line=dict(width=3, color=PRIMARY_COLOR),
                marker=dict(size=7, color=SECONDARY_COLOR),
            )

        elif chart_type in ("pie", "donut"):
            fig = px.pie(
                df_chart,
                names=x_display_col,
                values=y_col,
                hole=0.45,
                color_discrete_sequence=DONUT_COLORS,
                template="plotly_white",
            )
            fig.update_traces(
                textposition="inside",
                textinfo="percent+label",
            )

        if fig is not None:
            fig.update_layout(
                template="plotly_white",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(
                    family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
                    color="#0F172A",
                    size=12,
                ),
                margin=dict(l=10, r=10, t=30, b=10),
                xaxis=dict(
                    title=str(x_col),
                    showgrid=False,
                    tickfont=dict(color="#475569"),
                ),
                yaxis=dict(
                    title=str(y_col),
                    showgrid=True,
                    gridcolor="#E2E8F0",
                    tickfont=dict(color="#475569"),
                ),
            )
            return fig

    except Exception:
        return None

    return None


# ==============================================================================
# 3. THÔNG TIN HUY HIỆU NGUỒN GỐC DỮ LIỆU (BADGE)
# ==============================================================================

def get_source_badge(res: Dict[str, Any]) -> Dict[str, str]:
    """
    Xác định nhãn huy hiệu (Badge) và mô tả nguồn gốc của câu trả lời:
    - 'Câu mẫu' (chạy trực tiếp không gọi LLM)
    - 'Từ cache' (truy xuất nhanh từ SQLite)
    - 'AI' (sinh trực tiếp từ Gemini API)
    """
    if res.get("from_sample"):
        return {
            "type": "sample",
            "label": "Câu mẫu",
            "icon": "💡",
            "color": "#0284C7",
            "bg": "rgba(2, 132, 199, 0.15)",
            "border": "rgba(2, 132, 199, 0.35)",
            "description": "Thực thi trực tiếp câu lệnh đã kiểm chứng (0 lượt AI)",
        }
    if res.get("cached"):
        return {
            "type": "cache",
            "label": "Từ cache",
            "icon": "⚡",
            "color": "#10B981",
            "bg": "rgba(16, 185, 129, 0.15)",
            "border": "rgba(16, 185, 129, 0.35)",
            "description": "Lấy từ SQLite cache, chạy lại lấy số liệu tươi (0 lượt AI)",
        }
    return {
        "type": "ai",
        "label": "AI",
        "icon": "🤖",
        "color": "#8B5CF6",
        "bg": "rgba(139, 92, 246, 0.15)",
        "border": "rgba(139, 92, 246, 0.35)",
        "description": "Google Gemini 3.5 Flash phân tích và sinh mã SQL trực tiếp",
    }
