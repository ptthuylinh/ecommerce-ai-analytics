"""
Inference utilities for Delivery Delay Risk Prediction (UC02).

Loads the persisted sklearn Pipeline (models/delay_model.pkl) and evaluation
metadata (models/model_metrics.json) to score new simulated orders safely.
"""

import json
import os
from typing import Any, Dict, List, Optional

import joblib
import pandas as pd

from src.ml.train_delay_model import ALL_FEATURES

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
DEFAULT_MODEL_PATH = os.path.join(ROOT_DIR, "models", "delay_model.pkl")
DEFAULT_METRICS_PATH = os.path.join(ROOT_DIR, "models", "model_metrics.json")


def load_delay_model(model_path: Optional[str] = None):
    """Load fitted delay risk sklearn Pipeline from disk."""
    path = model_path or DEFAULT_MODEL_PATH
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"Model artifact not found at {path}. Run `python -m src.ml.train_delay_model` first."
        )
    return joblib.load(path)


def load_model_metrics(metrics_path: Optional[str] = None) -> Dict[str, Any]:
    """Load persisted model evaluation metrics JSON."""
    path = metrics_path or DEFAULT_METRICS_PATH
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def prepare_order_features(
    order_input: Dict[str, Any],
    top_15_categories: Optional[List[str]] = None,
) -> pd.DataFrame:
    """
    Convert user simulator input dictionary into a 1-row DataFrame matching
    the exact feature schema expected by the fitted training Pipeline.
    """
    price = max(float(order_input.get("total_price", 100.0)), 0.0)
    freight = max(float(order_input.get("total_freight", 20.0)), 0.0)
    freight_ratio = freight / price if price > 0 else 0.0

    customer_state = str(order_input.get("customer_state", "SP")).strip().upper()
    seller_state = str(order_input.get("seller_state", "SP")).strip().upper()
    is_same_state = 1 if customer_state == seller_state else 0

    raw_category = str(order_input.get("category", "other")).strip().lower()
    if top_15_categories is not None:
        top_category = raw_category if raw_category in top_15_categories else "other"
    else:
        top_category = raw_category

    row = {
        "estimated_delivery_days": max(float(order_input.get("estimated_delivery_days", 14.0)), 1.0),
        "total_price": price,
        "total_freight": freight,
        "freight_ratio": freight_ratio,
        "item_count": max(int(order_input.get("item_count", 1)), 1),
        "total_weight_g": max(float(order_input.get("total_weight_g", 500.0)), 0.0),
        "total_volume_cm3": max(float(order_input.get("total_volume_cm3", 2000.0)), 0.0),
        "is_same_state": is_same_state,
        "purchase_month": int(order_input.get("purchase_month", 6)),
        "purchase_dayofweek": int(order_input.get("purchase_dayofweek", 2)),
        "customer_state": customer_state,
        "seller_state": seller_state,
        "top_category": top_category,
    }
    return pd.DataFrame([row], columns=ALL_FEATURES)


def classify_risk_tier(probability: float) -> Dict[str, str]:
    """Map predicted probability [0, 1] into operational risk tier and guidance."""
    if probability >= 0.65:
        return {
            "tier": "High",
            "tier_vi": "Rủi ro cao (High Risk)",
            "color": "#E53935",
            "action_vi": (
                "Cảnh báo đỏ: Đơn hàng có nguy cơ trễ hạn cao. Khuyến nghị điều phối đơn vị "
                "vận chuyển ưu tiên (express), kiểm tra SLA đóng gói của người bán và chủ động "
                "cập nhật thời gian giao dự kiến thực tế cho khách hàng."
            ),
        }
    if probability >= 0.35:
        return {
            "tier": "Medium",
            "tier_vi": "Rủi ro trung bình (Medium Risk)",
            "color": "#FB8C00",
            "action_vi": (
                "Cần theo dõi: Giám sát mốc bàn giao cho bưu cục (carrier handover) trong 48 giờ đầu "
                "để kịp thời can thiệp nếu khâu lấy hàng bị chậm."
            ),
        }
    return {
        "tier": "Low",
        "tier_vi": "Rủi ro thấp (Low Risk)",
        "color": "#00897B",
        "action_vi": (
            "An toàn: Đơn hàng có xác suất giao đúng hạn cao theo quy trình vận hành tiêu chuẩn."
        ),
    }


def predict_delay_risk(
    order_input: Dict[str, Any],
    model=None,
    metrics: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Score a single simulated order and return probability, risk tier, and recommendation.
    """
    pipe = model if model is not None else load_delay_model()
    meta = metrics if metrics is not None else load_model_metrics()
    top_15 = meta.get("top_15_categories")

    X = prepare_order_features(order_input, top_15_categories=top_15)
    prob = float(pipe.predict_proba(X)[0, 1])
    risk_info = classify_risk_tier(prob)

    return {
        "delay_probability": round(prob, 4),
        "delay_percentage": round(prob * 100, 1),
        "predicted_is_late": int(prob >= 0.5),
        "risk_tier": risk_info["tier"],
        "risk_tier_vi": risk_info["tier_vi"],
        "risk_color": risk_info["color"],
        "action_recommendation": risk_info["action_vi"],
        "features_used": X.iloc[0].to_dict(),
    }
