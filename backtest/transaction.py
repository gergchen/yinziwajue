"""
交易成本模块
============================================================
职责: 模拟手续费、滑点等交易成本。
============================================================
"""
import logging
from typing import Union

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


def apply_costs(
    returns: pd.Series,
    turnover: Union[pd.Series, float],
    cost_rate: float = 0.0003,
) -> pd.Series:
    """
    在收益序列上扣除交易成本。

    成本公式: 当日成本 = 当日换手率 × 单边成本率

    参数
    ----------
    returns   : 组合日收益率序列（不考虑成本）
    turnover  : 换手率序列（每日），若为 float 则表示固定换手
    cost_rate : 单边交易成本率（含手续费 + 滑点），默认万3

    返回
    -------
    Series  扣除成本后的日收益率
    """
    returns = returns.copy()

    if isinstance(turnover, (int, float)):
        turnover_series = pd.Series(turnover, index=returns.index)
    else:
        # 重采样到日频: 非调仓日换手率为0
        turnover_series = turnover.reindex(returns.index, method="ffill").fillna(0)

    # 交易成本 = 换手率 × (单边成本 × 2)  (买入 + 卖出)
    cost = turnover_series * (cost_rate * 2)
    net_returns = returns - cost

    return net_returns


def set_cost_rate(
    commission: float = 0.00025,
    slippage: float = 0.00005,
) -> float:
    """
    计算综合单边成本率。

    参数
    ----------
    commission  : 佣金费率（默认万2.5）
    slippage    : 滑点成本（默认万0.5）

    返回
    -------
    float  综合单边成本率
    """
    return commission + slippage
