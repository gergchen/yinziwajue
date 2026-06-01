"""
回测引擎
============================================================
职责: 执行因子 -> 组合 -> 收益 -> 净值 的完整回测流程。
============================================================
"""
import logging
from typing import Optional, Callable

import pandas as pd
import numpy as np

from portfolio.builder import build_top_n
from portfolio.rebalance import rebalance_portfolio
from backtest.transaction import apply_costs
from evaluation.metrics import portfolio_summary
from config import HOLDING_COST, BENCHMARK_INDEX

logger = logging.getLogger(__name__)


def run_backtest(
    df: pd.DataFrame,
    factor_col: str,
    top_n: int = 30,
    rebalance_freq: str = "M",
    holding_cost: float = HOLDING_COST,
    builder_fn: Optional[Callable] = None,
) -> dict:
    """
    单因子回测主函数。

    流程:
      1. 定期调仓选股
      2. 等权持有
      3. 计算组合日收益
      4. 扣手续费
      5. 计算净值曲线
      6. 计算评估指标

    参数
    ----------
    df              : OHLCV + 因子值 DataFrame
    factor_col      : 因子列名
    top_n           : 选股数量
    rebalance_freq  : 调仓频率
    holding_cost    : 单边交易成本
    builder_fn      : 组合构建函数

    返回
    -------
    dict {
        "equity"     : 净值曲线 Series
        "returns"    : 日收益率 Series
        "holdings"   : 持仓明细 DataFrame
        "summary"    : 业绩指标 dict
        "turnover"   : 换手率序列
    }
    """
    builder_fn = builder_fn or build_top_n

    # 1. 调仓选股
    holdings = rebalance_portfolio(
        df=df,
        factor_col=factor_col,
        builder_fn=lambda d, f: builder_fn(d, f, n=top_n),
        freq=rebalance_freq,
    )

    if holdings.empty:
        logger.error("回测未产生任何持仓")
        return {"equity": pd.Series(), "returns": pd.Series(), "summary": {}}

    # 2. 计算组合日收益
    portfolio_returns = _compute_portfolio_returns(df, holdings)

    # 3. 扣手续费
    turnover = _estimate_turnover(holdings, rebalance_freq)
    net_returns = apply_costs(portfolio_returns, turnover, holding_cost)

    # 4. 净值曲线
    equity = (1 + net_returns).cumprod()

    # 5. 评估指标
    summary = portfolio_summary(equity, net_returns)

    return {
        "equity": equity,
        "returns": net_returns,
        "holdings": holdings,
        "summary": summary,
        "turnover": turnover,
    }


def _compute_portfolio_returns(
    df: pd.DataFrame,
    holdings: pd.DataFrame,
) -> pd.Series:
    """
    计算组合每日收益率（等权持有）。

    方法: 每个调仓日选出 top_n 股票，持有至下个调仓日，
          每日取持仓股 next_return 的均值。
    """
    # 标记每个日期属于哪个调仓区间
    rebalance_dates = sorted(holdings["rebalance_date"].unique())
    all_dates = sorted(df["trade_date"].unique())

    # 构建调仓区间映射 date -> rebalance_date
    date_to_period = {}
    for i, rd in enumerate(rebalance_dates):
        if i + 1 < len(rebalance_dates):
            period_end = rebalance_dates[i + 1]
        else:
            period_end = all_dates[-1] + pd.Timedelta(days=1)

        for d in all_dates:
            if rd <= d < period_end:
                date_to_period[d] = rd

    # 构建持仓集 {rebalance_date -> set(ts_code)}
    period_holdings = holdings.groupby("rebalance_date")["ts_code"].apply(set).to_dict()

    # 逐日计算组合收益
    rets = []
    for d in all_dates:
        rd = date_to_period.get(d)
        if rd is None:
            continue
        codes = period_holdings.get(rd)
        if codes is None or len(codes) == 0:
            continue

        day_data = df[(df["trade_date"] == d) & (df["ts_code"].isin(codes))]
        mean_ret = day_data["next_return"].mean()
        rets.append({"date": d, "return": mean_ret})

    result = pd.DataFrame(rets).set_index("date")["return"]
    return result.dropna()


def _estimate_turnover(
    holdings: pd.DataFrame,
    freq: str,
) -> pd.Series:
    """
    估算换手率。
    每次调仓日，新选股票中不在上一期持仓的比例 = 换手率。
    """
    rebalance_dates = sorted(holdings["rebalance_date"].unique())
    turnovers = []

    prev_codes = set()
    for rd in rebalance_dates:
        current_codes = set(holdings[holdings["rebalance_date"] == rd]["ts_code"])
        if prev_codes:
            new_entries = current_codes - prev_codes
            turnover = len(new_entries) / len(current_codes) if current_codes else 0
        else:
            turnover = 1.0  # 首次建仓算 100% 换手
        turnovers.append({"date": rd, "turnover": turnover})
        prev_codes = current_codes

    return pd.DataFrame(turnovers).set_index("date")["turnover"]


def run_multifactor_backtest(
    df: pd.DataFrame,
    factor_cols: list,
    weights: Optional[list] = None,
    top_n: int = 30,
) -> dict:
    """
    多因子合成回测: 对各因子值标准化后加权合成。
    """
    if weights is None:
        weights = [1.0 / len(factor_cols)] * len(factor_cols)

    # 截面标准化后加权合成
    df = df.copy()
    composite = pd.Series(0.0, index=df.index)

    for col, w in zip(factor_cols, weights):
        if col not in df.columns:
            continue
        # 截面 z-score
        def _zscore(s):
            return (s - s.mean()) / s.std()
        z = df.groupby("trade_date")[col].transform(_zscore)
        composite += w * z.fillna(0)

    df["composite_factor"] = composite
    return run_backtest(df, "composite_factor", top_n)
