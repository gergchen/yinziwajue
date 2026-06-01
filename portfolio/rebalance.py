"""
调仓逻辑模块
============================================================
职责: 实现月度 / 周度调仓逻辑。
============================================================
"""
import logging
from typing import Optional, Callable

import pandas as pd

from config import REBALANCE_FREQ

logger = logging.getLogger(__name__)


def get_rebalance_dates(
    trade_dates: pd.Series,
    freq: str = REBALANCE_FREQ,
) -> pd.DatetimeIndex:
    """
    获取调仓日期序列。

    参数
    ----------
    trade_dates  : 所有交易日
    freq         : "M" = 月末, "W" = 周末, "D" = 每日

    返回
    -------
    DatetimeIndex
    """
    dates = pd.Series(sorted(trade_dates.unique()))
    if freq == "D":
        return pd.DatetimeIndex(dates)

    # 取每个周期的最后一个交易日
    if freq == "M":
        # 月末: 按年月分组取最后一天
        key = dates.dt.year.astype(str) + "-" + dates.dt.month.astype(str)
    elif freq == "W":
        # 周末: 按周分组取最后一天
        key = dates.dt.isocalendar().year.astype(str) + "-W" + dates.dt.isocalendar().week.astype(str)
    else:
        raise ValueError(f"不支持的调仓频率: {freq}")

    rebalance_dates = dates.groupby(key, sort=False).max()
    return pd.DatetimeIndex(rebalance_dates)


def rebalance_portfolio(
    df: pd.DataFrame,
    factor_col: str,
    builder_fn: Callable,
    freq: str = REBALANCE_FREQ,
    **kwargs,
) -> pd.DataFrame:
    """
    定期调仓：仅在调仓日重新选股，非调仓日保持不变。

    参数
    ----------
    df          : DataFrame (含 trade_date, ts_code, factor_col)
    factor_col  : 因子列名
    builder_fn  : 组合构建函数, signature: df, factor_col -> DataFrame
    freq        : 调仓频率
    **kwargs    : 传给 builder_fn 的额外参数

    返回
    -------
    DataFrame  持仓记录 (trade_date, ts_code, weight)
    """
    rebalance_dates = get_rebalance_dates(df["trade_date"], freq)
    holdings = []

    for date in rebalance_dates:
        # 取调仓日当天的截面数据
        cross = df[df["trade_date"] == date].copy()
        if cross.empty:
            continue
        portfolio = builder_fn(cross, factor_col, **kwargs)
        portfolio["rebalance_date"] = date
        holdings.append(portfolio)

    if not holdings:
        return pd.DataFrame()

    return pd.concat(holdings, ignore_index=True)
