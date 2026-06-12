"""app.py — A股因子交易系统 Dashboard v2 (Editorial + Bento).

Uses Streamlit st.navigation with callable-based pages and explicit
English url_path values to prevent Chinese-encoding URL routing bugs.

Usage:
    streamlit run dashboard/app.py --server.port 8501
"""
import streamlit as st
import sys
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# ── Page Config ────────────────────────────────────────────────
st.set_page_config(
    page_title="A股因子交易系统",
    page_icon=" ",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Inject Global CSS ──────────────────────────────────────────
from dashboard.theme import inject_css
inject_css()

# ── Import page render functions ───────────────────────────────
from dashboard._pages.overview import render as render_overview
from dashboard._pages.monitor import render as render_monitor
from dashboard._pages.factors import render as render_factors
from dashboard._pages.trading import render as render_trading
from dashboard._pages.backtest import render as render_backtest
from dashboard._pages.risk import render as render_risk
from dashboard._pages.system import render as render_system

# ── Navigation (callable-based, explicit url_path) ─────────────
# KEY FIX: Explicit English url_path prevents Chinese filename encoding
# issues that cause React Router isActive matching to fail.
pages = {
    "首页": [
        st.Page(render_overview, title="  首页总览", url_path="overview", default=True),
    ],
    "分析": [
        st.Page(render_monitor, title="  实时监控", url_path="monitor"),
        st.Page(render_factors, title="  因子研究", url_path="factors"),
    ],
    "交易": [
        st.Page(render_trading, title="  信号与交易", url_path="trading"),
        st.Page(render_backtest, title="  回测报告", url_path="backtest"),
    ],
    "风控": [
        st.Page(render_risk, title="  风险监控", url_path="risk"),
        st.Page(render_system, title="  系统运维", url_path="system"),
    ],
}

# Run navigation
pg = st.navigation(pages, position="sidebar", expanded=True)
pg.run()
