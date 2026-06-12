# -*- coding: utf-8 -*-
"""
capital_flow.py - 资金流向因子
============================================================
通过 AkShare 获取个股资金流向数据，计算资金驱动得分。
"""
import pandas as pd
import numpy as np

try:
    import akshare as ak
except ImportError:
    ak = None


def fetch_capital_flow_rank():
    """Fetch capital flow ranking for all A-share stocks."""
    if ak is None:
        return pd.DataFrame()
    try:
        df = ak.stock_individual_fund_flow_rank(indicator="今日")
        return df
    except Exception as e:
        print(f"[capital_flow] fetch rank error: {e}")
        return pd.DataFrame()


def fetch_capital_flow_detail(code):
    """Fetch daily capital flow detail for a specific stock."""
    if ak is None:
        return pd.DataFrame()
    try:
        symbol = code.zfill(6)
        df = ak.stock_individual_fund_flow(symbol=symbol)
        return df
    except Exception as e:
        print(f"[capital_flow] fetch detail error for {code}: {e}")
        return pd.DataFrame()


def compute_capital_score(code):
    """
    Compute capital flow score (0-100) for a stock.

    Factors:
    - Consecutive net inflow days (40%)
    - Net inflow amount rank (30%)
    - Main force ratio (30%)
    """
    df = fetch_capital_flow_detail(code)
    if df is None or len(df) == 0:
        return 0.0

    score = 0.0

    # 1. Consecutive net inflow days (last 5 days)
    try:
        flow_col = None
        for col in df.columns:
            if '主力' in col and '净' in col and '额' in col:
                flow_col = col
                break
        if flow_col is None:
            for col in df.columns:
                if '净' in col and '额' in col:
                    flow_col = col
                    break

        if flow_col:
            recent = df[flow_col].tail(5)
            consecutive = 0
            for val in reversed(recent.values):
                if val > 0:
                    consecutive += 1
                else:
                    break
            score += (consecutive / 5.0) * 40
    except Exception:
        pass

    # 2. Total net inflow (recent 5 days, normalized)
    try:
        if flow_col:
            total_inflow = df[flow_col].tail(5).sum()
            # Normalize: positive = good, scale to 0-30
            norm = min(max(total_inflow / 1e8, -1), 1)  # Cap at 1 yi
            score += (norm + 1) / 2 * 30  # Map [-1,1] to [0,30]
    except Exception:
        pass

    # 3. Main force ratio (big orders / total)
    try:
        big_col = None
        for col in df.columns:
            if '超大单' in col and '净' in col:
                big_col = col
                break
        if big_col and flow_col:
            big_total = df[big_col].tail(5).sum()
            main_total = df[flow_col].tail(5).sum()
            if abs(main_total) > 1e3:
                ratio = big_total / main_total
                score += min(max(ratio * 30, 0), 30)
    except Exception:
        pass

    return min(max(score, 0), 100)
