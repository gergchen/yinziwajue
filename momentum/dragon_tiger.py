# -*- coding: utf-8 -*-
"""
dragon_tiger.py - 龙虎榜因子
============================================================
通过 AkShare 获取龙虎榜数据，计算机构买入得分。
"""
import pandas as pd
import numpy as np

try:
    import akshare as ak
except ImportError:
    ak = None


def fetch_lhb_detail(date=None):
    """Fetch dragon-tiger list detail."""
    if ak is None:
        return pd.DataFrame()
    try:
        df = ak.stock_lhb_detail_em()
        return df
    except Exception as e:
        print(f"[dragon_tiger] fetch error: {e}")
        return pd.DataFrame()


def compute_dragon_score(code):
    """
    Compute dragon-tiger list score (0-100) for a stock.

    Factors:
    - Recent LHB appearances (40%)
    - Net buy amount (40%)
    - Institutional participation (20%)
    """
    df = fetch_lhb_detail()
    if df is None or len(df) == 0:
        return 0.0

    # Filter for this stock
    code_col = None
    for col in df.columns:
        if '代码' in col or 'code' in col.lower():
            code_col = col
            break

    if code_col is None:
        return 0.0

    stock_data = df[df[code_col].astype(str).str.contains(str(code).zfill(6))]
    if len(stock_data) == 0:
        return 0.0

    score = 0.0

    # 1. LHB appearances count (more = higher score)
    appearances = len(stock_data)
    score += min(appearances / 3.0, 1.0) * 40

    # 2. Net buy amount
    try:
        buy_col = [c for c in df.columns if '买入' in c and '金额' in c]
        sell_col = [c for c in df.columns if '卖出' in c and '金额' in c]
        if buy_col and sell_col:
            net_buy = stock_data[buy_col[0]].sum() - stock_data[sell_col[0]].sum()
            norm = min(max(net_buy / 1e8, -1), 1)
            score += (norm + 1) / 2 * 40
    except Exception:
        pass

    # 3. Institutional participation
    try:
        inst_col = [c for c in df.columns if '机构' in c]
        if inst_col:
            has_inst = (stock_data[inst_col[0]] > 0).any()
            if has_inst:
                score += 20
    except Exception:
        pass

    return min(max(score, 0), 100)
