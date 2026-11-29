"""
Trang Phân tích Dự báo & Phân khúc Khách hàng (UC02 - Machine Learning & RFM).
Đồng bộ thiết kế Streamlit mặc định và bảng màu chuẩn từ 01_dashboard.py:
- Tab 1: Dự báo rủi ro giao hàng trễ (XGBoost Pipeline) & Minh bạch chỉ số mô hình
- Tab 2: Phân khúc khách hàng RFM (Olist-Aware Quantile + Rule-Based Scoring) & Export CSV
"""

import os
import sys
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Thêm thư mục gốc vào path để import các module từ src
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from src.ml.predict import (  # noqa: E402
    load_delay_model,
    load_model_metrics,
    predict_delay_risk,
)
from src.ml.rfm import compute_rfm_analysis  # noqa: E402
from src.ui.labels import (  # noqa: E402
    STATE_ORDER,
    category_label,
    format_kpi_value,
    state_label,
)
from src.ui.theme import (  # noqa: E402
    inject_css,
    register_plotly_template,
    render_sidebar_nav,
)

# 1. Cấu hình trang Streamlit
st.set_page_config(
    page_title="ML Prediction & Customer RFM | E-Commerce Analytics",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_css()
register_plotly_template()

# 2. Bảng màu chuẩn đồng bộ 01_dashboard.py
PRIMARY_COLOR = "#1E88E5"
ALERT_COLOR = "#E53935"
SECONDARY_COLOR = "#00897B"
WARNING_COLOR = "#FB8C00"

DOW_LABELS = {
    0: "Thứ 2",
    1: "Thứ 3",
    2: "Thứ 4",
    3: "Thứ 5",
    4: "Thứ 6",
    5: "Thứ 7",
    6: "Chủ nhật",
}


def show_chart(fig):
    """Hiển thị biểu đồ Plotly đồng bộ giao diện mặc định Streamlit."""
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig, use_container_width=True, theme="streamlit")


@st.cache_resource(show_spinner=False)
def get_cached_model_and_metrics():
    """Nạp mô hình XGBoost/Sklearn Pipeline và bộ chỉ số đánh giá từ đĩa (cache 1 lần)."""
    model = load_delay_model()
    metrics = load_model_metrics()
    return model, metrics


@st.cache_data(show_spinner=False)
def get_cached_rfm():
    """Tính toán phân khúc RFM trên đơn hàng giao thành công (cache trong RAM)."""
    return compute_rfm_analysis()


# ==============================================================================
# TAB 1: DỰ BÁO RỦI RO GIAO HÀNG TRỄ (UC02 PREDICTIVE ML)
# ==============================================================================

def render_delay_predictor_tab():
    st.subheader("🚚 Mô phỏng & Dự báo Rủi ro Giao hàng Trễ (Delivery Delay Risk)")
    st.caption(
        "Chỉ sử dụng các đặc trưng biết trước tại thời điểm khách đặt hàng (Anti-Leakage), "
        "tuyệt đối không dùng dữ liệu sau khi giao hàng hoặc điểm đánh giá."
    )

    try:
        model, metrics = get_cached_model_and_metrics()
    except FileNotFoundError as exc:
        st.error(f"⚠️ Chưa tìm thấy tệp mô hình: {exc}")
        return

    top_15_cats = metrics.get("top_15_categories", ["other"])
    cat_options = top_15_cats + (["other"] if "other" not in top_15_cats else [])

    col_form, col_result = st.columns([1.15, 1.0], gap="large")

    with col_form:
        with st.container(border=True):
            st.markdown("#### 📦 Thông số đơn hàng giả lập")
            c1, c2 = st.columns(2)
            with c1:
                customer_state = st.selectbox(
                    "Bang khách hàng (Điểm đến)",
                    options=STATE_ORDER,
                    index=STATE_ORDER.index("RJ") if "RJ" in STATE_ORDER else 0,
                    format_func=state_label,
                )
                category = st.selectbox(
                    "Danh mục sản phẩm",
                    options=cat_options,
                    format_func=lambda x: "Khác (Ngoài Top 15)" if x == "other" else category_label(x),
                )
                total_price = st.number_input(
                    "Tổng giá trị sản phẩm (R$)",
                    min_value=1.0,
                    max_value=20000.0,
                    value=150.0,
                    step=10.0,
                )
                total_weight_g = st.number_input(
                    "Tổng trọng lượng (gram)",
                    min_value=10.0,
                    max_value=50000.0,
                    value=1500.0,
                    step=100.0,
                )
                purchase_month = st.selectbox(
                    "Tháng đặt hàng",
                    options=list(range(1, 13)),
                    index=10,
                    format_func=lambda m: f"Tháng {m}",
                )

            with c2:
                seller_state = st.selectbox(
                    "Bang người bán (Điểm xuất phát)",
                    options=STATE_ORDER,
                    index=STATE_ORDER.index("SP") if "SP" in STATE_ORDER else 0,
                    format_func=state_label,
                )
                estimated_delivery_days = st.slider(
                    "Số ngày giao dự kiến cam kết (SLA)",
                    min_value=1,
                    max_value=60,
                    value=14,
                )
                total_freight = st.number_input(
                    "Phí vận chuyển (R$)",
                    min_value=0.0,
                    max_value=2000.0,
                    value=28.0,
                    step=2.0,
                )
                total_volume_cm3 = st.number_input(
                    "Thể tích kiện hàng (cm³)",
                    min_value=100.0,
                    max_value=500000.0,
                    value=6000.0,
                    step=500.0,
                )
                purchase_dayofweek = st.selectbox(
                    "Thứ đặt hàng",
                    options=list(DOW_LABELS.keys()),
                    index=0,
                    format_func=lambda d: DOW_LABELS[d],
                )

            item_count = st.slider("Số lượng sản phẩm trong đơn", min_value=1, max_value=15, value=1)

    order_payload = {
        "customer_state": customer_state,
        "seller_state": seller_state,
        "category": category,
        "estimated_delivery_days": estimated_delivery_days,
        "total_price": total_price,
        "total_freight": total_freight,
        "item_count": item_count,
        "total_weight_g": total_weight_g,
        "total_volume_cm3": total_volume_cm3,
        "purchase_month": purchase_month,
        "purchase_dayofweek": purchase_dayofweek,
    }
    pred = predict_delay_risk(order_payload, model=model, metrics=metrics)

    with col_result:
        with st.container(border=True):
            st.markdown("#### 🎯 Kết quả đánh giá rủi ro")
            prob_pct = pred["delay_percentage"]

            fig_gauge = go.Figure(
                go.Indicator(
                    mode="gauge+number",
                    value=prob_pct,
                    number={"suffix": "%", "font": {"size": 40}},
                    title={"text": "Xác suất giao trễ dự báo", "font": {"size": 16}},
                    gauge={
                        "axis": {"range": [0, 100], "tickwidth": 1},
                        "bar": {"color": pred["risk_color"]},
                        "steps": [
                            {"range": [0, 35], "color": "rgba(0, 137, 123, 0.22)"},
                            {"range": [35, 65], "color": "rgba(251, 140, 0, 0.22)"},
                            {"range": [65, 100], "color": "rgba(229, 57, 53, 0.25)"},
                        ],
                        "threshold": {
                            "line": {"color": ALERT_COLOR, "width": 3},
                            "thickness": 0.75,
                            "value": 50,
                        },
                    },
                )
            )
            fig_gauge.update_layout(height=270, margin=dict(l=20, r=20, t=45, b=10))
            show_chart(fig_gauge)

            m1, m2, m3 = st.columns(3)
            m1.metric("Mức độ rủi ro", pred["risk_tier"])
            m2.metric("Cùng bang", "Có" if customer_state == seller_state else "Không (Liên bang)")
            freight_ratio_pct = (total_freight / total_price * 100) if total_price > 0 else 0.0
            m3.metric("Tỷ lệ cước/giá", f"{freight_ratio_pct:.1f}%")

            if pred["risk_tier"] == "High":
                st.error(f"🚨 **{pred['risk_tier_vi']}**\n\n{pred['action_recommendation']}")
            elif pred["risk_tier"] == "Medium":
                st.warning(f"⚠️ **{pred['risk_tier_vi']}**\n\n{pred['action_recommendation']}")
            else:
                st.success(f"✅ **{pred['risk_tier_vi']}**\n\n{pred['action_recommendation']}")

    # Phần Minh bạch mô hình (Model Transparency)
    st.write("")
    st.divider()
    st.subheader("🔬 Minh bạch Mô hình & Đánh giá Định lượng (Model Transparency)")

    if not metrics:
        st.info("Chưa có dữ liệu `models/model_metrics.json`.")
        return

    ds_info = metrics.get("dataset", {})
    selected_name = metrics.get("selected_model", "XGBoost")
    selected_m = metrics.get("selected_metrics", {})

    st.markdown(
        f"- **Mô hình triển khai:** `{selected_name}` (Dung lượng: `{metrics.get('model_size_mb', 0)} MB`)\n"
        f"- **Chiến lược chia tập dữ liệu:** {metrics.get('split_strategy')} "
        f"(Train: `{ds_info.get('train_rows', 0):,}` đơn [{ds_info.get('train_date_range', ['',''])[0]} → {ds_info.get('train_date_range', ['',''])[1]}] | "
        f"Test tương lai: `{ds_info.get('test_rows', 0):,}` đơn [{ds_info.get('test_date_range', ['',''])[0]} → {ds_info.get('test_date_range', ['',''])[1]}])\n"
        f"- **Tỷ lệ mất cân bằng lớp (Late rate):** `{ds_info.get('overall_late_rate', 0)*100:.2f}%` "
        f"(xử lý bằng `scale_pos_weight = {ds_info.get('scale_pos_weight', 1)}`)"
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("ROC-AUC (Test)", f"{selected_m.get('roc_auc', 0):.4f}")
    k2.metric("PR-AUC (Test)", f"{selected_m.get('pr_auc', 0):.4f}")
    k3.metric("Recall (Bắt đơn trễ)", f"{selected_m.get('recall', 0)*100:.1f}%")
    k4.metric("Precision / F1", f"{selected_m.get('precision', 0)*100:.1f}% / {selected_m.get('f1', 0):.3f}")

    c_comp, c_imp = st.columns([1.0, 1.2], gap="large")

    with c_comp:
        with st.container(border=True):
            st.markdown("##### 📊 So sánh Baseline vs Challenger (Chronological Test Set)")
            comp_rows = []
            for m_name, m_vals in metrics.get("models", {}).items():
                comp_rows.append({
                    "Mô hình": m_name,
                    "ROC-AUC": m_vals.get("roc_auc"),
                    "PR-AUC": m_vals.get("pr_auc"),
                    "Recall": m_vals.get("recall"),
                    "Precision": m_vals.get("precision"),
                    "F1-Score": m_vals.get("f1"),
                })
            st.dataframe(pd.DataFrame(comp_rows), use_container_width=True, hide_index=True)

            cm = selected_m.get("confusion_matrix", {})
            if cm:
                st.caption(
                    f"Confusion Matrix ({selected_name}): "
                    f"TN={cm.get('tn', 0):,} | FP={cm.get('fp', 0):,} | "
                    f"FN={cm.get('fn', 0):,} | TP={cm.get('tp', 0):,}"
                )

    with c_imp:
        with st.container(border=True):
            st.markdown("##### 🏆 Top 10 Đặc trưng ảnh hưởng mạnh nhất (Signed Impact)")
            imp_list = metrics.get("top_10_feature_importances", [])
            if imp_list:
                df_imp = pd.DataFrame(imp_list)
                x_col = "coefficient" if "coefficient" in df_imp.columns else "importance"
                if "direction" not in df_imp.columns:
                    df_imp["direction"] = "Feature Importance (Magnitude)"
                df_imp = df_imp.sort_values("importance", ascending=True)

                color_map = {
                    "Increases Delay Risk (+)": ALERT_COLOR,
                    "Reduces Delay Risk (-)": SECONDARY_COLOR,
                    "Feature Importance (Magnitude)": PRIMARY_COLOR,
                }
                fig_imp = px.bar(
                    df_imp,
                    x=x_col,
                    y="feature",
                    orientation="h",
                    color="direction",
                    color_discrete_map=color_map,
                    custom_data=["direction", x_col],
                    labels={
                        x_col: "Hệ số tác động (Signed Coefficient)",
                        "feature": "Đặc trưng",
                        "direction": "Chiều tác động",
                    },
                )
                fig_imp.add_vline(x=0, line_color="#94A3B8", line_width=1)
                fig_imp.update_traces(
                    hovertemplate=(
                        "<b>%{y}</b><br>"
                        "Tác động: %{customdata[0]}<br>"
                        "Giá trị hệ số: %{customdata[1]:+.4f}<extra></extra>"
                    )
                )
                fig_imp.update_layout(
                    height=350,
                    margin=dict(l=10, r=20, t=20, b=20),
                    legend=dict(
                        orientation="h",
                        yanchor="bottom",
                        y=1.02,
                        xanchor="left",
                        x=0,
                        title=None,
                    ),
                )
                show_chart(fig_imp)


# ==============================================================================
# TAB 2: PHÂN KHÚC KHÁCH HÀNG RFM (CUSTOMER SEGMENTATION)
# ==============================================================================

def render_rfm_tab():
    st.subheader("👥 Phân khúc Khách hàng theo Mô hình RFM (Olist-Aware)")
    st.caption(
        "Gom nhóm theo `customer_unique_id` trên các đơn hàng giao thành công. "
        "Sử dụng phân vị (1–4) cho Recency & Monetary và phân ngưỡng quy tắc cho Frequency "
        "(1 đơn → 1, 2 đơn → 3, ≥3 đơn → 4) nhằm xử lý đặc thù ~97% khách hàng Olist mua 1 lần."
    )

    with st.spinner("Đang tổng hợp dữ liệu RFM từ CSDL..."):
        df_rfm, df_summary, kpis = get_cached_rfm()

    if df_rfm.empty or df_summary.empty:
        st.info("Không có dữ liệu khách hàng để phân tích RFM.")
        return

    # 3 Thẻ KPI tổng quan
    c1, c2, c3 = st.columns(3)
    with c1:
        with st.container(border=True):
            st.metric(
                label="👥 Tổng khách hàng duy nhất",
                value=f"{kpis['total_unique_customers']:,}",
            )
    with c2:
        with st.container(border=True):
            st.metric(
                label="🔄 Tỷ lệ khách mua lại (Repeat Rate)",
                value=f"{kpis['repeat_rate_pct']:.2f}%",
                help=f"{kpis['repeat_customers']:,} khách hàng có từ 2 đơn hàng trở lên.",
            )
    with c3:
        with st.container(border=True):
            st.metric(
                label="🏆 Nhóm đóng góp doanh thu cao nhất",
                value=kpis["top_revenue_segment"],
                help=f"Tổng doanh thu toàn bộ tập phân tích: R$ {kpis['total_revenue']:,.2f}",
            )

    st.write("")

    # Treemap trực quan hóa
    col_tree, col_metric_sel = st.columns([3, 1])
    with col_metric_sel:
        size_metric = st.radio(
            "Kích thước ô Treemap theo:",
            options=["total_revenue", "customer_count"],
            format_func=lambda x: "Tổng doanh thu (R$)" if x == "total_revenue" else "Số lượng khách hàng",
        )

    fig_tree = px.treemap(
        df_summary,
        path=["segment"],
        values=size_metric,
        color="segment",
        color_discrete_map={row["segment"]: row["color"] for _, row in df_summary.iterrows()},
        custom_data=["customer_count", "customer_share_pct", "total_revenue", "revenue_share_pct", "avg_recency"],
    )
    fig_tree.update_traces(
        texttemplate="<b>%{label}</b><br>%{customdata[0]:,} KH (%{customdata[1]}%)<br>R$ %{customdata[2]:,.0f} (%{customdata[3]}%)",
        hovertemplate=(
            "<b>%{label}</b><br>"
            "Số khách hàng: %{customdata[0]:,} (%{customdata[1]}%)<br>"
            "Doanh thu: R$ %{customdata[2]:,.2f} (%{customdata[3]}%)<br>"
            "Recency trung bình: %{customdata[4]} ngày<extra></extra>"
        ),
    )
    fig_tree.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10))
    show_chart(fig_tree)

    # Bảng tổng hợp & Gợi ý hành động Marketing
    st.markdown("#### 📋 Bảng tổng hợp Phân khúc & Chiến lược Marketing đề xuất")
    display_summary = df_summary[
        [
            "segment",
            "customer_count",
            "customer_share_pct",
            "total_revenue",
            "revenue_share_pct",
            "avg_recency",
            "avg_frequency",
            "avg_monetary",
            "recommended_action",
        ]
    ].rename(
        columns={
            "segment": "Phân khúc",
            "customer_count": "Số khách hàng",
            "customer_share_pct": "Tỷ trọng KH (%)",
            "total_revenue": "Tổng doanh thu (R$)",
            "revenue_share_pct": "Tỷ trọng DT (%)",
            "avg_recency": "Recency TB (ngày)",
            "avg_frequency": "Frequency TB",
            "avg_monetary": "Monetary TB (R$)",
            "recommended_action": "Hành động đề xuất",
        }
    )
    st.dataframe(display_summary, use_container_width=True, hide_index=True)

    # Xuất danh sách khách hàng theo phân khúc
    st.divider()
    st.markdown("#### 📥 Trích xuất danh sách khách hàng cho chiến dịch Marketing")
    seg_choices = ["Tất cả phân khúc"] + df_summary["segment"].tolist()
    chosen_seg = st.selectbox("Chọn phân khúc cần xuất CSV:", options=seg_choices)

    if chosen_seg == "Tất cả phân khúc":
        df_export = df_rfm
    else:
        df_export = df_rfm[df_rfm["segment"] == chosen_seg]

    st.caption(f"Tìm thấy **{len(df_export):,}** khách hàng thuộc lựa chọn hiện tại (giới hạn tải tối đa 100.000 dòng).")
    csv_bytes = df_export[
        ["customer_unique_id", "customer_state", "recency", "frequency", "monetary", "rfm_code", "segment", "recommended_action"]
    ].to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")

    st.download_button(
        label=f"📥 Tải danh sách {chosen_seg} (.csv)",
        data=csv_bytes,
        file_name=f"olist_rfm_{chosen_seg.lower().replace(' ', '_').replace('/', '_')}.csv",
        mime="text/csv",
    )


# ==============================================================================
# HÀM MAIN
# ==============================================================================

def main():
    with st.sidebar:
        st.markdown("### 🧠 ML & RFM Analytics")
        st.caption("UC02: Dự báo rủi ro vận hành & Phân khúc khách hàng")
        st.divider()
        render_sidebar_nav()

    st.title("🧠 Machine Learning & Customer Intelligence (UC02)")
    st.markdown(
        "Phân hệ phân tích dự báo và phân hạng khách hàng: "
        "**Dự báo rủi ro giao hàng trễ (ML Pipeline)** trước khi giao vận và **Phân khúc khách hàng RFM** phục vụ chiến dịch giữ chân."
    )
    st.divider()

    tab_delay, tab_rfm = st.tabs([
        "🚚 Dự báo rủi ro giao hàng trễ",
        "👥 Phân khúc khách hàng RFM",
    ])

    with tab_delay:
        render_delay_predictor_tab()

    with tab_rfm:
        render_rfm_tab()


if __name__ == "__main__":
    main()
