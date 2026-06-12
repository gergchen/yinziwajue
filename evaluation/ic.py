"""evaluation/ic.py - IC计算工具"""
import pandas as pd, numpy as np

def calc_daily_ic_series(df, factor_name, target_name="next_return", method="spearman"):
    """快速计算IC序列 — 用groupby替代逐日循环"""
    pair = df.dropna(subset=[factor_name, target_name])[[
        "trade_date", factor_name, target_name
    ]].copy()
    if len(pair) < 1000:
        return pd.Series(dtype=float)

    def _ic(grp):
        if len(grp) < 30:
            return None
        return grp[factor_name].corr(grp[target_name], method=method)

    ic_series = pair.groupby("trade_date").apply(_ic, include_groups=False)
    ic_series = ic_series.dropna()
    ic_series.name = "ic"
    return ic_series

def calc_ic_stats(ic_series):
    arr = ic_series.dropna()
    if len(arr) < 5:
        return {"mean_ic": 0, "std_ic": 0, "ir": 0, "t_stat": 0, "p_value": 1, "win_rate": 0}
    from scipy import stats
    t_stat, p_val = stats.ttest_1samp(arr, 0)
    return {
        "mean_ic": float(arr.mean()),
        "std_ic": float(arr.std()),
        "ir": float(arr.mean() / arr.std()) if arr.std() > 0 else 0,
        "t_stat": float(t_stat),
        "p_value": float(p_val),
        "win_rate": float((arr > 0).mean()),
    }
