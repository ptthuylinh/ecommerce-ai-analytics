# 🛍️ E-Commerce AI Analytics & Conversational BI Platform

> End-to-end E-Commerce Decision Intelligence platform combining an **in-memory Executive BI Dashboard**, **Anti-Leakage Predictive ML & Olist-Aware Customer RFM Segmentation**, and a **Read-Only Guardrailed Text-to-SQL AI Agent**.

[![CI Pipeline](https://img.shields.io/badge/CI%2FCD-GitHub_Actions-2088FF?logo=githubactions&logoColor=white)](https://github.com/ptthuylinh/ecommerce-ai-analytics)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.35%2B-FF4B4B.svg)](https://streamlit.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

🌐 **Live Application:** [https://ecommerce-ai-analytics.streamlit.app/](https://ecommerce-ai-analytics.streamlit.app/)

---

## 1. Executive Summary & Business Problem

Retail and marketplace operations teams routinely hit three analytical bottlenecks when relying on static spreadsheets or legacy BI dashboards:

1. **Backward-Looking Reporting Only:** Descriptive dashboards summarize past sales but fail to flag high-risk orders *at checkout* before carrier handoff delays erode customer satisfaction (in Olist data, late deliveries drop average review scores from **4.30** down to **1.94 / 5.0**).
2. **One-Size-Fits-All Retention:** Treating ~93,358 unique buyers identically misses the stark Pareto reality of long-cycle marketplaces where **97.0%** of customers buy once, making naive frequency quantiles break down.
3. **Ad-Hoc SQL Bottlenecks & Unverified LLM Risks:** Business stakeholders depend on data analysts for custom cuts, while generic chatbots cannot safely query live relational databases without hallucinating metrics or exposing write-access injection risks.

**Solution:** A unified, Light-Mode Streamlit analytics platform backed by a normalized SQLite warehouse (`data/ecommerce.db`, **547,583 rows** across 6 core tables) delivering descriptive, predictive, and conversational intelligence in one codebase.

---

## 2. System Architecture & Data Modeling

### End-to-End Platform Architecture

```mermaid
flowchart LR
    DB[("SQLite Warehouse<br/>data/ecommerce.db<br/>?mode=ro URI")] --> BI["01. Executive BI<br/>In-Memory Pandas (~0.58s)"]
    DB --> ML["02. ML & RFM Engine<br/>Anti-Leakage Pipeline + RFM"]
    DB --> AI["03. Bilingual AI Agent<br/>google-genai + SQL Guard"]
    AI --> CACHE[("SQLite Cache & Audit Log<br/>agent_cache.db / audit_log.db")]
```

### Relational Data Model (Extracted from `data/ecommerce.db`)

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : "places (1:N)"
    ORDERS ||--|{ ORDER_ITEMS : "contains (1:N)"
    ORDERS ||--|{ ORDER_PAYMENTS : "paid_by (1:N)"
    ORDERS ||--o{ ORDER_REVIEWS : "reviewed_by (1:N)"
    PRODUCTS ||--o{ ORDER_ITEMS : "referenced_in (1:N)"

    CUSTOMERS {
        string customer_id PK
        string customer_unique_id
        int customer_zip_code_prefix
        string customer_city
        string customer_state
    }

    ORDERS {
        string order_id PK
        string customer_id FK
        string order_status
        timestamp order_purchase_timestamp
        timestamp order_approved_at
        timestamp order_delivered_carrier_date
        timestamp order_delivered_customer_date
        timestamp order_estimated_delivery_date
    }

    ORDER_ITEMS {
        string order_id PK,FK
        int order_item_id PK
        string product_id FK
        string seller_id
        string shipping_limit_date
        float price
        float freight_value
    }

    ORDER_PAYMENTS {
        string order_id PK,FK
        int payment_sequential PK
        string payment_type
        int payment_installments
        float payment_value
    }

    ORDER_REVIEWS {
        string review_id PK
        string order_id FK
        int review_score
        string review_comment_title
        string review_comment_message
        string review_creation_date
        string review_answer_timestamp
    }

    PRODUCTS {
        string product_id PK
        string product_category_name
        string product_category_name_english
        float product_weight_g
        float product_length_cm
        float product_height_cm
        float product_width_cm
    }
```

> **Fan-Out Prevention Strategy:** Because `orders` connects `1:N` to both `order_payments` (`103,886` rows) and `order_reviews` (`99,224` rows), direct multi-table joins multiply rows and inflate revenue. Across `src/db.py`, `src/analytics.py`, `src/ml/rfm.py`, and AI Agent few-shots (`src/ai/schema_context.py`), payments and reviews are **pre-aggregated independently via Common Table Expressions (CTEs)** at `order_id` granularity before joining to `orders`.

---

## 3. Core Modules & Quantitative Results

### 📊 Module 1: Descriptive Analytics — Executive BI Dashboard (`UC01` & `UC04`)
*Implemented in `app/pages/01_dashboard.py` + `src/analytics.py` + `src/ui/`*

* **69.5× Query Acceleration:** Replaced repeated multi-JOIN SQL queries with single-pass CTE fact loading (`orders_fact`, `items_fact`) and vectorized Pandas masking—cutting filter re-computation latency from **40.77s** down to **0.586s** (verified by `tests/test_analytics_vs_sql.py` parity checks against SQL).
* **4 Analytical Tabs & Executive KPIs:**
  1. *Overview:* 6 KPIs (Revenue, Orders, Unique Customers, AOV, Avg Review Score, On-Time Delivery Rate) with period-over-period delta validation (`check_prev_period_valid`) and dual-axis MoM revenue growth.
  2. *Logistics & Experience:* Delay-tier impact on review scores and state-level delay rates benchmarked against the order-weighted marketplace average (`~6.6%`).
  3. *Product Performance:* Top-N category rankings and revenue concentration across all 72 product categories (`100%` localized in `src/ui/labels.py`) and 27 Brazilian states.
  4. *Customer & Geography:* Payment method mix, order-hour/day heatmaps, and repeat buyer rate.
* **Offline Reporting (`UC04`):** Safe `utf-8-sig` CSV and multi-sheet Excel (`.xlsx`: `KPI` & `Don hang`) exports capped at `50,000` rows to prevent memory exhaustion.

---

### 🧠 Module 2: Predictive ML & Customer RFM Segmentation (`UC02`)
*Implemented in `src/ml/train_delay_model.py`, `src/ml/predict.py`, `src/ml/rfm.py`, `app/pages/02_ml_analytics.py`, and `notebooks/02_ml_experiment.ipynb`*

#### A. Delivery Delay Risk Prediction (`is_late`)
* **Target & Scope:** Predicts `date(order_delivered_customer_date) > date(order_estimated_delivery_date)` across **`96,470` delivered orders** (`6.77%` overall late rate).
* **Strict Anti-Leakage Design:** Uses **only purchase-time features** (`estimated_delivery_days`, aggregated `total_price`, `total_freight`, `freight_ratio`, `item_count`, `total_weight_g`, `total_volume_cm3`, `customer_state`, `seller_state` from `src/ml/seller_states.json`, `is_same_state`, Top-15 training categories + `'other'`, `purchase_month`, `purchase_dayofweek`). Explicitly excludes `order_delivered_carrier_date`, `order_delivered_customer_date`, and `review_score`.
* **Chronological 80/20 Validation:**
  * **Train (`77,176` orders, `2016-09-15` → `2018-05-26`):** `7.59%` late rate (`scale_pos_weight = 12.17`).
  * **Out-of-Time Test (`19,294` orders, `2018-05-26` → `2018-08-29`):** `3.49%` late rate (reflecting mid-2018 logistics SLA improvement / temporal concept drift).

| Model (Threshold = 0.50) | Artifact Size | ROC-AUC | PR-AUC | Recall | Precision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`LogisticRegression`** *(Selected Winner, `class_weight='balanced'`)* | **0.003 MB** | **0.6960** | **0.0772** | **75.07%** | 5.99% | **0.1109** |
| `XGBClassifier` (`max_depth=5`, `n_estimators=200`) | — | 0.6894 | 0.0723 | 20.47% | 6.98% | 0.1042 |

> **Key Modeling Finding:** Under severe temporal concept drift (`7.59%` → `3.49%` late rate), balanced `LogisticRegression` generalized better out-of-time than `XGBClassifier` (`ROC-AUC 0.6960` vs `0.6894`) and captured **75.1%** of delayed shipments (`TP=506, FN=168`) while staying ultra-lightweight (`3 KB`).

* **Top Risk-Increasing vs. Risk-Reducing Drivers (Signed Linear Coefficients):**
  * **Increases Delay Risk (`+`):** `seller_state_MA` (`+1.9547`), `customer_state_RR` (`+1.6844`), `customer_state_AL` (`+1.1691`), `customer_state_PA` (`+0.7588`), `customer_state_SE` (`+0.6709`) — North/Northeast long-haul corridors.
  * **Reduces Delay Risk (`-`):** `customer_state_PR` (`-1.0827`), `customer_state_MG` (`-1.0122`), `customer_state_SP` (`-0.9167`), `customer_state_DF` (`-0.8548`), `customer_state_RO` (`-0.7509`) — dense Southeast/South hubs.

#### B. Olist-Aware Customer RFM Segmentation
* Grouped strictly by **`customer_unique_id`** (natural persons, not per-order `customer_id`) across **`93,358` unique delivered customers** generating **`R$ 15,422,461.77`**.
* Uses quantile scoring (`1–4`) for Recency & Monetary and **rule-based scoring for Frequency** (`1 -> 1`, `2 -> 3`, `>=3 -> 4`) to prevent `pd.qcut` failure on the **`3.00%` repeat purchase rate** (`2,801` repeat buyers).

| Segment | Customers | Share (%) | Revenue (R$) | Revenue Share (%) | Avg Recency | Avg Freq | Avg Monetary (R$) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Recent Big Spenders`** | 22,472 | 24.07% | 5,870,482.71 | **38.06%** | 112.2 d | 1.00 | 261.24 |
| **`Hibernating`** | 34,446 | 36.90% | 4,413,557.90 | 28.62% | 392.7 d | 1.00 | 128.13 |
| **`At Risk`** | 12,233 | 13.10% | 3,224,417.33 | 20.91% | 285.6 d | 1.11 | 263.58 |
| **`Regular / Active`** | 22,664 | 24.28% | 1,428,135.55 | 9.26% | 112.4 d | 1.00 | 63.01 |
| **`Champions`** | 1,373 | 1.47% | 471,903.46 | 3.06% | 113.3 d | **2.16** | **343.70** |
| **`Loyal Customers`** | 170 | 0.18% | 13,964.82 | 0.09% | 111.4 d | 2.01 | 82.15 |

---

### 🤖 Module 3: Responsible AI Conversational Agent — Bilingual Text-to-SQL (`UC03`)
*Implemented in `src/ai/` (`agent.py`, `sql_guard.py`, `schema_context.py`, `cache.py`, `chat_helper.py`) + `app/pages/03_ai_agent.py`*

* **Bilingual EN/VI Support:** Powered directly by the official **Google GenAI SDK (`google-genai`)** (no LangChain overhead). Translates English or Vietnamese business questions into SQLite queries, auto-generates `plotly_white` charts (`bar`, `line`, `pie`), and responds in the user's input language.
* **Defense-in-Depth Read-Only Security Guardrails (`src/ai/sql_guard.py` & `src/db.py`):**
  1. Opens SQLite strictly via URI **`?mode=ro`** across `src/ai/sql_guard.py`, `src/db.py`, and `src/analytics.py`.
  2. Regex & token validator enforces single-statement `SELECT`/`WITH`, blocks `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `ATTACH`, `DETACH`, `PRAGMA`, `CREATE`, `REPLACE`, `VACUUM`, `REINDEX`, `TRIGGER`, SQL comments (`--`, `/* */`), `sqlite_master` introspection, and semicolon chaining.
  3. Enforces a 6-table whitelist (`ALLOWED_TABLES`), row cap (`MAX_ROWS = 500`), and `10.0s` progress-handler query timeout (`QUERY_TIMEOUT_S`).
  4. Out-of-scope guard normalizes Unicode (`NFC`) + strips accents to catch destructive/PII requests cleanly before calling the LLM.
* **Cost & Quota Optimization:** Separate SQLite query cache (`data/agent_cache.db`, 0-LLM-call cache hits), 10 verified zero-cost `SAMPLE_QUESTIONS`, template interpretation for small result sets, and fixed `America/Los_Angeles` daily quota tracking (`DAILY_LLM_LIMIT = 18`) with graceful `QUOTA_EXHAUSTED` fallback + `data/audit_log.db` logging.

---

## 4. Tech Stack, Project Structure & CI/CD

| Layer | Technology |
| :--- | :--- |
| **Data Storage & Querying** | `SQLite` (`data/ecommerce.db`, Read-Only URI `?mode=ro`, CTE pre-aggregations) |
| **Data Processing & BI** | `Python 3.11`, `Pandas`, `NumPy`, `Plotly`, `OpenPyXL` |
| **Machine Learning** | `Scikit-learn`, `XGBoost`, `Joblib` |
| **Conversational AI** | `google-genai` SDK (Gemini Flash), custom SQL AST/token guard & SQLite cache |
| **Frontend Application** | `Streamlit` (Unified Light Mode via `.streamlit/config.toml` & `src/ui/theme.py`) |
| **Testing & CI/CD** | `Pytest` (**226** tests), `Flake8`, `GitHub Actions` (`.github/workflows/ci.yml`) |

### Project Structure

```text
ecommerce-ai-analytics/
├── .github/workflows/ci.yml       # Automated Flake8 lint & Pytest CI pipeline
├── .streamlit/config.toml         # Unified Light Mode theme configuration
├── app/
│   ├── main.py                    # Platform landing page & KPI overview
│   └── pages/
│       ├── 01_dashboard.py        # UC01 & UC04: 4-tab Executive BI & Excel/CSV export
│       ├── 02_ml_analytics.py     # UC02: Delay Risk Simulator + Customer RFM
│       └── 03_ai_agent.py         # UC03: Bilingual Text-to-SQL Chat Assistant
├── data/
│   └── ecommerce.db               # Cleaned Olist SQLite database (547,583 rows)
├── docs/                          # ERD, Use Case specs (UC01-UC04), Dev Log
├── models/
│   ├── delay_model.pkl            # Persisted sklearn Pipeline (0.003 MB)
│   └── model_metrics.json         # Chronological evaluation & signed coefficients
├── notebooks/
│   ├── 01_eda_data_cleaning.ipynb # Raw data cleaning & SQLite ingestion
│   └── 02_ml_experiment.ipynb     # Chronological ML & RFM experiment notebook
├── src/
│   ├── db.py                      # Read-only DB connection & CTE KPI SQL queries
│   ├── analytics.py               # In-memory Pandas fact engine (69.5x speedup)
│   ├── ai/                        # agent.py, sql_guard.py, schema_context.py, cache.py, chat_helper.py
│   ├── ml/                        # train_delay_model.py, predict.py, rfm.py, seller_states.json
│   └── ui/                        # theme.py, filters.py, labels.py
├── tests/                         # 226 automated tests (169 unit + 57 integration/llm)
├── requirements.txt               # Production runtime dependencies
└── requirements-dev.txt           # Development & CI dependencies (-r requirements.txt + pytest, flake8)
```

---

## 5. Quickstart & Verification

1. **Clone & create virtual environment:**
   ```bash
   git clone https://github.com/ptthuylinh/ecommerce-ai-analytics.git
   cd ecommerce-ai-analytics
   python -m venv .venv
   # Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
   ```
2. **Install dependencies:**
   ```bash
   pip install -r requirements-dev.txt
   ```
3. **Configure Gemini API key *(optional — required only for live AI Text-to-SQL generation; sample queries & BI/ML work offline)*:**
   ```bash
   cp .env.example .env
   # Add GEMINI_API_KEY=<your_key> inside .env
   ```
4. **Re-train ML pipeline *(optional — pre-trained artifacts are included in `models/`)*:**
   ```bash
   python -m src.ml.train_delay_model
   ```
5. **Run the application:**
   ```bash
   python -m streamlit run app/main.py
   ```
6. **Run CI checks & automated tests (`226` total tests):**
   ```bash
   # Linting (matches GitHub Actions CI)
   flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics

   # Fast unit tests (169 tests: SQL guardrails, ML anti-leakage, RFM skew, mocked AI agent)
   python -m pytest -v -m "not integration and not llm"

   # Database & ML integration tests (56 tests against data/ecommerce.db)
   python -m pytest -v -m "integration"
   ```

---

## 📚 Additional Documentation
* [Database ERD Notes](docs/database_erd.md)
* [Use Case & NFR Specifications (UC01–UC04)](docs/use_case.md)
* [Engineering Development Log](docs/dev_log.md)
