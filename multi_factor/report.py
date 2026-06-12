# -*- coding: utf-8 -*-
"""Report generator for multi-factor backtest results."""
from __future__ import annotations

import numpy as np
import pandas as pd


class ReportGenerator:
    """Generate performance reports from backtest results."""

    def compute_metrics(self, returns: pd.Series) -> dict:
        """Compute key performance metrics from a daily returns series.

        Returns dict with:
        - annual_return: Annualized return
        - annual_volatility: Annualized volatility
        - sharpe: Sharpe ratio (annualized)
        - max_drawdown: Maximum drawdown (negative value)
        """
        if len(returns) < 2:
            return {
                "annual_return": 0.0,
                "annual_volatility": 0.0,
                "sharpe": 0.0,
                "max_drawdown": 0.0,
            }

        # Annualized return (252 trading days)
        mean_daily = returns.mean()
        annual_return = mean_daily * 252

        # Annualized volatility
        daily_vol = returns.std()
        annual_vol = daily_vol * np.sqrt(252)

        # Sharpe ratio (assuming risk-free rate = 0)
        sharpe = annual_return / annual_vol if annual_vol > 0 else 0.0

        # Max drawdown
        cum_returns = (1 + returns).cumprod()
        running_max = cum_returns.cummax()
        drawdown = (cum_returns - running_max) / running_max
        max_drawdown = float(drawdown.min())

        return {
            "annual_return": float(annual_return),
            "annual_volatility": float(annual_vol),
            "sharpe": float(sharpe),
            "max_drawdown": float(max_drawdown),
        }

    def generate(self, backtest_result: dict) -> dict:
        """Generate full report from backtest result.

        Args:
            backtest_result: Output from LayeredBacktest.run()

        Returns dict with:
        - summary: Key summary metrics
        - quantile_metrics: Per-quantile performance metrics
        - spread_metrics: Spread (Q5-Q1) metrics
        - ic_metrics: IC statistics
        """
        # Extract IC metrics
        ic = backtest_result.get("ic", {})

        # Extract spread metrics
        spread = backtest_result.get("spread", {})

        # Compute per-quantile metrics
        quantile_metrics = {}
        for q, data in backtest_result.get("quantiles", {}).items():
            if "daily_returns" in data:
                metrics = self.compute_metrics(data["daily_returns"])
                quantile_metrics[q] = metrics
            else:
                quantile_metrics[q] = data

        # Summary
        summary = {
            "n_dates": backtest_result.get("n_dates", 0),
            "n_stocks_avg": backtest_result.get("n_stocks_avg", 0),
            "spread_sharpe": spread.get("sharpe", 0),
            "spread_annual_return": spread.get("annual_return", 0),
            "ic_ir": ic.get("ir", 0),
            "ic_mean": ic.get("mean", 0),
            "ic_win_rate": ic.get("win_rate", 0),
        }

        return {
            "summary": summary,
            "quantile_metrics": quantile_metrics,
            "spread_metrics": spread,
            "ic_metrics": ic,
        }
