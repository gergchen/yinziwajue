"""
组合评估指标
============================================================
提供 Sharpe Ratio、最大回撤、年化收益等标准评估指标。
============================================================
"""
import pandas as pd
import numpy as np


def sharpe_ratio(returns: pd.Series, annual_factor: int = 252) -> float:
    """
    年化 Sharpe Ratio。

    参数
    ----------
    returns        : 日收益率 Series
    annual_factor  : 年化因子（日=252, 周=52, 月=12）

    返回
    -------
    float
    """
    returns = returns.dropna()
    if len(returns) < 10 or returns.std() == 0:
        return np.nan
    return returns.mean() / returns.std() * np.sqrt(annual_factor)


def max_drawdown(equity: pd.Series) -> float:
    """
    最大回撤。

    参数
    ----------
    equity : 净值曲线 Series

    返回
    -------
    float (正数，如 0.15 表示回撤 15%)
    """
    rolling_max = equity.expanding().max()
    dd = (equity - rolling_max) / rolling_max
    return dd.min()


def annualized_return(equity: pd.Series, annual_factor: int = 252) -> float:
    """
    年化收益率。

    参数
    ----------
    equity         : 净值曲线（起始为 1.0）
    annual_factor  : 年化因子
    """
    total_ret = equity.iloc[-1] / equity.iloc[0] - 1
    n_years = len(equity) / annual_factor
    if n_years <= 0:
        return np.nan
    # 防止 total_ret <= -1 导致负数开次方
    if total_ret <= -1:
        return -1.0
    return (1 + total_ret) ** (1 / n_years) - 1


def annualized_volatility(returns: pd.Series, annual_factor: int = 252) -> float:
    """年化波动率。"""
    returns = returns.dropna()
    if len(returns) < 2:
        return np.nan
    return returns.std() * np.sqrt(annual_factor)


def win_rate(returns: pd.Series) -> float:
    """胜率：正收益天数占比。"""
    returns = returns.dropna()
    if len(returns) == 0:
        return np.nan
    return (returns > 0).mean()


def calmar_ratio(equity: pd.Series, annual_factor: int = 252) -> float:
    """Calmar Ratio = 年化收益 / 最大回撤。"""
    ann_ret = annualized_return(equity, annual_factor)
    mdd = max_drawdown(equity)
    if mdd == 0 or np.isnan(mdd):
        return np.nan
    return ann_ret / mdd


def information_ratio(
    strategy_returns: pd.Series,
    benchmark_returns: pd.Series,
    annual_factor: int = 252,
) -> float:
    """信息比：超额收益均值 / 跟踪误差。"""
    excess = strategy_returns - benchmark_returns
    excess = excess.dropna()
    if len(excess) < 10 or excess.std() == 0:
        return np.nan
    return excess.mean() / excess.std() * np.sqrt(annual_factor)


def portfolio_summary(
    equity: pd.Series,
    returns: pd.Series,
    benchmark_returns: Optional[pd.Series] = None,
) -> dict:
    """
    组合业绩汇总。

    返回 dict:
        total_return, annual_return, annual_vol, sharpe, max_drawdown,
        win_rate, calmar, information_ratio (若提供基准)
    """
    result = {
        "total_return": float(equity.iloc[-1] / equity.iloc[0] - 1),
        "annual_return": annualized_return(equity),
        "annual_vol": annualized_volatility(returns),
        "sharpe": sharpe_ratio(returns),
        "max_drawdown": max_drawdown(equity),
        "win_rate": win_rate(returns),
        "calmar": calmar_ratio(equity),
    }

    if benchmark_returns is not None:
        result["information_ratio"] = information_ratio(returns, benchmark_returns)

    return result
