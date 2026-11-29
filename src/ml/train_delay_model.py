"""
Training pipeline for Delivery Delay Risk Prediction (UC02).

Strictly enforces anti-leakage rules:
- Only uses features known at order purchase time.
- Uses a chronological (time-based) 80/20 train/test split ordered by purchase timestamp.
- Computes Top 15 categories strictly on the training set to prevent data leakage.
- Compares LogisticRegression (baseline) vs XGBClassifier with class-imbalance weighting.
- Saves the winning sklearn Pipeline to models/delay_model.pkl and metrics to models/model_metrics.json.
"""

import json
import os
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
DEFAULT_DB_PATH = os.path.join(ROOT_DIR, "data", "ecommerce.db")
DEFAULT_SELLER_STATES_PATH = os.path.join(os.path.dirname(__file__), "seller_states.json")
DEFAULT_MODEL_PATH = os.path.join(ROOT_DIR, "models", "delay_model.pkl")
DEFAULT_METRICS_PATH = os.path.join(ROOT_DIR, "models", "model_metrics.json")

NUMERIC_FEATURES: List[str] = [
    "estimated_delivery_days",
    "total_price",
    "total_freight",
    "freight_ratio",
    "item_count",
    "total_weight_g",
    "total_volume_cm3",
    "is_same_state",
    "purchase_month",
    "purchase_dayofweek",
]

CATEGORICAL_FEATURES: List[str] = [
    "customer_state",
    "seller_state",
    "top_category",
]

ALL_FEATURES: List[str] = NUMERIC_FEATURES + CATEGORICAL_FEATURES


def load_seller_state_map(seller_states_path: Optional[str] = None) -> Dict[str, str]:
    """Load seller_id -> seller_state mapping from tracked JSON lookup."""
    path = seller_states_path or DEFAULT_SELLER_STATES_PATH
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_training_dataset(
    db_path: Optional[str] = None,
    seller_states_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Extract order-level features (strictly known at purchase time) and `is_late` target
    from delivered orders in SQLite using read-only URI mode.
    """
    target_db = db_path or os.getenv("ECOMMERCE_DB_PATH") or DEFAULT_DB_PATH
    abs_db = os.path.abspath(target_db).replace("\\", "/")
    conn = sqlite3.connect(f"file:{abs_db}?mode=ro", uri=True)

    # Order-level aggregation of items + primary item attributes (highest price item)
    # Anti-leakage: excludes order_delivered_carrier_date, review_score, and post-purchase fields
    query = """
    WITH item_agg AS (
        SELECT
            oi.order_id,
            SUM(oi.price) AS total_price,
            SUM(oi.freight_value) AS total_freight,
            COUNT(*) AS item_count,
            SUM(COALESCE(p.product_weight_g, 0.0)) AS total_weight_g,
            SUM(
                COALESCE(p.product_length_cm, 0.0)
                * COALESCE(p.product_height_cm, 0.0)
                * COALESCE(p.product_width_cm, 0.0)
            ) AS total_volume_cm3
        FROM order_items oi
        LEFT JOIN products p ON oi.product_id = p.product_id
        GROUP BY oi.order_id
    ),
    primary_item AS (
        SELECT
            oi.order_id,
            oi.seller_id,
            COALESCE(p.product_category_name_english, 'others') AS raw_category,
            ROW_NUMBER() OVER (
                PARTITION BY oi.order_id
                ORDER BY oi.price DESC, oi.order_item_id ASC
            ) AS rn
        FROM order_items oi
        LEFT JOIN products p ON oi.product_id = p.product_id
    )
    SELECT
        o.order_id,
        o.order_purchase_timestamp,
        o.order_estimated_delivery_date,
        o.order_delivered_customer_date,
        c.customer_state,
        ia.total_price,
        ia.total_freight,
        ia.item_count,
        ia.total_weight_g,
        ia.total_volume_cm3,
        pi.seller_id,
        pi.raw_category,
        CASE
            WHEN date(o.order_delivered_customer_date) > date(o.order_estimated_delivery_date)
            THEN 1
            ELSE 0
        END AS is_late
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN item_agg ia ON o.order_id = ia.order_id
    JOIN primary_item pi ON o.order_id = pi.order_id AND pi.rn = 1
    WHERE o.order_status = 'delivered'
      AND o.order_purchase_timestamp IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
      AND o.order_delivered_customer_date IS NOT NULL
    ORDER BY o.order_purchase_timestamp ASC, o.order_id ASC;
    """
    df = pd.read_sql_query(query, conn)
    conn.close()

    seller_map = load_seller_state_map(seller_states_path)

    purchase_ts = pd.to_datetime(df["order_purchase_timestamp"])
    estimated_ts = pd.to_datetime(df["order_estimated_delivery_date"])

    df["estimated_delivery_days"] = (
        (estimated_ts - purchase_ts).dt.total_seconds() / 86400.0
    ).clip(lower=1.0)
    df["total_price"] = df["total_price"].astype(float).clip(lower=0.0)
    df["total_freight"] = df["total_freight"].astype(float).clip(lower=0.0)
    df["freight_ratio"] = np.where(
        df["total_price"] > 0,
        df["total_freight"] / df["total_price"],
        0.0,
    )
    df["item_count"] = df["item_count"].astype(int)
    df["total_weight_g"] = df["total_weight_g"].astype(float).clip(lower=0.0)
    df["total_volume_cm3"] = df["total_volume_cm3"].astype(float).clip(lower=0.0)

    df["customer_state"] = df["customer_state"].fillna("UNKNOWN").astype(str).str.upper()
    df["seller_state"] = (
        df["seller_id"].map(seller_map).fillna("UNKNOWN").astype(str).str.upper()
    )
    df["is_same_state"] = (df["customer_state"] == df["seller_state"]).astype(int)

    df["purchase_month"] = purchase_ts.dt.month.astype(int)
    df["purchase_dayofweek"] = purchase_ts.dt.dayofweek.astype(int)
    df["raw_category"] = df["raw_category"].fillna("others").astype(str)
    df["is_late"] = df["is_late"].astype(int)

    return df


def chronological_split(
    df: pd.DataFrame,
    train_ratio: float = 0.8,
) -> Tuple[pd.DataFrame, pd.DataFrame, List[str]]:
    """
    Split dataset chronologically (no shuffling) and compute Top 15 categories
    exclusively on the training split to avoid target/distribution leakage.
    """
    df_sorted = df.sort_values(
        ["order_purchase_timestamp", "order_id"], ascending=[True, True]
    ).reset_index(drop=True)

    split_idx = int(len(df_sorted) * train_ratio)
    train_df = df_sorted.iloc[:split_idx].copy()
    test_df = df_sorted.iloc[split_idx:].copy()

    top_15_categories = (
        train_df["raw_category"].value_counts().head(15).index.tolist()
    )
    train_df["top_category"] = np.where(
        train_df["raw_category"].isin(top_15_categories),
        train_df["raw_category"],
        "other",
    )
    test_df["top_category"] = np.where(
        test_df["raw_category"].isin(top_15_categories),
        test_df["raw_category"],
        "other",
    )

    return train_df, test_df, top_15_categories


def build_preprocessor() -> ColumnTransformer:
    """Create preprocessing transformer for numeric and categorical purchase-time features."""
    numeric_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_transformer = OneHotEncoder(
        handle_unknown="ignore",
        sparse_output=False,
    )
    return ColumnTransformer(
        transformers=[
            ("num", numeric_transformer, NUMERIC_FEATURES),
            ("cat", categorical_transformer, CATEGORICAL_FEATURES),
        ]
    )


def evaluate_classifier(
    pipeline: Pipeline,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    threshold: float = 0.5,
) -> Dict[str, Any]:
    """Compute classification metrics, ROC-AUC, PR-AUC, and confusion matrix."""
    y_prob = pipeline.predict_proba(X_test)[:, 1]
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_test, y_pred)

    return {
        "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_test, y_prob)), 4),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "threshold": threshold,
        "confusion_matrix": {
            "tn": int(cm[0, 0]),
            "fp": int(cm[0, 1]),
            "fn": int(cm[1, 0]),
            "tp": int(cm[1, 1]),
        },
    }


def extract_top_feature_importances(
    pipeline: Pipeline,
    top_n: int = 10,
) -> List[Dict[str, Any]]:
    """
    Extract readable feature importances from a fitted sklearn Pipeline.
    For linear models with coef_, preserves signed coefficients and risk direction.
    """
    preprocessor = pipeline.named_steps["preprocessor"]
    model = pipeline.named_steps["classifier"]

    raw_names = preprocessor.get_feature_names_out()
    clean_names = [
        name.replace("num__", "").replace("cat__", "") for name in raw_names
    ]

    if hasattr(model, "coef_"):
        raw_vals = model.coef_[0]
        pairs = sorted(
            zip(clean_names, raw_vals),
            key=lambda x: abs(float(x[1])),
            reverse=True,
        )[:top_n]
        return [
            {
                "feature": feat,
                "coefficient": round(float(val), 5),
                "importance": round(abs(float(val)), 5),
                "direction": (
                    "Increases Delay Risk (+)"
                    if float(val) >= 0
                    else "Reduces Delay Risk (-)"
                ),
            }
            for feat, val in pairs
        ]

    if hasattr(model, "feature_importances_"):
        raw_vals = model.feature_importances_
        pairs = sorted(
            zip(clean_names, raw_vals),
            key=lambda x: abs(float(x[1])),
            reverse=True,
        )[:top_n]
        return [
            {
                "feature": feat,
                "coefficient": round(float(val), 5),
                "importance": round(float(val), 5),
                "direction": "Feature Importance (Magnitude)",
            }
            for feat, val in pairs
        ]

    return []


def train_and_save(
    db_path: Optional[str] = None,
    seller_states_path: Optional[str] = None,
    model_path: Optional[str] = None,
    metrics_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute full training workflow, compare Baseline vs XGBoost, persist winning model
    (<5MB) and log real evaluation metrics.
    """
    target_model = model_path or DEFAULT_MODEL_PATH
    target_metrics = metrics_path or DEFAULT_METRICS_PATH

    df = build_training_dataset(db_path=db_path, seller_states_path=seller_states_path)
    train_df, test_df, top_15_categories = chronological_split(df, train_ratio=0.8)

    X_train, y_train = train_df[ALL_FEATURES], train_df["is_late"]
    X_test, y_test = test_df[ALL_FEATURES], test_df["is_late"]

    neg_count = int((y_train == 0).sum())
    pos_count = int((y_train == 1).sum())
    scale_pos_weight = round(neg_count / max(pos_count, 1), 3)

    # 1. Baseline: Logistic Regression (class_weight='balanced')
    baseline_pipe = Pipeline(
        steps=[
            ("preprocessor", build_preprocessor()),
            (
                "classifier",
                LogisticRegression(
                    class_weight="balanced",
                    max_iter=1000,
                    random_state=42,
                ),
            ),
        ]
    )
    baseline_pipe.fit(X_train, y_train)
    baseline_metrics = evaluate_classifier(baseline_pipe, X_test, y_test)

    # 2. Challenger: Lightweight XGBClassifier (max_depth=5, n_estimators=200)
    xgb_pipe = Pipeline(
        steps=[
            ("preprocessor", build_preprocessor()),
            (
                "classifier",
                XGBClassifier(
                    max_depth=5,
                    n_estimators=200,
                    learning_rate=0.05,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    scale_pos_weight=scale_pos_weight,
                    eval_metric="logloss",
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    xgb_pipe.fit(X_train, y_train)
    xgb_metrics = evaluate_classifier(xgb_pipe, X_test, y_test)

    # Pick winning model by Test ROC-AUC
    if xgb_metrics["roc_auc"] >= baseline_metrics["roc_auc"]:
        best_name = "XGBoost"
        best_pipe = xgb_pipe
        best_metrics = xgb_metrics
    else:
        best_name = "LogisticRegression"
        best_pipe = baseline_pipe
        best_metrics = baseline_metrics

    os.makedirs(os.path.dirname(target_model), exist_ok=True)
    os.makedirs(os.path.dirname(target_metrics), exist_ok=True)

    joblib.dump(best_pipe, target_model, compress=3)
    model_size_mb = round(os.path.getsize(target_model) / (1024 * 1024), 3)

    feature_importances = extract_top_feature_importances(best_pipe, top_n=10)

    metrics_payload: Dict[str, Any] = {
        "target_definition": "is_late = 1 if date(order_delivered_customer_date) > date(order_estimated_delivery_date) else 0",
        "split_strategy": "Chronological 80/20 split ordered by order_purchase_timestamp",
        "anti_leakage_note": "Strictly excludes order_delivered_customer_date, order_delivered_carrier_date, and review_score",
        "dataset": {
            "total_rows": int(len(df)),
            "train_rows": int(len(train_df)),
            "test_rows": int(len(test_df)),
            "train_date_range": [
                str(train_df["order_purchase_timestamp"].min())[:10],
                str(train_df["order_purchase_timestamp"].max())[:10],
            ],
            "test_date_range": [
                str(test_df["order_purchase_timestamp"].min())[:10],
                str(test_df["order_purchase_timestamp"].max())[:10],
            ],
            "overall_late_rate": round(float(df["is_late"].mean()), 4),
            "train_late_rate": round(float(y_train.mean()), 4),
            "test_late_rate": round(float(y_test.mean()), 4),
            "scale_pos_weight": scale_pos_weight,
        },
        "top_15_categories": top_15_categories,
        "selected_model": best_name,
        "model_size_mb": model_size_mb,
        "models": {
            "LogisticRegression": baseline_metrics,
            "XGBoost": xgb_metrics,
        },
        "selected_metrics": best_metrics,
        "top_10_feature_importances": feature_importances,
    }

    with open(target_metrics, "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2, ensure_ascii=False)

    return metrics_payload


if __name__ == "__main__":
    results = train_and_save()
    print(f"Selected Model: {results['selected_model']} ({results['model_size_mb']} MB)")
    print("Baseline (LogisticRegression):", results["models"]["LogisticRegression"])
    print("XGBoost:", results["models"]["XGBoost"])
    print("Top 5 Features:", results["top_10_feature_importances"][:5])
