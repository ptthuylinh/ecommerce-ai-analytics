"""
Unit and integration tests for UC02:
- Anti-leakage validation & chronological splitting in train_delay_model.py
- Delay risk prediction & tier mapping in predict.py
- Olist-aware RFM scoring & segmentation in rfm.py
"""

import os
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from src.ml.predict import (
    classify_risk_tier,
    load_delay_model,
    load_model_metrics,
    predict_delay_risk,
    prepare_order_features,
)
from src.ml.rfm import (
    SEGMENT_PLAYBOOK,
    assign_rfm_segment,
    compute_rfm_analysis,
    score_and_segment_rfm,
    score_frequency_olist,
)
from src.ml.train_delay_model import (
    ALL_FEATURES,
    build_preprocessor,
    chronological_split,
)

FORBIDDEN_LEAKAGE_COLS = {
    "order_delivered_customer_date",
    "order_delivered_carrier_date",
    "review_score",
    "delivery_days",
    "delay_days",
    "is_late",
}


def test_features_strictly_exclude_post_purchase_leakage():
    """Ensure NO post-purchase or target columns exist in training feature schema."""
    assert FORBIDDEN_LEAKAGE_COLS.isdisjoint(set(ALL_FEATURES))
    assert "estimated_delivery_days" in ALL_FEATURES
    assert "is_same_state" in ALL_FEATURES
    assert "freight_ratio" in ALL_FEATURES


def test_chronological_split_preserves_time_order_and_computes_top_cats_on_train():
    """Verify chronological 80/20 split keeps train strictly before test and prevents category leakage."""
    rows = []
    for i in range(20):
        day = f"2018-01-{i+1:02d} 10:00:00"
        cat = "cat_train" if i < 16 else "cat_future_only"
        rows.append({
            "order_id": f"ord_{i:02d}",
            "order_purchase_timestamp": day,
            "raw_category": cat,
            "is_late": 1 if i % 5 == 0 else 0,
        })
    df = pd.DataFrame(rows).sample(frac=1.0, random_state=42)  # shuffle input intentionally

    train_df, test_df, top_15 = chronological_split(df, train_ratio=0.8)
    assert len(train_df) == 16
    assert len(test_df) == 4
    assert train_df["order_purchase_timestamp"].max() <= test_df["order_purchase_timestamp"].min()
    assert "cat_future_only" not in top_15
    assert (test_df["top_category"] == "other").all()


def test_prepare_order_features_and_predict_delay_risk():
    """Test single-row feature engineering and Pipeline inference on synthetic fitted model."""
    # Fit lightweight pipeline on tiny synthetic dataset
    synth_rows = []
    for i in range(30):
        cust_state = "AL" if i % 2 == 0 else "SP"
        sell_state = "SP"
        synth_rows.append({
            "estimated_delivery_days": 10.0 + (i % 5),
            "total_price": 100.0 + i * 5,
            "total_freight": 20.0 + (i % 4) * 10,
            "freight_ratio": 0.2 + (i % 3) * 0.05,
            "item_count": 1 + (i % 3),
            "total_weight_g": 500.0 + i * 100,
            "total_volume_cm3": 2000.0 + i * 200,
            "is_same_state": 1 if cust_state == sell_state else 0,
            "purchase_month": (i % 12) + 1,
            "purchase_dayofweek": i % 7,
            "customer_state": cust_state,
            "seller_state": sell_state,
            "top_category": "bed_bath_table" if i % 2 == 0 else "other",
            "is_late": 1 if i % 4 == 0 else 0,
        })
    synth_df = pd.DataFrame(synth_rows)
    pipe = Pipeline([
        ("preprocessor", build_preprocessor()),
        ("classifier", LogisticRegression(class_weight="balanced", max_iter=200, random_state=42)),
    ])
    pipe.fit(synth_df[ALL_FEATURES], synth_df["is_late"])

    result = predict_delay_risk(
        {
            "customer_state": "RJ",
            "seller_state": "SP",
            "category": "rare_unseen_cat",
            "estimated_delivery_days": 12,
            "total_price": 200.0,
            "total_freight": 40.0,
            "item_count": 2,
            "total_weight_g": 1500.0,
            "total_volume_cm3": 5000.0,
            "purchase_month": 11,
            "purchase_dayofweek": 0,
        },
        model=pipe,
        metrics={"top_15_categories": ["bed_bath_table"]},
    )

    assert 0.0 <= result["delay_probability"] <= 1.0
    assert result["risk_tier"] in {"Low", "Medium", "High"}
    assert result["features_used"]["is_same_state"] == 0
    assert abs(result["features_used"]["freight_ratio"] - 0.2) < 1e-6
    assert result["features_used"]["top_category"] == "other"


def test_classify_risk_tier_boundaries():
    """Verify operational risk tier thresholds."""
    assert classify_risk_tier(0.15)["tier"] == "Low"
    assert classify_risk_tier(0.35)["tier"] == "Medium"
    assert classify_risk_tier(0.64)["tier"] == "Medium"
    assert classify_risk_tier(0.65)["tier"] == "High"


def test_rfm_olist_aware_scoring_handles_frequency_skew():
    """Ensure rule-based Frequency scoring handles ~97% F=1 without pd.qcut errors."""
    assert score_frequency_olist(1) == 1
    assert score_frequency_olist(2) == 3
    assert score_frequency_olist(3) == 4
    assert score_frequency_olist(10) == 4

    # Synthetic 100-customer dataframe with 96% F=1
    rows = []
    for i in range(100):
        freq = 1 if i < 96 else (2 if i < 99 else 4)
        rows.append({
            "customer_unique_id": f"cust_{i:03d}",
            "customer_state": "SP",
            "last_purchase_ts": "2018-08-01 10:00:00",
            "recency": (i * 5) + 1,
            "frequency": freq,
            "monetary": float((100 - i) * 10 + 20),
        })
    df_scored = score_and_segment_rfm(pd.DataFrame(rows))

    assert len(df_scored) == 100
    assert set(df_scored["f_score"].unique()).issubset({1, 3, 4})
    assert set(df_scored["segment"].unique()).issubset(set(SEGMENT_PLAYBOOK.keys()))
    assert df_scored["recommended_action"].str.len().min() > 10

    # Verify repeat recent high-spender is Champions
    assert assign_rfm_segment(4, 4, 4) == "Champions"
    assert assign_rfm_segment(4, 1, 4) == "Recent Big Spenders"
    assert assign_rfm_segment(1, 1, 1) == "Hibernating"


@pytest.mark.integration
def test_persisted_model_and_rfm_on_real_db():
    """Integration check: verify lightweight model (<5MB), metrics JSON, and RFM on real DB."""
    model_path = os.path.join("models", "delay_model.pkl")
    assert os.path.exists(model_path)
    assert os.path.getsize(model_path) < 5 * 1024 * 1024

    model = load_delay_model()
    metrics = load_model_metrics()
    assert metrics["dataset"]["total_rows"] > 90000
    assert 0.5 < metrics["selected_metrics"]["roc_auc"] <= 1.0

    pred = predict_delay_risk(
        {"customer_state": "AL", "seller_state": "SP", "estimated_delivery_days": 15},
        model=model,
        metrics=metrics,
    )
    assert 0.0 <= pred["delay_probability"] <= 1.0

    df_rfm, summary, kpis = compute_rfm_analysis()
    assert kpis["total_unique_customers"] > 90000
    assert 1.0 < kpis["repeat_rate_pct"] < 10.0
    assert not summary.empty
