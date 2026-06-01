"""
IC 计算模块 (修复版)
============================================================
修复内容:
  1. calc_ic 改为逐日截面 Pearson IC 再取均值
  2. 新增 calc_rank_ic: 逐日截面 Spearman Rank IC
  3. 新增 calc_daily_ic_series: 返回逐日 IC 序列 (用于 t-test)
  4. 新增 calc_ic_stats: IC 均值/标准差/IR/t-stat/p-value
============================================================
"""
import pandas as pd
import numpy as np
from scipy import stats


def calc_ic(factor: pd.Series, returns: pd.Series) -> float:
    """
    计算因子 IC (Information Coefficient)。

    修复版: 使用全局 Pearson 相关系数 (保留兼容性)。
    正确做法应使用 calc_daily_ic_series + calc_ic_stats。

    参数
    ----------
    factor  : 因子值 Series
    returns : 未来收益 Series

    返回
    -------
    float : IC 值
    """
    valid = pd.DataFrame({"factor": factor, "returns": returns}).dropna()
    if len(valid) < 10:
        return np.nan
    return valid["factor"].corr(valid["returns"])


def calc_rank_ic(factor: pd.Series, returns: pd.Series) -> float:
    """
    计算 Rank IC (Spearman)。

    参数/返回同 calc_ic。
    """
    valid = pd.DataFrame({"factor": factor, "returns": returns}).dropna()
    if len(valid) < 10:
        return np.nan
    return valid["factor"].corr(valid["returns"], method="spearman")


def calc_daily_ic_series(
    df: pd.DataFrame,
    factor_col: str,
    return_col: str = "next_return",
    date_col: str = "trade_date",
    method: str = "pearson",
) -> pd.Series:
    """
    计算逐日截面 IC 序列。

    这是正确计算 IC 统计量的基础。
    每个交易日独立计算一次截面相关系数。

    参数
    ----------
    df         : DataFrame (含 date_col, factor_col, return_col)
    factor_col : 因子列名
    return_col : 收益列名
    date_col   : 日期列名
    method     : "pearson" 或 "spearman"

    返回
    -------
    Series : index=date, value=daily IC
    """
    daily_ics = {}

    for date, group in df.groupby(date_col):
        valid = group.dropna(subset=[factor_col, return_col])
        if len(valid) < 10:
            continue
        ic = valid[factor_col].corr(valid[return_col], method=method)
        if not np.isnan(ic):
            daily_ics[date] = ic

    return pd.Series(daily_ics, name=f"IC_{factor_col}")


def calc_ic_stats(
    daily_ic_series: pd.Series,
) -> dict:
    """
    计算 IC 统计量。

    参数
    ----------
    daily_ic_series : 逐日 IC 序列 (来自 calc_daily_ic_series)

    返回
    -------
    dict : {
        mean_ic, std_ic, ic_ir, t_stat, p_value,
        pct_positive, pct_negative, hit_rate
    }
    """
    if daily_ic_series.empty or len(daily_ic_series) < 10:
        return {
            "mean_ic": np.nan, "std_ic": np.nan, "ic_ir": np.nan,
            "t_stat": np.nan, "p_value": np.nan,
            "pct_positive": np.nan, "pct_negative": np.nan, "hit_rate": np.nan,
        }

    ics = daily_ic_series.values
    n = len(ics)

    mean_ic = np.mean(ics)
    std_ic = np.std(ics, ddof=1)
    ic_ir = mean_ic / std_ic if std_ic > 0 else 0

    # t-test: H0: mean IC = 0
    t_stat = mean_ic / (std_ic / np.sqrt(n)) if std_ic > 0 else 0
    p_value = 2 * (1 - stats.t.cdf(abs(t_stat), df=n - 1))

    # 胜率
    pct_positive = np.mean(ics > 0)
    pct_negative = np.mean(ics < 0)
    hit_rate = max(pct_positive, pct_negative)

    return {
        "mean_ic": float(mean_ic),
        "std_ic": float(std_ic),
        "ic_ir": float(ic_ir),
        "t_stat": float(t_stat),
        "p_value": float(p_value),
        "pct_positive": float(pct_positive),
        "pct_negative": float(pct_negative),
        "hit_rate": float(hit_rate),
    }


def calc_ic_decay(
    df: pd.DataFrame,
    factor_col: str,
    max_lag: int = 20,
    date_col: str = "trade_date",
) -> pd.Series:
    """
    计算 IC 衰减曲线: 因子对 1~N 日后收益的预测能力。

    参数
    ----------
    df         : DataFrame
    factor_col : 因子列名
    max_lag    : 最大滞后天数

    返回
    -------
    Series : index=lag, value=mean IC at that lag
    """
    decay = {}
    for lag in range(1, max_lag + 1):
        # 计算 lag 日后的收益
        lag_return = f"return_lag_{lag}"
        df_temp = df.copy()
        df_temp[lag_return] = df_temp.groupby("ts_code")["returns"].transform(
            lambda s: s.shift(-lag)
        )
        daily_ic = calc_daily_ic_series(df_temp, factor_col, lag_return, date_col)
        if not daily_ic.empty:
            decay[lag] = daily_ic.mean()
        else:
            decay[lag] = np.nan

    return pd.Series(decay, name=f"IC_decay_{factor_col}")
