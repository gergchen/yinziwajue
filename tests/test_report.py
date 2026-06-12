# -*- coding: utf-8 -*-
"""Tests for ReportGenerator."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import pytest
from multi_factor.report import ReportGenerator


@pytest.fixture
def rg():
    return ReportGenerator()


@pytest.fixture
def sample_returns():
    """Create sample daily returns series."""
    np.random.seed(42)
    dates = pd.date_range("2026-01-01", periods=252, freq="B")
    returns = pd.Series(np.random.randn(252) * 0.02, index=dates)
    return returns


@pytest.fixture
def sample_backtest_result():
    """Create sample backtest result dict."""
    np.random.seed(42)
    dates = pd.date_range("2026-01-01", periods=252, freq="B")
    
    # Create quantile daily returns
    q1_returns = pd.Series(np.random.randn(252) * 0.01 - 0.0005, index=dates)
    q5_returns = pd.Series(np.random.randn(252) * 0.01 + 0.0005, index=dates)
    
    return {
        "quantiles": {
            "Q1": {"daily_returns": q1_returns},
            "Q5": {"daily_returns": q5_returns},
        },
        "spread": {
            "mean_return": 0.001,
            "annual_return": 0.25,
            "sharpe": 1.5,
        },
        "ic": {
            "mean": 0.05,
            "std": 0.1,
            "ir": 0.5,
            "t_stat": 3.0,
            "p_value": 0.001,
            "win_rate": 0.6,
        },
        "n_dates": 252,
        "n_stocks_avg": 50,
    }


class TestComputeMetrics:
    def test_returns_dict_with_required_keys(self, rg, sample_returns):
        metrics = rg.compute_metrics(sample_returns)
        assert "annual_return" in metrics
        assert "annual_volatility" in metrics
        assert "sharpe" in metrics
        assert "max_drawdown" in metrics

    def test_annual_return_reasonable(self, rg, sample_returns):
        metrics = rg.compute_metrics(sample_returns)
        # Should be between -100% and +100% for random returns
        assert -1.0 <= metrics["annual_return"] <= 1.0

    def test_volatility_positive(self, rg, sample_returns):
        metrics = rg.compute_metrics(sample_returns)
        assert metrics["annual_volatility"] > 0

    def test_max_drawdown_negative(self, rg, sample_returns):
        metrics = rg.compute_metrics(sample_returns)
        assert metrics["max_drawdown"] <= 0

    def test_sharpe_reasonable(self, rg, sample_returns):
        metrics = rg.compute_metrics(sample_returns)
        # Sharpe should be between -5 and 5 for random returns
        assert -5 <= metrics["sharpe"] <= 5


class TestGenerate:
    def test_returns_dict_with_required_keys(self, rg, sample_backtest_result):
        report = rg.generate(sample_backtest_result)
        assert "summary" in report
        assert "quantile_metrics" in report
        assert "spread_metrics" in report
        assert "ic_metrics" in report

    def test_summary_contains_key_metrics(self, rg, sample_backtest_result):
        report = rg.generate(sample_backtest_result)
        summary = report["summary"]
        assert "n_dates" in summary
        assert "n_stocks_avg" in summary
        assert "spread_sharpe" in summary
        assert "ic_ir" in summary

    def test_quantile_metrics_computed(self, rg, sample_backtest_result):
        report = rg.generate(sample_backtest_result)
        for q in ["Q1", "Q5"]:
            assert q in report["quantile_metrics"]
            metrics = report["quantile_metrics"][q]
            assert "annual_return" in metrics
            assert "sharpe" in metrics
            assert "max_drawdown" in metrics

    def test_spread_metrics_included(self, rg, sample_backtest_result):
        report = rg.generate(sample_backtest_result)
        assert "mean_return" in report["spread_metrics"]
        assert "annual_return" in report["spread_metrics"]
        assert "sharpe" in report["spread_metrics"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
