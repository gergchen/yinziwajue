# -*- coding: utf-8 -*-
"""
P0 集成测试: Regime Detection + IC 动态调权 + 波动率仓位
============================================================
TDD: 先写测试，再改代码
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
import pytest


@pytest.fixture
def sample_df():
    """构造模拟数据: 50只股票, 120天"""
    np.random.seed(42)
    n_stocks = 50
    n_days = 120
    codes = [f'{i:06d}.SZ' for i in range(1, n_stocks + 1)] * n_days
    dates = pd.date_range('2024-01-01', periods=n_days).tolist() * n_stocks
    
    n = n_stocks * n_days
    close = np.random.uniform(10, 50, n)
    returns = np.random.randn(n) * 0.02
    
    df = pd.DataFrame({
        'ts_code': sorted(codes),
        'trade_date': sorted(dates),
        'close': close,
        'open': close * 0.99,
        'high': close * 1.02,
        'low': close * 0.98,
        'vol': np.random.uniform(1e6, 1e7, n),
        'amount': np.random.uniform(1e7, 1e8, n),
        'returns': returns,
        # 模拟因子
        'overnight_ret': np.random.randn(n) * 0.01,
        'rev_1': np.random.randn(n) * 0.02,
        'close_position': np.random.randn(n) * 0.1,
        'intraday_mom': np.random.randn(n) * 0.01,
        'amihud_5': np.abs(np.random.randn(n) * 0.001),
        'volume_shock': np.random.randn(n) * 0.5,
        'realized_vol_60': np.abs(np.random.randn(n) * 0.02),
        'rev_3': np.random.randn(n) * 0.03,
    })
    return df


class TestRegimeDetectorIntegration:
    """P0-1: RegimeDetector 接入选股流程"""

    def test_regime_detector_returns_valid_regimes(self, sample_df):
        """RegimeDetector.classify() 应该返回有效 regime"""
        from regime.regime_detector import RegimeDetector
        detector = RegimeDetector()
        result = detector.classify(sample_df)
        assert 'regime' in result.columns
        valid = {'bull', 'bear', 'sideways', 'high_vol'}
        actual = set(result['regime'].dropna().unique())
        assert actual.issubset(valid), f"无效 regime: {actual - valid}"

    def test_regime_affects_factor_weights(self, sample_df):
        """根据 regime 调整因子权重"""
        from regime.regime_detector import RegimeDetector
        from config import REGIME_FACTOR_ADJUST, BUY_FACTORS
        
        detector = RegimeDetector()
        result = detector.classify(sample_df)
        latest_date = result['trade_date'].max()
        regime = result[result['trade_date'] == latest_date]['regime'].iloc[0]
        
        # 根据 regime 调整权重
        adjusted = {}
        for factor, (direction, weight) in BUY_FACTORS.items():
            adj_weight = weight
            if regime in REGIME_FACTOR_ADJUST:
                rules = REGIME_FACTOR_ADJUST[regime]
                if factor in rules.get('boost', []):
                    adj_weight *= rules.get('boost_ratio', 1.0)
                elif factor in rules.get('reduce', []):
                    adj_weight *= rules.get('reduce_ratio', 1.0)
            adjusted[factor] = (direction, adj_weight)
        
        # 至少有部分因子权重被调整
        original_weights = {f: w for f, (_, w) in BUY_FACTORS.items()}
        adjusted_weights = {f: w for f, (_, w) in adjusted.items()}
        assert adjusted_weights != original_weights or regime == 'sideways'

    def test_bear_regime_skips_selection(self, sample_df):
        """熊市/高波动时应该跳过选股或返回空"""
        from regime.regime_detector import RegimeDetector
        from config import REGIME_RULES
        
        detector = RegimeDetector()
        result = detector.classify(sample_df)
        latest_date = result['trade_date'].max()
        regime = result[result['trade_date'] == latest_date]['regime'].iloc[0]
        
        # 如果是 bear 或 high_vol，position_ratio 应该是 0
        if regime in ('bear', 'high_vol'):
            rule = REGIME_RULES.get(regime, {})
            assert rule.get('position', 1.0) == 0.0


class TestICDynamicWeights:
    """P0-2: IC 自动调权重"""

    def test_ic_monitor_evaluate_all(self, sample_df):
        """ICMonitor.evaluate_all() 应该返回因子评估结果"""
        from evaluation.ic_monitor import ICMonitor
        
        # 添加 next_return 列
        sample_df['next_return'] = sample_df.groupby('ts_code')['returns'].shift(-1)
        
        monitor = ICMonitor()
        factor_names = ['overnight_ret', 'rev_1', 'close_position', 'intraday_mom']
        report = monitor.evaluate_all(sample_df, factor_names)
        
        assert len(report) > 0
        assert 'factor' in report.columns
        assert 'verdict' in report.columns

    def test_ic_monitor_get_adjusted_weights(self, sample_df):
        """ICMonitor.get_adjusted_weights() 应该返回调整后的权重"""
        from evaluation.ic_monitor import ICMonitor
        from config import BUY_FACTORS
        
        monitor = ICMonitor()
        # get_adjusted_weights 期望 {name: (direction, weight)} 格式
        adjusted = monitor.get_adjusted_weights(BUY_FACTORS)
        
        assert isinstance(adjusted, dict)
        assert len(adjusted) == len(BUY_FACTORS)
        # 所有权重应该 >= 0
        for _, (_, w) in adjusted.items():
            assert w >= 0

    def test_factor_calculator_accepts_dynamic_weights(self, sample_df):
        """FactorCalculator 应该支持动态权重"""
        from factor_calculator import FactorCalculator
        
        calc = FactorCalculator(sample_df)
        
        # 默认权重
        score1 = calc.compute_buy_score(sample_df)
        
        # 动态权重 (direction, weight) 格式
        dynamic_weights = {
            'overnight_ret': ('long', 2.0),
            'rev_1': ('short', 0.5),
        }
        score2 = calc.compute_buy_score(sample_df, weights=dynamic_weights)
        
        # 两个分数应该不同
        assert not np.allclose(score1.values, score2.values, atol=1e-6)


class TestVolatilityPositionSizing:
    """P0-3: 波动率动态仓位"""

    def test_vol_adjusted_size_basic(self):
        """vol_adjusted_size 基本功能"""
        from config import vol_adjusted_size, TARGET_VOLATILITY
        
        # 低波动 → 满仓
        low_vol = 0.01  # 1% daily vol
        size = vol_adjusted_size(0.10, low_vol)
        assert size >= 0.10  # 应该 >= 基础仓位
        
        # 高波动 → 减仓
        high_vol = 0.05  # 5% daily vol
        size = vol_adjusted_size(0.10, high_vol)
        assert size < 0.10  # 应该 < 基础仓位

    def test_vol_adjusted_size_caps_at_2x(self):
        """vol_adjusted_size 不应超过 2 倍基础仓位"""
        from config import vol_adjusted_size
        
        very_low_vol = 0.001
        size = vol_adjusted_size(0.10, very_low_vol)
        assert size <= 0.20  # max 2x

    def test_position_sizing_per_stock(self, sample_df):
        """每只股票应该有不同的仓位（基于波动率）"""
        from config import vol_adjusted_size, POSITION_SIZE
        
        # 计算每只股票的波动率
        latest_date = sample_df['trade_date'].max()
        recent = sample_df[sample_df['trade_date'] >= latest_date - pd.Timedelta(days=20)]
        stock_vol = recent.groupby('ts_code')['returns'].std()
        
        # 每只股票的仓位应该不同
        positions = {}
        for code, vol in stock_vol.items():
            if vol > 0:
                positions[code] = vol_adjusted_size(POSITION_SIZE, vol)
        
        # 至少有两只股票仓位不同
        unique_positions = set(round(v, 4) for v in positions.values())
        assert len(unique_positions) > 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

