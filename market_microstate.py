"""
market_microstate.py — 市场微观状态检测
compute_lag1_autocorr(): 计算全市场Lag-1自相关
"""
import pandas as pd, numpy as np

def compute_lag1_autocorr(df, lookback=10):
    dates = sorted(df["trade_date"].unique())
    if len(dates) < 2:
        return {"corr": 0, "regime": "neutral", "strength": "unknown"}
    latest = dates[-1]
    today = df[df["trade_date"] == latest].copy()
    prev = df[df["trade_date"] == dates[-2]].copy()
    prev_map = prev.set_index("ts_code")["returns"]
    today["prev_ret"] = today["ts_code"].map(prev_map)
    pair = today.dropna(subset=["returns", "prev_ret"])
    if len(pair) < 100:
        return {"corr": 0, "regime": "neutral", "strength": "unknown"}
    corr = pair["returns"].corr(pair["prev_ret"], method="spearman")
    if corr > 0.15:
        regime = "momentum"
    elif corr < -0.15:
        regime = "reversal"
    else:
        regime = "neutral"
    return {"corr": round(corr, 4), "regime": regime, "strength": "strong" if abs(corr) > 0.25 else "moderate" if abs(corr) > 0.15 else "weak"}

def get_regime_label(regime):
    return {"momentum":"动量(强者恒强)","reversal":"反转(涨多就跌)","neutral":"中性/震荡"}.get(regime, regime)
