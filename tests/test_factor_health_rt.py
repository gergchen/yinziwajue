# -*- coding: utf-8 -*-
"""Tests for FactorHealthChecker (real-time)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import pytest

from analysis.factor_health_rt import FactorHealthChecker


def _make_ic_series(values):
    """Build a pd.Series with datetime index simulating daily IC values."""
    dates = pd.date_range("2025-01-01", periods=len(values), freq="B")
    return pd.Series(values, index=dates, name="ic")


class TestFactorHealthChecker:
    """Three test cases as specified."""

    def test_healthy_factor(self):
        """IC mean > 0.015 and stable slope -> status = healthy."""
        np.random.seed(42)
        # Stable IC around 0.03, tiny noise
        values = np.random.normal(0.03, 0.005, 60)
        ic_series = _make_ic_series(values)

        checker = FactorHealthChecker()
        result = checker.assess("test_healthy", ic_series)

        assert set(["factor", "status", "ic_20d", "ic_mean", "slope", "trend"]).issubset(result.keys()), \
            f"Missing keys: {set(['factor','status','ic_20d','ic_mean','slope','trend']) - set(result.keys())}"
        assert result["factor"] == "test_healthy"
        assert result["status"] == "healthy", f"Expected 'healthy', got '{result['status']}'"
        assert result["ic_20d"] > 0.015
        assert result["trend"] in ("stable", "improving")

    def test_decaying_factor(self):
        """IC starts high then declines -> status in [decaying, healthy]."""
        np.random.seed(123)
        # Start high, decay over time
        values = np.concatenate([
            np.random.normal(0.04, 0.005, 30),
            np.random.normal(0.01, 0.005, 30),
        ])
        ic_series = _make_ic_series(values)

        checker = FactorHealthChecker()
        result = checker.assess("test_decaying", ic_series)

        assert set(["factor", "status", "ic_20d", "ic_mean", "slope", "trend"]).issubset(result.keys())
        assert result["factor"] == "test_decaying"
        assert result["status"] in ("decaying", "healthy"), \
            f"Expected decaying/healthy, got '{result['status']}'"

    def test_failed_factor(self):
        """IC mean < 0.005 -> status in [failed, decaying]."""
        np.random.seed(7)
        # Very low IC
        values = np.random.normal(0.002, 0.003, 60)
        ic_series = _make_ic_series(values)

        checker = FactorHealthChecker()
        result = checker.assess("test_failed", ic_series)

        assert set(["factor", "status", "ic_20d", "ic_mean", "slope", "trend"]).issubset(result.keys())
        assert result["factor"] == "test_failed"
        assert result["status"] in ("failed", "decaying"), \
            f"Expected failed/decaying, got '{result['status']}'"
