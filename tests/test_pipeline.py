# -*- coding: utf-8 -*-
"""Tests for MultiFactorPipeline."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import pytest
from unittest.mock import patch, MagicMock
from multi_factor.pipeline import MultiFactorPipeline


@pytest.fixture
def sample_panel_data():
    """Create synthetic panel data for pipeline testing."""
    np.random.seed(42)
    n_stocks = 50
    n_dates = 30
    dates = pd.date_range("2026-01-01", periods=n_dates, freq="B")
    codes = [f"{i:06d}.SZ" for i in range(1, n_stocks + 1)]

    rows = []
    for date in dates:
        for code in codes:
            row = {
                "trade_date": date,
                "ts_code": code,
                "open": np.random.uniform(10, 50),
                "high": np.random.uniform(10, 50),
                "low": np.random.uniform(10, 50),
                "close": np.random.uniform(10, 50),
                "vol": np.random.uniform(1000, 10000),
                "amount": np.random.uniform(10000, 100000),
                "returns": np.random.randn() * 0.02,
                "next_return": np.random.randn() * 0.02,
            }
            # Add some factor columns
            for i in range(5):
                row[f"factor_{i}"] = np.random.randn()
            rows.append(row)
    return pd.DataFrame(rows)


class TestPipelineInit:
    def test_default_initialization(self):
        pipeline = MultiFactorPipeline()
        assert pipeline.n_quantiles == 5
        assert pipeline.rebalance_freq == "W"

    def test_custom_initialization(self):
        pipeline = MultiFactorPipeline(n_quantiles=3, rebalance_freq="D")
        assert pipeline.n_quantiles == 3
        assert pipeline.rebalance_freq == "D"


class TestPipelineRun:
    @patch("multi_factor.pipeline.pd.read_parquet")
    def test_run_with_factor_cols(self, mock_read_parquet, sample_panel_data):
        mock_read_parquet.return_value = sample_panel_data

        pipeline = MultiFactorPipeline()
        factor_cols = ["factor_0", "factor_1", "factor_2"]
        result = pipeline.run(factor_cols=factor_cols, use_ic_weights=False)

        assert "backtest" in result
        assert "report" in result
        assert "weights" in result

    @patch("multi_factor.pipeline.pd.read_parquet")
    def test_run_with_ic_weights(self, mock_read_parquet, sample_panel_data):
        mock_read_parquet.return_value = sample_panel_data

        pipeline = MultiFactorPipeline()
        factor_cols = ["factor_0", "factor_1", "factor_2"]
        result = pipeline.run(factor_cols=factor_cols, use_ic_weights=True)

        assert "backtest" in result
        assert "report" in result
        assert "weights" in result
        # Weights should sum to 1
        weights = result["weights"]
        assert abs(sum(weights.values()) - 1.0) < 1e-10

    @patch("multi_factor.pipeline.pd.read_parquet")
    def test_run_with_all_factors(self, mock_read_parquet, sample_panel_data):
        mock_read_parquet.return_value = sample_panel_data

        pipeline = MultiFactorPipeline()
        result = pipeline.run(factor_cols=None, use_ic_weights=False)

        assert "backtest" in result
        assert "report" in result
        assert "weights" in result

    @patch("multi_factor.pipeline.pd.read_parquet")
    def test_report_contains_summary(self, mock_read_parquet, sample_panel_data):
        mock_read_parquet.return_value = sample_panel_data

        pipeline = MultiFactorPipeline()
        factor_cols = ["factor_0", "factor_1"]
        result = pipeline.run(factor_cols=factor_cols, use_ic_weights=False)

        report = result["report"]
        assert "summary" in report
        assert "quantile_metrics" in report
        assert "spread_metrics" in report
        assert "ic_metrics" in report


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
