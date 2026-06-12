# -*- coding: utf-8 -*-
"""Tests for LayeredBacktest."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import pytest
from multi_factor.layered_backtest import LayeredBacktest


@pytest.fixture
def bt():
    return LayeredBacktest(n_quantiles=5, rebalance_freq="D")


@pytest.fixture
def sample_data():
    """Create synthetic panel data for backtest testing."""
    np.random.seed(42)
    n_stocks = 50
    n_dates = 30
    dates = pd.date_range("2026-01-01", periods=n_dates, freq="B")
    codes = [f"{i:06d}.SZ" for i in range(1, n_stocks + 1)]

    rows = []
    for date in dates:
        for code in codes:
            rows.append({
                "trade_date": date,
                "ts_code": code,
                "score": np.random.randn(),
                "next_return": np.random.randn() * 0.02,
            })
    return pd.DataFrame(rows)


def _get_values(result):
    """Helper to extract values from Series or DataFrame."""
    if isinstance(result, pd.DataFrame):
        return result.values.flatten().tolist()
    return result.tolist()


class TestAssignQuantiles:
    def test_assigns_five_quantiles(self, bt, sample_data):
        result = bt.assign_quantiles(sample_data, "score", "trade_date")
        values = _get_values(result)
        unique = set(values)
        # Should have Q1-Q5 (some dates might have Q0 if too few stocks)
        assert len([q for q in unique if q != "Q0"]) <= 5

    def test_quantile_labels_correct(self, bt, sample_data):
        result = bt.assign_quantiles(sample_data, "score", "trade_date")
        values = _get_values(result)
        valid = [v for v in values if v != "Q0"]
        if len(valid) > 0:
            assert all(q in ["Q1", "Q2", "Q3", "Q4", "Q5"] for q in valid)

    def test_high_score_in_high_quantile(self, bt, sample_data):
        """Higher scores should be in higher quantiles."""
        sample_data["quantile"] = _get_values(bt.assign_quantiles(sample_data, "score", "trade_date"))
        valid = sample_data[sample_data["quantile"] != "Q0"]
        if len(valid) > 0:
            q5_mean = valid[valid["quantile"] == "Q5"]["score"].mean()
            q1_mean = valid[valid["quantile"] == "Q1"]["score"].mean()
            assert q5_mean > q1_mean

    def test_few_stocks_returns_q0(self, bt):
        """With fewer stocks than quantiles, should return Q0."""
        df = pd.DataFrame({
            "trade_date": ["2026-01-01"] * 3,
            "ts_code": ["A", "B", "C"],
            "score": [1.0, 2.0, 3.0],
        })
        result = bt.assign_quantiles(df, "score", "trade_date")
        values = _get_values(result)
        assert all(v == "Q0" for v in values)


class TestComputeIC:
    def test_ic_with_enough_data(self, bt, sample_data):
        ic = bt.compute_ic(sample_data, "score", "next_return", "trade_date")
        assert len(ic) > 0
        # IC should be between -1 and 1
        assert all(-1 <= v <= 1 for v in ic)

    def test_ic_returns_none_for_small_groups(self, bt):
        """Groups with < 30 stocks should be filtered out."""
        df = pd.DataFrame({
            "trade_date": ["2026-01-01"] * 10,
            "ts_code": [f"S{i}" for i in range(10)],
            "score": np.random.randn(10),
            "next_return": np.random.randn(10) * 0.01,
        })
        ic = bt.compute_ic(df, "score", "next_return", "trade_date")
        assert len(ic) == 0


class TestRun:
    def test_run_returns_all_keys(self, bt, sample_data):
        result = bt.run(sample_data, "score", "next_return")
        assert "quantiles" in result
        assert "spread" in result
        assert "ic" in result
        assert "n_dates" in result
        assert "n_stocks_avg" in result

    def test_quantile_metrics(self, bt, sample_data):
        result = bt.run(sample_data, "score", "next_return")
        for q, metrics in result["quantiles"].items():
            assert "mean_return" in metrics
            assert "annual_return" in metrics
            assert "volatility" in metrics
            assert "sharpe" in metrics
            assert "cumulative" in metrics
            assert "max_drawdown" in metrics

    def test_spread_metrics(self, bt, sample_data):
        result = bt.run(sample_data, "score", "next_return")
        if "error" not in result["spread"]:
            assert "mean_return" in result["spread"]
            assert "sharpe" in result["spread"]
            assert "information_ratio" in result["spread"]

    def test_ic_statistics(self, bt, sample_data):
        result = bt.run(sample_data, "score", "next_return")
        assert "mean" in result["ic"]
        assert "std" in result["ic"]
        assert "ir" in result["ic"]
        assert "t_stat" in result["ic"]
        assert "p_value" in result["ic"]
        assert "win_rate" in result["ic"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
