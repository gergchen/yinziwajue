# -*- coding: utf-8 -*-
"""Tests for FactorTrendAnalyzer."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import pytest

from analysis.factor_trend import FactorTrendAnalyzer


def _make_df(momentum_trend, price_relation, n=30):
    """Build a synthetic DataFrame that matches the expected factor schema.

    Parameters
    ----------
    momentum_trend : str
        'rising' | 'falling' | 'flat'
    price_relation : str
        'bullish' (close > MA5 > MA20) | 'bearish' (close < MA5 < MA20) | 'sideways'
    n : int
        Number of rows.
    """
    dates = pd.date_range('2025-01-01', periods=n)

    if momentum_trend == 'rising':
        mom = np.linspace(-5, 15, n)
    elif momentum_trend == 'falling':
        mom = np.linspace(10, -12, n)
    else:
        mom = np.random.RandomState(42).uniform(-1, 1, n)

    if price_relation == 'bullish':
        close = np.linspace(10, 20, n)          # steadily rising
        vol20 = np.linspace(0.30, 0.15, n)      # declining volatility
    elif price_relation == 'bearish':
        close = np.linspace(20, 10, n)          # steadily falling
        vol20 = np.linspace(0.15, 0.35, n)      # rising volatility
    else:
        base = 15.0
        close = base + np.sin(np.linspace(0, 4 * np.pi, n)) * 0.3
        vol20 = np.full(n, 0.20)

    ma5 = pd.Series(close).rolling(5).mean().bfill().values
    ma20 = pd.Series(close).rolling(20).mean().bfill().values

    df = pd.DataFrame({
        'trade_date': dates,
        'close': close,
        'ma5': ma5,
        'ma20': ma20,
        'momentum_20': mom,
        'volatility_20': vol20,
    })
    return df


class TestFactorTrendAnalyzer:
    """Verify FactorTrendAnalyzer.detect_trend() output structure and semantics."""

    REQUIRED_KEYS = {'stage', 'confidence', 'factors', 'details'}
    VALID_STAGES = {'uptrend', 'oscillating', 'downtrend', 'transitioning'}

    # ---- helper for common assertions ----
    def _assert_result_shape(self, result):
        assert isinstance(result, dict), "detect_trend must return a dict"
        assert self.REQUIRED_KEYS <= set(result.keys()), (
            f"Missing keys: {self.REQUIRED_KEYS - set(result.keys())}"
        )
        assert result['stage'] in self.VALID_STAGES, (
            f"stage={result['stage']!r} not in {self.VALID_STAGES}"
        )
        assert 0.0 <= result['confidence'] <= 1.0, (
            f"confidence={result['confidence']} out of [0, 1]"
        )

    # ---- tests ----
    def test_detect_uptrend(self):
        """Rising momentum + prices above MA -> stage='uptrend'."""
        df = _make_df(momentum_trend='rising', price_relation='bullish')
        analyzer = FactorTrendAnalyzer()
        result = analyzer.detect_trend(df)

        self._assert_result_shape(result)
        assert result['stage'] == 'uptrend', (
            f"Expected 'uptrend', got '{result['stage']}'"
        )

    def test_detect_downtrend(self):
        """Falling momentum + prices below MA -> stage='downtrend'."""
        df = _make_df(momentum_trend='falling', price_relation='bearish')
        analyzer = FactorTrendAnalyzer()
        result = analyzer.detect_trend(df)

        self._assert_result_shape(result)
        assert result['stage'] == 'downtrend', (
            f"Expected 'downtrend', got '{result['stage']}'"
        )

    def test_detect_oscillating(self):
        """Near-zero momentum + sideways prices -> stage='oscillating'."""
        df = _make_df(momentum_trend='flat', price_relation='sideways')
        analyzer = FactorTrendAnalyzer()
        result = analyzer.detect_trend(df)

        self._assert_result_shape(result)
        assert result['stage'] == 'oscillating', (
            f"Expected 'oscillating', got '{result['stage']}'"
        )
