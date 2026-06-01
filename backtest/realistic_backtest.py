"""
realistic_backtest.py - 真实成本回测引擎 (含空仓机制)
============================================================
A股真实交易规则:
  佣金万2.5 + 印花税千1 + 过户费万0.1 + 滑点千1

新增:
  regime_filter: True 时, bear/high_vol 空仓
============================================================
"""
import logging
from typing import Optional, Dict
import pandas as pd
import numpy as np
from config import TOP_N, REBALANCE_FREQ

logger = logging.getLogger(__name__)

COMMISSION_RATE = 0.00025
STAMP_TAX_RATE = 0.001
TRANSFER_FEE_RATE = 0.00001
SLIPPAGE_RATE = 0.001


class RealisticBacktester:

    def __init__(
        self,
        initial_cash=1_000_000,
        top_n=TOP_N,
        rebalance_freq=REBALANCE_FREQ,
        commission_rate=COMMISSION_RATE,
        stamp_tax_rate=STAMP_TAX_RATE,
        slippage_rate=SLIPPAGE_RATE,
        regime_filter=False,
        cash_regimes=None,
    ):
        self.initial_cash = initial_cash
        self.top_n = top_n
        self.rebalance_freq = rebalance_freq
        self.commission_rate = commission_rate
        self.stamp_tax_rate = stamp_tax_rate
        self.slippage_rate = slippage_rate
        self.regime_filter = regime_filter
        self.cash_regimes = cash_regimes or ["bear", "high_vol"]

    def run(self, df, factor_col):
        holdings = self._select_stocks(df, factor_col)
        if holdings.empty:
            return {}

        portfolio_returns = self._calc_portfolio_returns(df, holdings)
        turnover = self._calc_turnover(holdings)

        # Regime filter: 空仓时收益为0
        if self.regime_filter and "regime" in df.columns:
            regime_by_date = df.groupby("trade_date")["regime"].first()
            cash_dates = set(regime_by_date[regime_by_date.isin(self.cash_regimes)].index)
            portfolio_returns = portfolio_returns.copy()
            for d in cash_dates:
                if d in portfolio_returns.index:
                    portfolio_returns.loc[d] = 0.0
            # 调仓日如果在空仓期, 换手率也归零
            for d in cash_dates:
                if d in turnover.index:
                    turnover.loc[d] = 0.0

        net_returns = self._apply_realistic_costs(portfolio_returns, turnover)
        equity = (1 + net_returns).cumprod()
        cost_breakdown = self._cost_breakdown(portfolio_returns, turnover)
        summary = self._compute_summary(equity, net_returns, cost_breakdown)

        # 计算空仓天数
        if self.regime_filter and "regime" in df.columns:
            regime_by_date = df.groupby("trade_date")["regime"].first()
            cash_days = regime_by_date.isin(self.cash_regimes).sum()
            total_days = len(regime_by_date)
            summary["cash_days"] = int(cash_days)
            summary["cash_ratio"] = float(cash_days / total_days)

        return {
            "equity": equity,
            "returns": net_returns,
            "summary": summary,
            "cost_breakdown": cost_breakdown,
            "turnover": turnover,
            "holdings": holdings,
        }

    def _select_stocks(self, df, factor_col):
        dates = sorted(df["trade_date"].unique())
        rebal_dates = self._get_rebalance_dates(dates)

        # 空仓期不选股
        cash_dates = set()
        if self.regime_filter and "regime" in df.columns:
            regime_by_date = df.groupby("trade_date")["regime"].first()
            cash_dates = set(regime_by_date[regime_by_date.isin(self.cash_regimes)].index)

        records = []
        for rd in rebal_dates:
            if rd in cash_dates:
                continue
            cross = df[df["trade_date"] == rd].dropna(subset=[factor_col])
            if len(cross) < self.top_n:
                continue
            top = cross.nlargest(self.top_n, factor_col)
            for _, row in top.iterrows():
                records.append({
                    "rebalance_date": rd,
                    "ts_code": row["ts_code"],
                    "weight": 1.0 / self.top_n,
                })
        return pd.DataFrame(records)

    def _get_rebalance_dates(self, dates):
        dates_series = pd.Series(dates)
        if self.rebalance_freq == "D":
            return dates
        elif self.rebalance_freq == "M":
            key = dates_series.dt.year.astype(str) + "-" + dates_series.dt.month.astype(str)
        elif self.rebalance_freq == "W":
            key = dates_series.dt.isocalendar().year.astype(str) + "-W" + dates_series.dt.isocalendar().week.astype(str)
        else:
            return dates
        return dates_series.groupby(key, sort=False).max().tolist()

    def _calc_portfolio_returns(self, df, holdings):
        rebal_dates = sorted(holdings["rebalance_date"].unique())
        all_dates = sorted(df["trade_date"].unique())
        date_to_period = {}
        for i, rd in enumerate(rebal_dates):
            period_end = rebal_dates[i + 1] if i + 1 < len(rebal_dates) else all_dates[-1] + pd.Timedelta(days=1)
            for d in all_dates:
                if rd <= d < period_end:
                    date_to_period[d] = rd
        period_holdings = holdings.groupby("rebalance_date")["ts_code"].apply(set).to_dict()
        rets = []
        for d in all_dates:
            rd = date_to_period.get(d)
            if rd is None:
                continue
            codes = period_holdings.get(rd)
            if not codes:
                continue
            day = df[(df["trade_date"] == d) & (df["ts_code"].isin(codes))]
            mean_ret = day["next_return"].mean() if "next_return" in day.columns else 0
            rets.append({"date": d, "return": mean_ret})
        return pd.DataFrame(rets).set_index("date")["return"].dropna()

    def _calc_turnover(self, holdings):
        rebal_dates = sorted(holdings["rebalance_date"].unique())
        turnovers = []
        prev = set()
        for rd in rebal_dates:
            cur = set(holdings[holdings["rebalance_date"] == rd]["ts_code"])
            if not cur:
                turnovers.append({"date": rd, "turnover": 0})
                continue
            if prev:
                t = len(cur - prev) / len(cur)
            else:
                t = 1.0
            turnovers.append({"date": rd, "turnover": t})
            prev = cur
        return pd.DataFrame(turnovers).set_index("date")["turnover"]

    def _apply_realistic_costs(self, returns, turnover):
        buy_cost = self.commission_rate + TRANSFER_FEE_RATE + self.slippage_rate
        sell_cost = self.commission_rate + self.stamp_tax_rate + TRANSFER_FEE_RATE + self.slippage_rate
        total_cost_rate = buy_cost + sell_cost
        turnover_series = turnover.reindex(returns.index, method="ffill").fillna(0)
        return returns - turnover_series * total_cost_rate

    def _cost_breakdown(self, returns, turnover):
        total_turnover = turnover.sum()
        base = total_turnover * self.initial_cash
        return {
            "commission": base * self.commission_rate * 2,
            "stamp_tax": base * self.stamp_tax_rate,
            "transfer_fee": base * TRANSFER_FEE_RATE * 2,
            "slippage": base * self.slippage_rate * 2,
        }

    def _compute_summary(self, equity, returns, cost_breakdown):
        if len(equity) < 2:
            return {}
        total_return = equity.iloc[-1] / equity.iloc[0] - 1
        n_years = len(equity) / 252
        annual_return = (1 + total_return) ** (1 / n_years) - 1 if n_years > 0 and total_return > -1 else -1
        annual_vol = returns.std() * np.sqrt(252) if len(returns) > 1 else 0
        sharpe = returns.mean() / returns.std() * np.sqrt(252) if returns.std() > 0 else 0
        rolling_max = equity.expanding().max()
        max_dd = ((equity - rolling_max) / rolling_max).min()
        win_rate = (returns > 0).mean() if len(returns) > 0 else 0
        calmar = annual_return / abs(max_dd) if max_dd != 0 else 0
        total_cost = sum(cost_breakdown.values())
        return {
            "total_return": float(total_return),
            "annual_return": float(annual_return),
            "annual_vol": float(annual_vol),
            "sharpe": float(sharpe),
            "max_drawdown": float(max_dd),
            "win_rate": float(win_rate),
            "calmar": float(calmar),
            "total_cost": float(total_cost),
            "cost_ratio": total_cost / self.initial_cash if self.initial_cash > 0 else 0,
        }


def run_realistic_backtest(df, factor_col, initial_cash=1_000_000, top_n=30, freq="M", regime_filter=False):
    bt = RealisticBacktester(initial_cash=initial_cash, top_n=top_n, rebalance_freq=freq, regime_filter=regime_filter)
    return bt.run(df, factor_col)
