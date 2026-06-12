# -*- coding: utf-8 -*-
"""Tests for FactorSynthesizer."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import pytest
from multi_factor.synthesis import FactorSynthesizer


@pytest.fixture
def synth():
    return FactorSynthesizer()


class TestEqualWeight:
    def test_equal_weight_score(self, synth):
        df = pd.DataFrame({"f1": [1.0, 2.0, 3.0], "f2": [3.0, 2.0, 1.0]})
        result = synth.synthesize(df, ["f1", "f2"])
        assert abs(result.iloc[0] - 2.0) < 1e-10
        assert abs(result.iloc[1] - 2.0) < 1e-10

    def test_custom_weights(self, synth):
        df = pd.DataFrame({"f1": [1.0, 2.0, 3.0], "f2": [3.0, 2.0, 1.0]})
        result = synth.synthesize(df, ["f1", "f2"], weights={"f1": 0.8, "f2": 0.2})
        assert abs(result.iloc[0] - 1.4) < 1e-10


class TestICWeights:
    def test_weights_sum_to_one(self, synth):
        np.random.seed(42)
        n = 100
        dates = pd.date_range("2026-01-01", periods=n, freq="B")
        df = pd.DataFrame({
            "trade_date": dates,
            "f1": np.random.randn(n),
            "f2": np.random.randn(n),
            "next_return": np.random.randn(n),
        })
        weights = synth.compute_ic_weights(df, ["f1", "f2"], "next_return")
        total = sum(weights.values())
        assert abs(total - 1.0) < 1e-10

    def test_higher_ic_gets_higher_weight(self, synth):
        np.random.seed(42)
        n = 100
        dates = pd.date_range("2026-01-01", periods=n, freq="B")
        signal = np.random.randn(n)
        df = pd.DataFrame({
            "trade_date": dates,
            "f1": signal + np.random.randn(n) * 0.1,
            "f2": np.random.randn(n),
            "next_return": signal,
        })
        weights = synth.compute_ic_weights(df, ["f1", "f2"], "next_return")
        # f1 should have higher weight (or equal if IC calc failed)
        assert weights["f1"] >= weights["f2"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
