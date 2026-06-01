import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
import pytest


class TestShortTermFactors:
    """短线因子单元测试。"""

    @pytest.fixture
    def sample_df(self):
        np.random.seed(42)
        n = 200
        codes = ['000001.SZ'] * 100 + ['600519.SH'] * 100
        dates = pd.date_range('2024-01-01', periods=100).tolist() * 2
        close = np.random.uniform(10, 20, n)
        df = pd.DataFrame({
            'ts_code': codes,
            'trade_date': sorted(dates) * 1,
            'open': close * np.random.uniform(0.98, 1.02, n),
            'high': close * np.random.uniform(1.00, 1.05, n),
            'low': close * np.random.uniform(0.95, 1.00, n),
            'close': close,
            'vol': np.random.uniform(1e6, 1e7, n),
            'amount': np.random.uniform(1e7, 1e8, n),
        })
        df = df.sort_values(['ts_code', 'trade_date']).reset_index(drop=True)
        df['returns'] = df.groupby('ts_code')['close'].pct_change()
        return df

    def test_rev_1(self, sample_df):
        from factors.short_term import Rev1
        factor = Rev1()
        result = factor.compute(sample_df)
        assert len(result) == len(sample_df)
        assert not result.isna().all()

    def test_overnight_ret(self, sample_df):
        from factors.short_term import OvernightReturn
        factor = OvernightReturn()
        result = factor.compute(sample_df)
        assert len(result) == len(sample_df)

    def test_close_position(self, sample_df):
        from factors.short_term import ClosePosition
        factor = ClosePosition()
        result = factor.compute(sample_df)
        valid = result.dropna()
        if len(valid) > 0:
            assert valid.max() <= 1.01
            assert valid.min() >= -0.01

    def test_volume_shock(self, sample_df):
        from factors.short_term import VolumeShock
        factor = VolumeShock()
        result = factor.compute(sample_df)
        assert len(result) == len(sample_df)

    def test_rsi_6(self, sample_df):
        from factors.short_term import RSI6
        factor = RSI6()
        result = factor.compute(sample_df)
        valid = result.dropna()
        if len(valid) > 0:
            assert valid.max() <= 1.01
            assert valid.min() >= -1.01


class TestRegimeDetector:
    """市场状态检测测试。"""

    @pytest.fixture
    def sample_df(self):
        np.random.seed(42)
        n = 500
        codes = ['000001.SZ'] * 250 + ['600519.SH'] * 250
        dates = pd.date_range('2023-01-01', periods=250).tolist() * 2
        close = np.cumsum(np.random.randn(n) * 0.02) + 100
        df = pd.DataFrame({
            'ts_code': codes,
            'trade_date': sorted(dates),
            'close': close,
            'open': close * 0.99,
            'high': close * 1.01,
            'low': close * 0.98,
            'vol': np.random.uniform(1e6, 1e7, n),
            'amount': np.random.uniform(1e7, 1e8, n),
        })
        df['returns'] = df.groupby('ts_code')['close'].pct_change()
        return df

    def test_classify(self, sample_df):
        from regime.regime_detector import RegimeDetector
        detector = RegimeDetector()
        result = detector.classify(sample_df)
        assert 'regime' in result.columns
        valid_regimes = {'bull', 'bear', 'sideways', 'high_vol'}
        actual = set(result['regime'].dropna().unique())
        assert actual.issubset(valid_regimes)


class TestAshareConstraints:
    """A股约束测试。"""

    def test_init(self):
        from constraints.a_share_rules import AShareConstraints
        c = AShareConstraints()
        assert c.enforce_limit_up is True
        assert c.enforce_t1 is True

    def test_identify_limit(self):
        from constraints.a_share_rules import AShareConstraints
        c = AShareConstraints()
        df = pd.DataFrame({
            'ts_code': ['000001.SZ', '000002.SZ'],
            'trade_date': pd.Timestamp('2024-01-01'),
            'open': [10.0, 10.0],
            'high': [11.0, 10.5],
            'low': [9.9, 9.5],
            'close': [11.0, 10.0],
            'vol': [1e6, 1e6],
        })
        df['daily_ret'] = [0.10, 0.0]
        result = c.identify_limit_stocks(df)
        assert 'is_limit_up' in result.columns
        assert 'is_limit_down' in result.columns
        assert 'is_suspended' in result.columns


class TestFactorVersioning:
    """因子版本管理测试。"""

    def test_registry_init(self):
        from data.factor_versioning import FactorRegistry
        import tempfile, os
        tmp = tempfile.mktemp(suffix='.duckdb')
        try:
            registry = FactorRegistry(db_path=tmp)
            s = registry.summary()
            assert 'Factor Versioning DB' in s
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def test_register_and_list(self):
        from data.factor_versioning import FactorRegistry
        import tempfile, os
        tmp = tempfile.mktemp(suffix='.duckdb')
        try:
            registry = FactorRegistry(db_path=tmp)
            registry.register_factor('test_factor', '1.0', formula='close_pct_change_1')
            registry.register_factor('test_factor', '2.0', formula='close_pct_change_2')
            factors = registry.list_factors()
            assert len(factors) == 2
            info = registry.get_factor_info('test_factor', '1.0')
            assert info['version'] == '1.0'
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
