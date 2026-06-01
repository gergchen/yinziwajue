"""
因子稳定性评估
============================================================
提供滚动 IC、IC 衰减、分组收益等稳定性分析。
============================================================
"""
import logging
from typing import Optional

import pandas as pd
import numpy as np

from .ic import calc_ic

logger = logging.getLogger(__name__)


def rolling_ic(
    df: pd.DataFrame,
    factor_col: str,
    return_col: str = "next_return",
    window: int = 60,
) -> pd.Series:
    """
    滚动窗口 IC（窗口内逐日截面 IC 均值）。

    参数
    ----------
    df          : DataFrame
    factor_col  : 因子列名
    return_col  : 收益列名
    window      : 滚动窗口天数

    返回
    -------
    Series  日期为 index, 值为滚动 IC
    """
    dates = sorted(df["trade_date"].unique())
    daily_ics = []

    for d in dates:
        cross = df[df["trade_date"] == d]
        ic = calc_ic(cross[factor_col], cross[return_col])
        daily_ics.append({"date": d, "ic": ic})

    ic_series = pd.DataFrame(daily_ics).set_index("date")["ic"]
    return ic_series.dropna().rolling(window, min_periods=window // 2).mean()


def ic_decay(
    df: pd.DataFrame,
    factor_col: str,
    max_lag: int = 10,
) -> pd.Series:
    """
    IC 衰减曲线：因子与未来 1~max_lag 日收益的 IC。

    返回
    -------
    Series  lag -> IC value
    """
    # 构造多期前向收益
    result = {}
    for lag in range(1, max_lag + 1):
        col = f"fwd_return_{lag}"
        df_temp = df.copy()
        df_temp[col] = df_temp.groupby("ts_code")["returns"].transform(
            lambda s: s.shift(-lag)
        )
        # 逐日截面 IC 均值
        dates = df_temp["trade_date"].unique()
        ics = []
        for d in sorted(dates):
            cross = df_temp[df_temp["trade_date"] == d]
            ic = calc_ic(cross[factor_col], cross[col])
            ics.append(ic)
        result[lag] = pd.Series(ics).dropna().mean()

    return pd.Series(result)


def factor_quantile_returns(
    df: pd.DataFrame,
    factor_col: str,
    return_col: str = "next_return",
    n_groups: int = 5,
) -> pd.DataFrame:
    """
    因子分组收益：按因子值分 n 组，计算每组平均 forward return。

    返回
    -------
    DataFrame (trade_date, group, mean_return)
    """
    df = df.dropna(subset=[factor_col, return_col]).copy()
    df["group"] = df.groupby("trade_date")[factor_col].transform(
        lambda s: pd.qcut(s, n_groups, labels=False, duplicates="drop")
    )

    return df.groupby(["trade_date", "group"])[return_col].mean().reset_index()


def factor_quantile_spread(
    df: pd.DataFrame,
    factor_col: str,
    return_col: str = "next_return",
    n_groups: int = 5,
) -> pd.Series:
    """
    多空分组收益差 (Top组 - Bottom组)，逐日。
    """
    qret = factor_quantile_returns(df, factor_col, return_col, n_groups)
    top = qret[qret["group"] == n_groups - 1].set_index("trade_date")[return_col]
    bottom = qret[qret["group"] == 0].set_index("trade_date")[return_col]
    spread = top - bottom
    return spread.dropna()


def factor_quantile_cumulative(
    df: pd.DataFrame,
    factor_col: str,
    return_col: str = "next_return",
    n_groups: int = 5,
) -> pd.Series:
    """
    分组累积收益（返回每个组的累计收益序列）。
    """
    qret = factor_quantile_returns(df, factor_col, return_col, n_groups)
    # 按 group 和时间排序后累计
    qret = qret.sort_values(["group", "trade_date"])
    qret["cum_return"] = qret.groupby("group")[return_col].cumsum()
    return qret
