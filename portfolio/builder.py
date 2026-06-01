"""
组合构建模块
============================================================
职责: 基于因子值排序构建 Top N 投资组合。
============================================================
"""
import logging
from typing import Optional

import pandas as pd
import numpy as np

from config import TOP_N

logger = logging.getLogger(__name__)


def build_top_n(
    df: pd.DataFrame,
    factor_col: str,
    n: int = TOP_N,
    ascending: bool = False,
    by_date: bool = True,
) -> pd.DataFrame:
    """
    构建 Top N 组合（每日截面选股）。

    参数
    ----------
    df          : DataFrame (含 trade_date, ts_code, factor_col)
    factor_col  : 因子列名
    n           : 选股数量
    ascending   : 是否取最小（默认 False 取最大）
    by_date     : 是否按日分组

    返回
    -------
    DataFrame (trade_date, ts_code, factor_col, rank)
        仅包含被选入组合的股票
    """
    df = df.dropna(subset=[factor_col]).copy()

    if by_date:
        df["rank"] = df.groupby("trade_date")[factor_col].rank(
            ascending=ascending, method="min"
        )
        selected = df[df["rank"] <= n].copy()
    else:
        df["rank"] = df[factor_col].rank(ascending=ascending, method="min")
        selected = df[df["rank"] <= n].copy()

    return selected.reset_index(drop=True)


def build_top_n_weighted(
    df: pd.DataFrame,
    factor_col: str,
    n: int = TOP_N,
    ascending: bool = False,
) -> pd.DataFrame:
    """
    构建等权 + 因子加权双版本组合。

    返回
    -------
    DataFrame 含 weight_equal, weight_factor 两列
    """
    selected = build_top_n(df, factor_col, n, ascending)

    # 等权
    selected["weight_equal"] = 1.0 / n

    # 因子值加权（归一化）
    def _weight(group):
        vals = group[factor_col].values
        pos_mask = vals > 0
        if pos_mask.sum() == 0:
            group["weight_factor"] = 1.0 / len(group)
        else:
            # 仅正因子值加权，若全部为负则等权
            weights = np.maximum(vals, 0)
            group["weight_factor"] = weights / weights.sum()
        return group

    selected = selected.groupby("trade_date", group_keys=False).apply(_weight)

    return selected
