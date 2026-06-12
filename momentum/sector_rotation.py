# -*- coding: utf-8 -*-
"""
sector_rotation.py - 板块轮动因子
============================================================
通过 AkShare 获取板块资金流向，计算板块轮动得分。
"""
import pandas as pd
import numpy as np

try:
    import akshare as ak
except ImportError:
    ak = None


def fetch_sector_flow_rank():
    """Fetch sector fund flow ranking."""
    if ak is None:
        return pd.DataFrame()
    try:
        df = ak.stock_sector_fund_flow_rank(indicator="今日", sector_type="行业资金流")
        return df
    except Exception as e:
        print(f"[sector_rotation] fetch error: {e}")
        return pd.DataFrame()


def compute_sector_score(code):
    """
    Compute sector rotation score (0-100) for a stock.

    Factors:
    - Sector fund flow rank (50%)
    - Sector momentum (30%)
    - Sector inflow strength (20%)
    """
    df = fetch_sector_flow_rank()
    if df is None or len(df) == 0:
        return 0.0

    # For now, use top sectors as proxy
    # Full implementation would map stock -> sector -> rank
    try:
        chg_col = None
        for col in df.columns:
            if '涨跌幅' in col or '今日' in col:
                chg_col = col
                break

        if chg_col is None:
            return 50.0  # neutral

        # Sector performance scoring
        values = pd.to_numeric(df[chg_col], errors='coerce').dropna()
        if len(values) == 0:
            return 50.0

        # Score based on percentile rank of top sectors
        top_pct = (values > 0).mean()
        score = top_pct * 100

        return min(max(score, 0), 100)
    except Exception:
        return 50.0
