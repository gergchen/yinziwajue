# -*- coding: utf-8 -*-
"""Tests for auto factor generation system."""
import sys
import numpy as np
import pandas as pd
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


class TestAutoGenerator:
    """Phase 1: gplearn auto factor generation."""

    def test_custom_function_set_has_required_ops(self):
        """Function set must include basic arithmetic and time-series ops."""
        from factors.auto_generator import get_function_set
        fs = get_function_set()
        op_names = [f.name if hasattr(f, 'name') else f for f in fs]
        required = ['add', 'sub', 'mul', 'div', 'mean5', 'std5']
        for op in required:
            assert op in op_names, f"Missing operator: {op}"

    def test_ic_scorer_returns_float(self):
        """IC scorer must return a float between -1 and 1."""
        from factors.auto_generator import ic_scorer
        np.random.seed(42)
        y = pd.Series(np.random.randn(100))
        y_pred = pd.Series(np.random.randn(100))
        score = ic_scorer(y, y_pred)
        assert isinstance(score, float)
        assert -1 <= score <= 1

    def test_generate_factors_returns_expressions(self):
        """generate_factors must return list of {expression, ic} dicts."""
        from factors.auto_generator import generate_factors
        np.random.seed(42)
        n = 300
        df = pd.DataFrame({
            'ts_code': ['000001'] * n,
            'trade_date': pd.date_range('2026-01-01', periods=n),
            'open': np.random.randn(n) * 0.5 + 10,
            'high': np.random.randn(n) * 0.5 + 10.5,
            'low': np.random.randn(n) * 0.5 + 9.5,
            'close': np.random.randn(n) * 0.5 + 10,
            'vol': np.random.randint(1000, 10000, n).astype(float),
            'amount': np.random.randint(100000, 1000000, n).astype(float),
            'returns': np.random.randn(n) * 0.02,
        })
        results = generate_factors(df, n_factors=3, generations=2, population_size=20, hall_of_fame=10)
        assert isinstance(results, list)
        assert len(results) > 0
        assert 'expression' in results[0]
        assert 'ic' in results[0]


class TestAutoFactors:
    """Phase 1: Factor wrapper."""

    def test_wrap_expression_creates_factor(self):
        """wrap_expression must create a Factor instance with compute method."""
        from factors.auto_factors import wrap_expression
        expr = "add(X0, X1)"
        factor = wrap_expression("auto_test_1", expr)
        assert factor.name == "auto_test_1"
        assert hasattr(factor, 'compute')

    def test_dedup_removes_correlated_factors(self):
        """deduplicate_factors must remove highly correlated factors."""
        from factors.auto_generator import deduplicate_factors
        np.random.seed(42)
        data = np.random.randn(100)
        factors = [
            {'name': 'f1', 'values': pd.Series(data), 'ic': 0.05, 'expression': 'X0'},
            {'name': 'f2', 'values': pd.Series(data * 1.001), 'ic': 0.04, 'expression': 'X1'},
            {'name': 'f3', 'values': pd.Series(np.random.randn(100)), 'ic': 0.06, 'expression': 'X2'},
        ]
        result = deduplicate_factors(factors, threshold=0.9)
        assert len(result) == 2  # f2 should be removed (correlated with f1, lower IC)
        names = [r['name'] for r in result]
        assert 'f2' not in names


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])



