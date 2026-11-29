"""
Unified Light Mode Design System, Theme Tokens, Plotly Template, and Shared Navigation
for the E-Commerce AI Analytics Platform.
"""

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

# 1. Unified Light Mode Tokens (matches 01_dashboard.py & 02_ml_analytics.py)
TOKENS = {
    "bg": "#FFFFFF",
    "surface": "#F8FAFC",
    "card_bg": "#FFFFFF",
    "border": "#E2E8F0",
    "primary": "#1E88E5",
    "secondary": "#00897B",
    "positive": "#00897B",
    "alert": "#E53935",
    "warning": "#FB8C00",
    "text": "#0F172A",
    "muted": "#475569",
}

SEQUENCE = ["#1E88E5", "#00897B", "#FB8C00", "#D81B60", "#8E24AA"]


# 2. Unified Light Plotly Template
def register_plotly_template():
    """Register unified Light Mode 'olist' Plotly template (plotly_white compatible)."""
    t = TOKENS
    pio.templates["olist"] = go.layout.Template(
        layout=dict(
            font=dict(
                family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
                color=t["text"],
                size=13,
            ),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            colorway=SEQUENCE,
            xaxis=dict(
                showgrid=False,
                linecolor=t["border"],
                tickcolor=t["border"],
                tickfont=dict(color=t["muted"], size=11),
                title=dict(font=dict(color=t["text"], size=12)),
            ),
            yaxis=dict(
                gridcolor=t["border"],
                zeroline=False,
                tickfont=dict(color=t["muted"], size=11),
                title=dict(font=dict(color=t["text"], size=12)),
            ),
            title=dict(
                font=dict(size=15, color=t["text"]),
                x=0,
                xanchor="left",
            ),
            margin=dict(l=10, r=10, t=40, b=10),
            hoverlabel=dict(
                bgcolor="#FFFFFF",
                bordercolor=t["border"],
                font=dict(color=t["text"], size=12),
            ),
        )
    )
    pio.templates.default = "olist"


# 3. Clean Light Mode CSS (non-blocking, crisp layout & tight sidebar spacing)
def inject_css():
    """Apply lightweight, high-contrast Light Mode polish consistently across all pages."""
    t = TOKENS
    css = f"""<style>
.block-container {{
    padding-top: 2rem !important;
    padding-bottom: 2rem !important;
    max-width: 96% !important;
}}
section[data-testid="stSidebar"] {{
    background-color: {t['surface']} !important;
    border-right: 1px solid {t['border']} !important;
}}
[data-testid="stSidebarContent"] {{
    padding-top: 1.25rem !important;
}}
section[data-testid="stSidebar"] hr {{
    margin: 0.75rem 0 !important;
}}
section[data-testid="stSidebar"] * {{
    color: {t['text']};
}}
div[data-testid="stVerticalBlockBorderWrapper"] {{
    border-radius: 12px !important;
    border-color: {t['border']} !important;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
}}
.stTabs [data-baseweb="tab-list"] {{
    gap: 8px;
}}
.stTabs [data-baseweb="tab"] {{
    font-weight: 600;
}}
</style>"""
    st.markdown(css, unsafe_allow_html=True)


# 4. Unified Brand Header + Sidebar Navigation Block
def render_sidebar_nav():
    """Render consistent Brand Header + Navigation menu at the top of the sidebar across all 4 pages."""
    st.markdown("### 🛍️ E-Commerce Analytics")
    st.caption("BI • Predictive ML • AI Agent")
    st.divider()
    try:
        st.page_link("main.py", label="Trang chủ giới thiệu", icon="🏠")
        st.page_link("pages/01_dashboard.py", label="Bảng điều khiển BI", icon="📊")
        st.page_link("pages/02_ml_analytics.py", label="Phân khúc RFM & ML", icon="🧠")
        st.page_link("pages/03_ai_agent.py", label="Trợ lý AI Text-to-SQL", icon="🤖")
    except Exception:
        pass
