# -*- coding: utf-8 -*-
"""
进阶优化测试: MAD + PCA + 换手率平滑
============================================================
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
import pytest


@pytest.fixture
def sample_df():
    """构造模拟数据"""
    np.random.seed(42)
    n = 1000
    df = pd.DataFrame({
        'ts_code': ['000001.SZ'] * n,
        'trade_date': pd.date_range('2024-01-01', periods=n),
        'close': np.random.uniform(10, 50, n),
        'returns': np.random.randn(n) * 0.02,
        'factor_a': np.random.randn(n),
        'factor_b': np.random.randn(n),
        'factor_c': np.random.randn(n),
    })
    # 添加极端值
    df.loc[0, 'factor_a'] = 1000  # 极端值
    df.loc[1, 'factor_a'] = -1000  # 极端值
    return df


class TestRobustZscore:
    """MAD 去极值测试"""

    def test_mad_winsorize(self, sample_df):
        """MAD 去极值应该限制极端值"""
        from factors.robust_zscore import mad_winsorize

        original = sample_df['factor_a']
        winsorized = mad_winsorize(original)

        # 极端值应该被限制
        assert winsorized.max() < original.max()
        assert winsorized.min() > original.min()

    def test_robust_zscore(self, sample_df):
        """鲁棒 Z-score 应该对极端值不敏感"""
        from factors.robust_zscore import robust_zscore

        z = robust_zscore(sample_df['factor_a'])

        # Z-score 应该有合理的范围
        assert z.abs().max() < 10  # 不应该有极端 Z-score

    def test_robust_zscore_grouped(self, sample_df):
        """分组鲁棒 Z-score"""
        from factors.robust_zscore import robust_zscore_grouped

        z = robust_zscore_grouped(sample_df, 'factor_a')

        assert len(z) == len(sample_df)
        assert not z.isna().all()


class TestFactorOrthogonalization:
    """因子正交化测试"""

    def test_correlation_matrix(self, sample_df):
        """相关性矩阵计算"""
        from factors.factor_orthogonalization import compute_correlation_matrix

        factor_names = ['factor_a', 'factor_b', 'factor_c']
        corr = compute_correlation_matrix(sample_df, factor_names)

        if not corr.empty:
            assert corr.shape[0] == corr.shape[1]
            # 对角线应该接近 1
            for i in range(len(corr)):
                assert abs(corr.iloc[i, i] - 1.0) < 0.01

    def test_find_highly_correlated(self, sample_df):
        """找出高度相关的因子对"""
        from factors.factor_orthogonalization import find_highly_correlated_pairs, compute_correlation_matrix

        factor_names = ['factor_a', 'factor_b', 'factor_c']
        corr = compute_correlation_matrix(sample_df, factor_names)

        if not corr.empty:
            pairs = find_highly_correlated_pairs(corr, threshold=0.5)
            assert isinstance(pairs, list)


class TestTurnoverSmoother:
    """换手率平滑测试"""

    def test_smooth_regime_transition(self):
        """Regime 切换平滑"""
        from factors.turnover_smoother import TurnoverSmoother

        smoother = TurnoverSmoother(min_hold_days=3)

        # 持仓天数不够，不切换
        result = smoother.smooth_regime_transition('bull', 'bear', 0.6, 1)
        assert result == 'bull'

        # 持仓天数够，置信度高，切换
        result = smoother.smooth_regime_transition('bull', 'bear', 0.8, 5)
        assert result == 'bear'

    def test_smooth_ic_weights(self):
        """IC 权重平滑"""
        from factors.turnover_smoother import TurnoverSmoother

        smoother = TurnoverSmoother()

        current = {'factor_a': 1.0, 'factor_b': 0.5}
        new = {'factor_a': 0.5, 'factor_b': 1.0}

        smoothed = smoother.smooth_ic_weights(current, new, alpha=0.3)

        # 权重应该被平滑
        assert smoothed['factor_a'] < 1.0
        assert smoothed['factor_a'] > 0.5

    def test_should_replace_position(self):
        """持仓替换判断"""
        from factors.turnover_smoother import TurnoverSmoother

        smoother = TurnoverSmoother(position_tolerance=10, min_hold_days=3)

        # 持仓天数不够，不换
        assert not smoother.should_replace_position(5, 1, 1)

        # 当前持仓在容忍范围内，不换
        assert not smoother.should_replace_position(8, 3, 5)

        # 当前持仓超出容忍范围，新股票明显更好，换
        assert smoother.should_replace_position(20, 5, 5)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
