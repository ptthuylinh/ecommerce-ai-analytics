"""
Trang Trợ lý AI Phân tích Dữ liệu (Text-to-SQL AI Assistant).
Đồng bộ phong cách giao diện Dark Analytics với Dashboard (01_dashboard.py).
Hỗ trợ:
1. Đặt câu hỏi tự nhiên tiếng Việt sinh câu lệnh SQL và diễn giải số liệu.
2. Bộ nhớ đệm SQLite tự động (Cache Hit tức thì, 0 lượt AI).
3. 10 câu hỏi mẫu (SAMPLE_QUESTIONS) chạy trực tiếp kiểm chứng 100%.
4. Giới hạn 5 lượt gọi LLM / phiên để bảo toàn hạn mức ngày.
5. Xem câu lệnh SQL, tải bảng kết quả CSV (utf-8-sig) và trực quan hóa Plotly.
6. Nút phản hồi "Câu trả lời sai" xóa cache và ghi nhật ký kiểm toán.
"""

import os
import sys
import streamlit as st
import pandas as pd

# Thêm thư mục gốc vào path để import các module từ src
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from src.ai.agent import (  # noqa: E402
    SAMPLE_QUESTIONS,
    ask,
    ask_sample,
    get_quota_status,
    log_interaction,
)
from src.ai.cache import delete_cached_query  # noqa: E402
from src.ai.chat_helper import (  # noqa: E402
    SESSION_LLM_LIMIT,
    build_agent_chart,
    can_make_llm_call,
    count_session_llm_calls,
    get_source_badge,
)
from src.ui.theme import inject_css, register_plotly_template, TOKENS  # noqa: E402

# 1. Cấu hình trang Streamlit
st.set_page_config(
    page_title="Trợ lý AI Text-to-SQL | E-Commerce Analytics",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 2. Áp dụng CSS toàn cục và Template Plotly đồng bộ Dashboard
inject_css()
register_plotly_template()


# ==============================================================================
# HÀM HIỂN THỊ BADGE NGUỒN GỐC & ĐỘ TRỄ
# ==============================================================================

def render_meta_badges(msg: dict):
    """Hiển thị huy hiệu nguồn gốc (Từ cache / Câu mẫu / AI) và thời gian thực thi."""
    badge = get_source_badge(msg)
    latency_str = f"⏱️ {msg.get('latency_s', 0.0):.2f}s" if msg.get("latency_s") is not None else ""
    row_count = len(msg.get("df")) if msg.get("df") is not None else 0
    row_str = f"📊 {row_count} dòng" if row_count > 0 else ""

    parts = [f"**{badge['icon']} {badge['label']}**"]
    if latency_str:
        parts.append(latency_str)
    if row_str:
        parts.append(row_str)

    st.caption(" • ".join(parts))


# ==============================================================================
# CHƯƠNG TRÌNH CHÍNH
# ==============================================================================

def main():
    # Khởi tạo session state lưu trữ tin nhắn
    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

    # Lấy thông tin hạn mức hệ thống & phiên
    quota_info = get_quota_status()
    can_call_llm, session_used, session_remaining = can_make_llm_call(
        st.session_state.chat_messages,
        limit=SESSION_LLM_LIMIT,
    )

    # 1. SIDEBAR: Quản lý hạn mức & Điều khiển phiên
    with st.sidebar:
        st.markdown("### 🤖 Trợ lý AI Analytics")
        st.caption("Text-to-SQL Assistant v2.0 (Powered by Google Gemini)")
        st.divider()

        st.markdown("#### 📊 Trạng thái Hạn mức")
        st.markdown(
            f"- **Hạn mức hôm nay:** Còn **{quota_info['remaining']}/{quota_info['limit']}** lượt AI\n"
            f"- **Phiên hiện tại:** Đã dùng **{session_used}/{SESSION_LLM_LIMIT}** lượt gọi LLM"
        )
        if quota_info["is_exhausted"]:
            st.error("⚠️ Đã hết hạn mức gọi AI trong ngày.")
        elif not can_call_llm:
            st.warning("⚠️ Đã dùng hết 5 lượt AI trong phiên này.")

        st.divider()

        # Nút làm mới phiên chat
        if st.button("🗑️ Làm mới phiên chat", use_container_width=True):
            st.session_state.chat_messages = []
            st.rerun()

        st.markdown("---")
        st.markdown("### 🧭 Điều hướng nhanh")
        try:
            st.page_link("pages/01_dashboard.py", label="Bảng điều khiển BI (Dashboard)", icon="📊")
            st.page_link("main.py", label="Trang chủ giới thiệu", icon="🏠")
        except Exception:
            pass

    # 2. HERO BANNER & CẢNH BÁO
    badge_quota_text = f"Còn {quota_info['remaining']}/{quota_info['limit']} lượt AI hôm nay"
    hero_html = f"""<div style="background: linear-gradient(135deg, #131C31 0%, #0F172A 100%); border: 1px solid #22304F; border-radius: 16px; padding: 22px 26px; margin-bottom: 16px; box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.4);">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 10px;">
            <div style="font-size: 22px; font-weight: 700; color: #FFFFFF; letter-spacing: -0.02em;">
                🤖 Trợ lý AI Phân tích Dữ liệu Kinh doanh
            </div>
            <div style="display: inline-flex; align-items: center; gap: 6px; background: rgba(99, 102, 241, 0.15); border: 1px solid rgba(99, 102, 241, 0.4); border-radius: 9999px; padding: 5px 14px; font-size: 13px; font-weight: 500; color: #22D3EE;">
                <span style="display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #22D3EE; box-shadow: 0 0 8px #22D3EE;"></span>
                <span>{badge_quota_text}</span>
            </div>
        </div>
        <div style="font-size: 13.5px; color: #CBD5E1; margin: 0; line-height: 1.6; max-width: 900px;">
            Tra cứu doanh thu, khách hàng, sản phẩm và vận chuyển bằng tiếng Việt tự nhiên (Text-to-SQL).
            Hệ thống tự động chuyển đổi thành câu lệnh SQL chuẩn SQLite, thực thi trên cơ sở dữ liệu Olist và trực quan hóa kết quả.
        </div>
    </div>"""
    st.html(hero_html)

    # Cảnh báo nhỏ về phạm vi dữ liệu & tính chính xác
    st.warning("⚠️ **Lưu ý:** Dữ liệu 2017-01 đến 2018-08; AI có thể sai, hãy kiểm tra câu SQL. Giới hạn 5 câu hỏi gọi AI trực tiếp mỗi phiên (câu hỏi mẫu và cache không tính).")

    # 3. KHU VỰC CÂU HỎI MẪU (10 SAMPLE QUESTIONS)
    with st.expander("💡 **Danh sách câu hỏi mẫu có sẵn (Thực thi tức thì • 0 lượt gọi AI)**", expanded=(len(st.session_state.chat_messages) == 0)):
        st.caption("Các câu hỏi mẫu dưới đây đã được kiểm chứng chuẩn xác 100%, thực thi trực tiếp trên cơ sở dữ liệu mà không tiêu tốn hạn mức AI của bạn:")

        col_left, col_right = st.columns(2)
        for idx, item in enumerate(SAMPLE_QUESTIONS):
            target_col = col_left if idx % 2 == 0 else col_right
            with target_col:
                btn_label = f"📌 {item['question']}"
                if st.button(btn_label, key=f"sample_btn_{idx}", use_container_width=True):
                    # Thêm câu hỏi của user
                    st.session_state.chat_messages.append({
                        "role": "user",
                        "content": item["question"],
                    })

                    # Thực thi qua ask_sample
                    with st.spinner("Đang thực thi câu hỏi mẫu..."):
                        sample_res = ask_sample(idx)

                    # Lưu kết quả assistant
                    st.session_state.chat_messages.append({
                        "role": "assistant",
                        "question": item["question"],
                        "answer": sample_res.get("answer"),
                        "sql": sample_res.get("sql"),
                        "df": sample_res.get("df"),
                        "chart_spec": sample_res.get("chart_spec"),
                        "latency_s": sample_res.get("latency_s", 0.0),
                        "from_sample": True,
                        "cached": False,
                        "llm_calls": 0,
                        "error": sample_res.get("error"),
                    })
                    st.rerun()

    st.write("")

    # 4. HIỂN THỊ LỊCH SỬ CHAT
    for msg_idx, msg in enumerate(st.session_state.chat_messages):
        role = msg.get("role", "assistant")

        if role == "user":
            with st.chat_message("user"):
                st.markdown(msg.get("content", ""))

        elif role == "assistant":
            with st.chat_message("assistant", avatar="🤖"):
                # Hiển thị huy hiệu nguồn gốc & thời gian thực thi
                render_meta_badges(msg)

                # Kiểm tra các trường hợp lỗi hoặc thông báo đặc biệt
                error_code = msg.get("error")
                if error_code == "QUOTA_EXHAUSTED":
                    st.info(
                        "⚠️ **Đã đạt hạn mức truy vấn AI hôm nay.** "
                        "Hạn mức miễn phí của Google Gemini đã hết lượt. "
                        "Bạn vẫn có thể nhấn vào các **Câu hỏi mẫu** ở trên để xem số liệu phân tích chuẩn xác mà không tốn lượt AI!"
                    )
                elif error_code == "MISSING_API_KEY":
                    st.warning(
                        "⚠️ **Chưa cấu hình GEMINI_API_KEY.** "
                        "Vui lòng thêm khóa API vào file `.env` để kích hoạt tính năng sinh SQL tự động. "
                        "Hiện tại bạn vẫn có thể trải nghiệm các **Câu hỏi mẫu** có sẵn ở trên."
                    )
                elif error_code == "SESSION_LIMIT_REACHED":
                    st.info(
                        "💡 **Bạn đã sử dụng hết 5 lượt gọi AI trong phiên này.** "
                        "Vui lòng nhấn nút **'Làm mới phiên chat'** ở thanh Sidebar bên trái hoặc trải nghiệm các **Câu hỏi mẫu** phía trên."
                    )
                else:
                    # Hiển thị câu trả lời diễn giải tiếng Việt
                    if msg.get("answer"):
                        st.markdown(msg.get("answer"))

                # Expander xem câu lệnh SQL
                if msg.get("sql"):
                    with st.expander("🔍 **Xem câu lệnh SQL đã thực thi**", expanded=False):
                        st.code(msg.get("sql"), language="sql")

                # Bảng kết quả (st.dataframe, tối đa 500 dòng)
                df_res = msg.get("df")
                if df_res is not None and isinstance(df_res, pd.DataFrame) and not df_res.empty:
                    st.markdown("**Bảng dữ liệu kết quả:**")
                    st.dataframe(df_res.head(500), use_container_width=True)

                    # Nút tải file CSV
                    csv_bytes = df_res.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
                    st.download_button(
                        label="📥 Tải kết quả dạng CSV",
                        data=csv_bytes,
                        file_name=f"ai_query_result_{msg_idx}.csv",
                        mime="text/csv",
                        key=f"dl_csv_{msg_idx}",
                    )

                # Biểu đồ trực quan hóa Plotly (nếu có chart_spec)
                chart_spec = msg.get("chart_spec")
                if chart_spec and df_res is not None and not df_res.empty:
                    fig = build_agent_chart(df_res, chart_spec)
                    if fig is not None:
                        st.markdown("**Biểu đồ trực quan hóa:**")
                        st.plotly_chart(fig, use_container_width=True, theme="streamlit")

                # Nút "Câu trả lời sai" (báo cáo & xóa cache)
                if msg.get("question") and not msg.get("from_sample"):
                    c_fb1, c_fb2 = st.columns([0.3, 0.7])
                    with c_fb1:
                        if not msg.get("reported_wrong"):
                            if st.button("🚩 Báo câu trả lời sai", key=f"btn_wrong_{msg_idx}", help="Xóa khỏi bộ nhớ đệm và ghi nhận vào nhật ký"):
                                # Xóa khỏi cache
                                delete_cached_query(msg["question"])
                                # Ghi log
                                log_interaction(
                                    question=msg["question"],
                                    sql=msg.get("sql"),
                                    status="reported_incorrect",
                                    row_count=len(df_res) if df_res is not None else 0,
                                    attempts=0,
                                    latency_s=0.0,
                                    error="User flagged incorrect answer",
                                    llm_calls=0,
                                )
                                msg["reported_wrong"] = True
                                st.toast("Đã xóa câu hỏi khỏi cache và ghi nhận phản hồi!", icon="✅")
                                st.rerun()
                        else:
                            st.caption("✅ Đã ghi nhận phản hồi câu trả lời chưa đúng.")

    # 5. KHUNG NHẬP CÂU HỎI (ST.CHAT_INPUT)
    user_prompt = st.chat_input("Nhập câu hỏi phân tích dữ liệu kinh doanh (ví dụ: 'Top 5 danh mục bán chạy nhất', 'Doanh thu theo bang')...")

    if user_prompt:
        # Thêm tin nhắn người dùng vào danh sách
        st.session_state.chat_messages.append({
            "role": "user",
            "content": user_prompt,
        })

        # Kiểm tra giới hạn gọi LLM trong phiên
        can_call_now, used_now, remaining_now = can_make_llm_call(
            st.session_state.chat_messages[:-1],  # Không tính câu vừa nhập
            limit=SESSION_LLM_LIMIT,
        )

        if not can_call_now:
            # Chặn nếu đã đạt giới hạn 5 lượt LLM trong phiên
            st.session_state.chat_messages.append({
                "role": "assistant",
                "question": user_prompt,
                "answer": (
                    f"Bạn đã sử dụng hết hạn mức {SESSION_LLM_LIMIT} lượt gọi AI trực tiếp trong phiên làm việc này. "
                    "Vui lòng nhấn nút **'Làm mới phiên chat'** ở thanh Sidebar bên trái để bắt đầu phiên mới, "
                    "hoặc sử dụng danh sách **Câu hỏi mẫu** phía trên (không giới hạn lượt gọi)."
                ),
                "sql": None,
                "df": None,
                "chart_spec": None,
                "latency_s": 0.0,
                "from_sample": False,
                "cached": False,
                "llm_calls": 0,
                "error": "SESSION_LIMIT_REACHED",
            })
            st.rerun()

        # Thực thi qua AI Agent
        with st.spinner("AI đang phân tích câu hỏi và truy vấn cơ sở dữ liệu..."):
            try:
                res = ask(user_prompt)
            except Exception as e:
                # Xử lý lỗi an toàn không in stack trace
                res = {
                    "sql": None,
                    "df": None,
                    "answer": f"Đã xảy ra lỗi khi xử lý câu hỏi: {str(e)}. Vui lòng thử lại hoặc chọn câu hỏi mẫu có sẵn.",
                    "chart_spec": None,
                    "error": str(e),
                    "attempts": 0,
                    "latency_s": 0.0,
                    "llm_calls": 0,
                }

        # Lưu phản hồi vào lịch sử
        st.session_state.chat_messages.append({
            "role": "assistant",
            "question": user_prompt,
            "answer": res.get("answer"),
            "sql": res.get("sql"),
            "df": res.get("df"),
            "chart_spec": res.get("chart_spec"),
            "latency_s": res.get("latency_s", 0.0),
            "from_sample": False,
            "cached": res.get("cached", False),
            "llm_calls": res.get("llm_calls", 0),
            "error": res.get("error"),
        })
        st.rerun()


if __name__ == "__main__":
    main()
