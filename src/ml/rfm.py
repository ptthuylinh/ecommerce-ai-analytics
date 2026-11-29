"""
Customer RFM Segmentation Module (UC02).

Queries delivered orders grouped by `customer_unique_id` (natural persons, NOT per-order `customer_id`),
uses Olist-aware scoring (quantile scoring 1-4 for Recency & Monetary, rule-based scoring for Frequency
to handle ~97% single-order skew), and generates actionable marketing segments.
"""

import os
import sqlite3
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
DEFAULT_DB_PATH = os.path.join(ROOT_DIR, "data", "ecommerce.db")

SEGMENT_PLAYBOOK: Dict[str, Dict[str, str]] = {
    "Champions": {
        "label_vi": "Khách hàng VIP (Champions)",
        "color": "#1E88E5",
        "action": "Mời vào chương trình VIP Loyalty, ưu tiên CSKH 1-1, tặng quyền truy cập sớm sản phẩm mới (không cần giảm giá sâu).",
    },
    "Loyal Customers": {
        "label_vi": "Khách trung thành (Loyal Customers)",
        "color": "#00897B",
        "action": "Bán chéo (Cross-sell) phụ kiện liên quan và tặng ưu đãi miễn phí vận chuyển (Freeship) để nâng giá trị đơn (AOV).",
    },
    "Recent Big Spenders": {
        "label_vi": "Khách mới chi tiêu lớn (Recent Big Spenders)",
        "color": "#8E24AA",
        "action": "Gửi chiến dịch kích hoạt đơn hàng thứ 2 trong vòng 30 ngày kèm voucher cảm ơn giá trị cố định.",
    },
    "Regular / Active": {
        "label_vi": "Khách mới / Hoạt động (Regular / Active)",
        "color": "#38BDF8",
        "action": "Gửi chuỗi email onboarding giới thiệu danh mục bán chạy và gợi ý combo tiết kiệm để tạo thói quen mua lặp lại.",
    },
    "At Risk": {
        "label_vi": "Nguy cơ rời bỏ (At Risk)",
        "color": "#FB8C00",
        "action": "Kích hoạt chiến dịch Win-back khẩn cấp với mã giảm giá cá nhân hóa 10-15% có thời hạn trước khi khách ngủ đông.",
    },
    "Hibernating": {
        "label_vi": "Ngủ đông / Lâu chưa quay lại (Hibernating)",
        "color": "#E53935",
        "action": "Tái tiếp cận chi phí thấp qua thông báo theo mùa (Seasonal Sale / Black Friday); tránh dồn ngân sách quảng cáo đắt đỏ.",
    },
}


def load_customer_rfm_raw(db_path: Optional[str] = None) -> pd.DataFrame:
    """
    Query aggregated Recency, Frequency, Monetary metrics per `customer_unique_id`
    from delivered orders using read-only SQLite URI and CTE payment aggregation (no fan-out).
    """
    target_db = db_path or os.getenv("ECOMMERCE_DB_PATH") or DEFAULT_DB_PATH
    abs_db = os.path.abspath(target_db).replace("\\", "/")
    conn = sqlite3.connect(f"file:{abs_db}?mode=ro", uri=True)

    # CTE prevents payment fan-out; groups strictly by customer_unique_id
    query = """
    WITH order_pay AS (
        SELECT
            order_id,
            SUM(payment_value) AS order_revenue
        FROM order_payments
        GROUP BY order_id
    )
    SELECT
        c.customer_unique_id,
        MAX(c.customer_state) AS customer_state,
        MAX(o.order_purchase_timestamp) AS last_purchase_ts,
        COUNT(DISTINCT o.order_id) AS frequency,
        ROUND(COALESCE(SUM(op.order_revenue), 0.0), 2) AS monetary
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    LEFT JOIN order_pay op ON o.order_id = op.order_id
    WHERE o.order_status = 'delivered'
      AND o.order_purchase_timestamp IS NOT NULL
    GROUP BY c.customer_unique_id;
    """
    df = pd.read_sql_query(query, conn)
    conn.close()

    if df.empty:
        return pd.DataFrame(
            columns=["customer_unique_id", "customer_state", "last_purchase_ts", "recency", "frequency", "monetary"]
        )

    last_ts = pd.to_datetime(df["last_purchase_ts"])
    ref_date = last_ts.max().normalize() + pd.Timedelta(days=1)
    df["recency"] = (ref_date - last_ts.dt.normalize()).dt.days.clip(lower=1).astype(int)
    df["frequency"] = df["frequency"].astype(int)
    df["monetary"] = df["monetary"].astype(float).clip(lower=0.0)
    return df


def _safe_quantile_score(series: pd.Series, ascending_best: bool = False) -> pd.Series:
    """
    Compute 1-4 quantile scores robustly even when datasets are small or have ties.
    If `ascending_best` is False (like Recency), smaller values get score 4.
    If `ascending_best` is True (like Monetary), larger values get score 4.
    """
    n = len(series)
    if n == 0:
        return pd.Series([], dtype=int)
    if n < 4:
        ranks = series.rank(method="first", ascending=ascending_best)
        # Map smallest rank to 1..n
        return ranks.astype(int).clip(1, 4)

    ranked = series.rank(method="first")
    labels = [1, 2, 3, 4] if ascending_best else [4, 3, 2, 1]
    return pd.qcut(ranked, q=4, labels=labels).astype(int)


def score_frequency_olist(frequency: int) -> int:
    """
    Olist-aware rule-based Frequency score (avoids pd.qcut failure on ~97% F=1):
    - 1 order  -> 1
    - 2 orders -> 3
    - >=3 orders -> 4
    """
    if frequency >= 3:
        return 4
    if frequency == 2:
        return 3
    return 1


def assign_rfm_segment(r_score: int, f_score: int, m_score: int) -> str:
    """Assign an actionable business segment given R (1-4), F (1/3/4), M (1-4) scores."""
    if f_score >= 3 and r_score >= 3 and m_score >= 3:
        return "Champions"
    if f_score >= 3 and r_score >= 3:
        return "Loyal Customers"
    if f_score >= 3 and r_score <= 2:
        return "At Risk"
    if f_score == 1 and r_score >= 3 and m_score >= 3:
        return "Recent Big Spenders"
    if f_score == 1 and r_score >= 3:
        return "Regular / Active"
    if f_score == 1 and r_score == 2 and m_score >= 3:
        return "At Risk"
    return "Hibernating"


def score_and_segment_rfm(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Apply Olist-aware RFM scoring and segment assignment to raw customer RFM table."""
    if df_raw.empty:
        return df_raw.copy()

    df = df_raw.copy()
    df["r_score"] = _safe_quantile_score(df["recency"], ascending_best=False)
    df["f_score"] = df["frequency"].apply(score_frequency_olist).astype(int)
    df["m_score"] = _safe_quantile_score(df["monetary"], ascending_best=True)

    df["rfm_code"] = (
        df["r_score"].astype(str)
        + df["f_score"].astype(str)
        + df["m_score"].astype(str)
    )
    df["segment"] = [
        assign_rfm_segment(r, f, m)
        for r, f, m in zip(df["r_score"], df["f_score"], df["m_score"])
    ]
    df["segment_vi"] = df["segment"].map(lambda s: SEGMENT_PLAYBOOK[s]["label_vi"])
    df["recommended_action"] = df["segment"].map(lambda s: SEGMENT_PLAYBOOK[s]["action"])
    return df


def compute_rfm_analysis(
    db_path: Optional[str] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """
    Run full RFM pipeline on `ecommerce.db` and return:
    1. Customer-level scored RFM DataFrame
    2. Segment summary DataFrame (counts, revenue shares, averages, marketing actions)
    3. KPI overview dictionary
    """
    df_raw = load_customer_rfm_raw(db_path=db_path)
    df_rfm = score_and_segment_rfm(df_raw)

    if df_rfm.empty:
        return df_rfm, pd.DataFrame(), {
            "total_unique_customers": 0,
            "repeat_customers": 0,
            "repeat_rate_pct": 0.0,
            "total_revenue": 0.0,
            "top_revenue_segment": "N/A",
        }

    total_customers = int(len(df_rfm))
    total_revenue = float(df_rfm["monetary"].sum())
    repeat_customers = int((df_rfm["frequency"] >= 2).sum())
    repeat_rate_pct = round((repeat_customers / total_customers) * 100.0, 2)

    summary = (
        df_rfm.groupby("segment", as_index=False)
        .agg(
            customer_count=("customer_unique_id", "count"),
            total_revenue=("monetary", "sum"),
            avg_recency=("recency", "mean"),
            avg_frequency=("frequency", "mean"),
            avg_monetary=("monetary", "mean"),
        )
        .sort_values("total_revenue", ascending=False)
        .reset_index(drop=True)
    )

    summary["customer_share_pct"] = (summary["customer_count"] / total_customers * 100.0).round(2)
    summary["revenue_share_pct"] = (
        np.where(total_revenue > 0, summary["total_revenue"] / total_revenue * 100.0, 0.0)
    ).round(2)
    summary["total_revenue"] = summary["total_revenue"].round(2)
    summary["avg_recency"] = summary["avg_recency"].round(1)
    summary["avg_frequency"] = summary["avg_frequency"].round(2)
    summary["avg_monetary"] = summary["avg_monetary"].round(2)
    summary["segment_vi"] = summary["segment"].map(lambda s: SEGMENT_PLAYBOOK[s]["label_vi"])
    summary["color"] = summary["segment"].map(lambda s: SEGMENT_PLAYBOOK[s]["color"])
    summary["recommended_action"] = summary["segment"].map(lambda s: SEGMENT_PLAYBOOK[s]["action"])

    top_rev_seg = str(summary.iloc[0]["segment"]) if not summary.empty else "N/A"
    kpis = {
        "total_unique_customers": total_customers,
        "repeat_customers": repeat_customers,
        "repeat_rate_pct": repeat_rate_pct,
        "total_revenue": round(total_revenue, 2),
        "top_revenue_segment": top_rev_seg,
    }

    return df_rfm, summary, kpis
