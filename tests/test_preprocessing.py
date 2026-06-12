# -*- coding: utf-8 -*-
"""Tests for Preprocessor."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import pytest
from multi_factor.preprocessing import Preprocessor


@pytest.fixture
def pp():
    return Preprocessor()


class TestWinsorize:
    def test_clips_extreme_values(self, pp):
        s = pd.Series([1, 2, 3, 4, 5, 100.0])
        result = pp.winsorize_mad(s, n_mad=3)
        assert result.max() < 100

    def test_preserves_normal_values(self, pp):
        s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
        result = pp.winsorize_mad(s, n_mad=3)
        # Normal values should be preserved (within 3 MAD)
        assert len(result.dropna()) == len(s)


class TestNeutralize:
    def test_residual_mean_near_zero(self, pp):
        np.random.seed(42)
        n = 100
        industry = pd.Series(np.random.choice(["A", "B", "C"], n))
        mktcap = pd.Series(np.random.lognormal(10, 1, n))
        # Factor correlated with industry
        factor = pd.Series(np.random.randn(n) + (industry == "A").astype(float) * 2)
        result = pp.neutralize(factor, industry, mktcap)
        residual = result.dropna()
        assert abs(residual.mean()) < 0.5  # should be near zero


class TestStandardize:
    def test_mean_zero_std_one(self, pp):
        s = pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10.0])
        result = pp.standardize(s)
        assert abs(result.mean()) < 1e-10
        assert abs(result.std() - 1.0) < 1e-10


class TestPreprocessCrossSection:
    def test_output_shape_preserved(self, pp):
        np.random.seed(42)
        df = pd.DataFrame({
            "factor1": np.random.randn(50),
            "factor2": np.random.randn(50),
            "industry": np.random.choice(["A", "B", "C"], 50),
            "mktcap": np.random.lognormal(10, 1, 50),
        })
        result = pp.preprocess_cross_section(df, ["factor1", "factor2"])
        assert result.shape == df.shape

    def test_processed_factors_are_standardized(self, pp):
        np.random.seed(42)
        df = pd.DataFrame({
            "factor1": np.random.randn(100) * 5 + 10,
            "industry": np.random.choice(["A", "B"], 100),
            "mktcap": np.random.lognormal(10, 1, 100),
        })
        result = pp.preprocess_cross_section(df, ["factor1"])
        assert abs(result["factor1"].mean()) < 0.5
        assert abs(result["factor1"].std() - 1.0) < 0.5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
