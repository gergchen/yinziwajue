# -*- coding: utf-8 -*-
"""Layered (quantile) backtest engine for multi-factor analysis."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


class LayeredBacktest:
    """5-quantile layered backtest with IC/ICIR analysis."""

    def __init__(self, n_quantiles: int = 5, rebalance_freq: str = "W"):
        self.n_quantiles = n_quantiles
        self.rebalance_freq = rebalance_freq

    def assign_quantiles(self, df: pd.DataFrame, score_col: str, date_col: str = "trade_date") -> pd.Series:
        """Assign each stock to a quantile based on composite score.
        Q1 = lowest score, Q5 = highest score."""
        def _assign(group):
            if len(group) < self.n_quantiles:
                return pd.Series("Q0", index=group.index)
            try:
                return pd.qcut(group[score_col], self.n_quantiles, labels=[f"Q{i+1}" for i in range(self.n_quantiles)])
            except ValueError:
                return pd.Series("Q0", index=group.index)

        return df.groupby(date_col, group_keys=False).apply(_assign)

    def compute_ic(self, df: pd.DataFrame, score_col: str, return_col: str, date_col: str = "trade_date") -> pd.Series:
        """Compute daily IC (Spearman rank correlation between score and forward return)."""
        def _ic(group):
            if len(group) < 30:
                return None
            return group[score_col].corr(group[return_col], method="spearman")

        ic = df.groupby(date_col).apply(_ic, include_groups=False)
        return ic.dropna()

    def run(
        self,
        df: pd.DataFrame,
        score_col: str,
        return_col: str,
        date_col: str = "trade_date",
        code_col: str = "ts_code",
    ) -> dict:
        """Run layered backtest.

        Returns dict with:
        - quantiles: per-quantile performance metrics
        - spread: Q5-Q1 spread metrics
        - ic: IC statistics
        - turnover: average turnover
        """
        # Assign quantiles
        df = df.copy()
        df["quantile"] = self.assign_quantiles(df, score_col, date_col)

        # Filter valid quantiles
        valid = df[df["quantile"] != "Q0"].copy()
        if valid.empty:
            return {"error": "No valid quantile assignments"}

        # Per-quantile returns
        quantile_returns = {}
        for q in sorted(valid["quantile"].unique()):
            q_data = valid[valid["quantile"] == q]
            daily_ret = q_data.groupby(date_col)[return_col].mean()
            quantile_returns[q] = {
                "mean_return": float(daily_ret.mean()),
                "annual_return": float(daily_ret.mean() * 252),
                "volatility": float(daily_ret.std() * np.sqrt(252)),
                "sharpe": float(daily_ret.mean() / daily_ret.std() * np.sqrt(252)) if daily_ret.std() > 0 else 0,
                "cumulative": float((1 + daily_ret).prod() - 1),
                "daily_returns": daily_ret,
            }

        # Spread: Q5 - Q1
        spread_returns = None
        if "Q5" in quantile_returns and "Q1" in quantile_returns:
            q5_ret = quantile_returns["Q5"]["daily_returns"]
            q1_ret = quantile_returns["Q1"]["daily_returns"]
            spread_returns = q5_ret - q1_ret
            spread = {
                "mean_return": float(spread_returns.mean()),
                "annual_return": float(spread_returns.mean() * 252),
                "volatility": float(spread_returns.std() * np.sqrt(252)),
                "sharpe": float(spread_returns.mean() / spread_returns.std() * np.sqrt(252)) if spread_returns.std() > 0 else 0,
                "cumulative": float((1 + spread_returns).prod() - 1),
                "information_ratio": float(spread_returns.mean() / spread_returns.std() * np.sqrt(252)) if spread_returns.std() > 0 else 0,
            }
        else:
            spread = {"error": "Q5 or Q1 not available"}

        # IC statistics
        ic_series = self.compute_ic(df, score_col, return_col, date_col)
        if len(ic_series) > 5:
            t_stat, p_value = stats.ttest_1samp(ic_series, 0)
            ic_stats = {
                "mean": float(ic_series.mean()),
                "std": float(ic_series.std()),
                "ir": float(ic_series.mean() / ic_series.std()) if ic_series.std() > 0 else 0,
                "t_stat": float(t_stat),
                "p_value": float(p_value),
                "win_rate": float((ic_series > 0).mean()),
                "series": ic_series,
            }
        else:
            ic_stats = {"mean": 0, "std": 0, "ir": 0, "t_stat": 0, "p_value": 1, "win_rate": 0, "series": ic_series}

        # Max drawdown per quantile
        for q, data in quantile_returns.items():
            cum = (1 + data["daily_returns"]).cumprod()
            running_max = cum.cummax()
            drawdown = (cum - running_max) / running_max
            data["max_drawdown"] = float(drawdown.min())

        return {
            "quantiles": quantile_returns,
            "spread": spread,
            "ic": ic_stats,
            "n_dates": int(valid[date_col].nunique()),
            "n_stocks_avg": int(valid.groupby(date_col)[code_col].nunique().mean()) if code_col in valid.columns else 0,
        }
