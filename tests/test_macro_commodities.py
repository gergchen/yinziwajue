# -*- coding: utf-8 -*-
"""
大宗商品宏观因子模块 - 单元测试
============================================================
TDD: 先写测试，再写实现。
下载测试使用 mock 避免网络调用；因子计算测试用合成数据。
"""
import pytest
import pandas as pd
import numpy as np
from pathlib import Path
from unittest.mock import patch, MagicMock
import importlib


# ============================================================
# Fixtures
# ============================================================

@pytest.fixture
def sample_commodity_df():
    """模拟单品种期货日线数据 (120 天) — 缓存格式 (英文列名)"""
    dates = pd.bdate_range("2025-01-01", periods=120)
    np.random.seed(42)
    base_price = 100.0
    returns = np.random.normal(0.001, 0.02, 120)
    prices = base_price * np.cumprod(1 + returns)
    return pd.DataFrame({
        "date": dates,
        "open": prices * (1 + np.random.uniform(-0.01, 0.01, 120)),
        "high": prices * (1 + np.abs(np.random.normal(0, 0.015, 120))),
        "low": prices * (1 - np.abs(np.random.normal(0, 0.015, 120))),
        "close": prices,
        "volume": np.random.randint(10000, 100000, 120),
        "position": np.random.randint(100000, 500000, 120),
    })


@pytest.fixture
def sample_eia_df():
    """模拟 EIA 原油库存周度数据 — 缓存格式 (英文列名)"""
    dates = pd.date_range("2025-01-01", periods=20, freq="W-WED")
    np.random.seed(42)
    return pd.DataFrame({
        "date": dates,
        "actual": np.random.uniform(-500, 500, 20).round(1),
        "forecast": np.random.uniform(-200, 200, 20).round(1),
        "previous": np.random.uniform(-500, 500, 20).round(1),
    })


@pytest.fixture
def sample_bdi_df():
    """模拟 BDI 指数日线数据 (120 天) — 缓存格式 (英文列名)"""
    dates = pd.bdate_range("2025-01-01", periods=120)
    np.random.seed(42)
    base = 1500
    values = base + np.cumsum(np.random.normal(0, 30, 120))
    return pd.DataFrame({
        "date": dates,
        "value": values.astype(int),
    })


@pytest.fixture
def sample_cn_index_df():
    """模拟中国大宗商品/能源指数日线数据 — 缓存格式 (英文列名)"""
    dates = pd.bdate_range("2025-01-01", periods=120)
    np.random.seed(42)
    base = 1000
    values = base + np.cumsum(np.random.normal(0, 5, 120))
    return pd.DataFrame({
        "date": dates,
        "value": values.round(0),
    })


@pytest.fixture
def sample_astock_df():
    """模拟 A 股日线数据 (2 只股票, 120 天)"""
    dates = pd.bdate_range("2025-01-01", periods=120)
    rows = []
    for code in ["600000.SH", "000001.SZ"]:
        np.random.seed(hash(code) % 2**31)
        base = 10.0
        returns = np.random.normal(0.001, 0.02, 120)
        prices = base * np.cumprod(1 + returns)
        for i, d in enumerate(dates):
            rows.append({
                "ts_code": code,
                "trade_date": d,
                "open": prices[i] * 0.99,
                "high": prices[i] * 1.02,
                "low": prices[i] * 0.98,
                "close": prices[i],
                "vol": 100000 + i * 100,
                "amount": 1000000 + i * 1000,
                "returns": returns[i],
            })
    return pd.DataFrame(rows)


@pytest.fixture
def mock_cache_dir(tmp_path, sample_commodity_df, sample_eia_df, sample_bdi_df, sample_cn_index_df):
    """创建包含模拟数据的缓存目录"""
    cache = tmp_path / "cache"
    cache.mkdir()

    # 外盘期货
    for symbol in ["wti", "natgas", "gold", "silver", "copper"]:
        df = sample_commodity_df.copy()
        np.random.seed(hash(symbol) % 2**31)
        base = 100.0 + hash(symbol) % 100
        returns = np.random.normal(0.001, 0.02, 120)
        df["close"] = base * np.cumprod(1 + returns)
        df.to_parquet(cache / f"macro_{symbol}.parquet", index=False)

    # EIA
    sample_eia_df.to_parquet(cache / "macro_eia_crude.parquet", index=False)

    # BDI
    sample_bdi_df.to_parquet(cache / "macro_bdi.parquet", index=False)

    # 中国指数
    for idx_name in ["cn_commodity", "cn_energy"]:
        sample_cn_index_df.to_parquet(cache / f"macro_{idx_name}.parquet", index=False)

    return cache


# ============================================================
# Test: 模块导入
# ============================================================

class TestModuleImport:
    """测试模块可以正常导入"""

    def test_download_module_exists(self):
        """data.download_macro 模块必须存在"""
        mod = importlib.import_module("data.download_macro")
        assert hasattr(mod, "download_all_macro")
        assert hasattr(mod, "download_foreign_futures")
        assert hasattr(mod, "download_eia_inventory")
        assert hasattr(mod, "download_bdi")
        assert hasattr(mod, "download_cn_indices")

    def test_factor_module_exists(self):
        """factors.macro_commodities 模块必须存在"""
        mod = importlib.import_module("factors.macro_commodities")
        assert hasattr(mod, "compute_macro_factors")
        assert hasattr(mod, "compute_commodity_momentum")
        assert hasattr(mod, "compute_commodity_volatility")
        assert hasattr(mod, "compute_eia_surprise")
        assert hasattr(mod, "compute_bdi_factors")
        assert hasattr(mod, "compute_cn_index_factors")
        assert hasattr(mod, "compute_cross_signals")


# ============================================================
# Test: 价格动量因子
# ============================================================

class TestCommodityMomentum:
    """测试商品价格动量因子计算"""

    def test_compute_commodity_momentum(self, sample_commodity_df):
        """计算 5/20/60 日动量"""
        from factors.macro_commodities import compute_commodity_momentum
        result = compute_commodity_momentum(sample_commodity_df, "wti")
        assert "wti_mom_5" in result.columns
        assert "wti_mom_20" in result.columns
        assert "wti_mom_60" in result.columns

    def test_momentum_values_are_pct_change(self, sample_commodity_df):
        """动量值 = close.pct_change(n)"""
        from factors.macro_commodities import compute_commodity_momentum
        result = compute_commodity_momentum(sample_commodity_df, "wti")
        expected_5 = sample_commodity_df["close"].pct_change(5)
        pd.testing.assert_series_equal(
            result["wti_mom_5"], expected_5, check_names=False
        )

    def test_momentum_has_correct_length(self, sample_commodity_df):
        """动量因子长度 = 原始数据长度"""
        from factors.macro_commodities import compute_commodity_momentum
        result = compute_commodity_momentum(sample_commodity_df, "test")
        assert len(result) == len(sample_commodity_df)


# ============================================================
# Test: 波动率因子
# ============================================================

class TestCommodityVolatility:
    """测试商品波动率因子"""

    def test_compute_volatility(self, sample_commodity_df):
        """计算 20 日波动率"""
        from factors.macro_commodities import compute_commodity_volatility
        result = compute_commodity_volatility(sample_commodity_df, "wti")
        assert "wti_vol_20" in result.columns

    def test_volatility_is_positive(self, sample_commodity_df):
        """波动率应 >= 0"""
        from factors.macro_commodities import compute_commodity_volatility
        result = compute_commodity_volatility(sample_commodity_df, "wti")
        valid = result["wti_vol_20"].dropna()
        assert (valid >= 0).all()


# ============================================================
# Test: EIA 库存意外因子
# ============================================================

class TestEIASurprise:
    """测试 EIA 库存意外因子"""

    def test_compute_eia_surprise(self, sample_eia_df):
        """EIA 意外 = (actual - forecast) / abs(forecast)"""
        from factors.macro_commodities import compute_eia_surprise
        result = compute_eia_surprise(sample_eia_df)
        assert "eia_surprise" in result.columns
        assert "date" in result.columns

    def test_surprise_calculation_accuracy(self, sample_eia_df):
        """验证计算精度"""
        from factors.macro_commodities import compute_eia_surprise
        result = compute_eia_surprise(sample_eia_df)
        row = sample_eia_df.iloc[0]
        if pd.notna(row["forecast"]) and row["forecast"] != 0:
            expected = (row["actual"] - row["forecast"]) / abs(row["forecast"])
            assert abs(result.iloc[0]["eia_surprise"] - expected) < 1e-6

    def test_surprise_handles_zero_forecast(self):
        """预测值为 0 时不应报错"""
        from factors.macro_commodities import compute_eia_surprise
        df = pd.DataFrame({
            "date": [pd.Timestamp("2025-01-01")],
            "actual": [100.0],
            "forecast": [0.0],
            "previous": [50.0],
        })
        result = compute_eia_surprise(df)
        assert pd.isna(result.iloc[0]["eia_surprise"]) or np.isfinite(result.iloc[0]["eia_surprise"])


# ============================================================
# Test: BDI 航运因子
# ============================================================

class TestBDIFactor:
    """测试 BDI 航运因子"""

    def test_compute_bdi_factors(self, sample_bdi_df):
        """计算 BDI 20/60 日动量"""
        from factors.macro_commodities import compute_bdi_factors
        result = compute_bdi_factors(sample_bdi_df)
        assert "bdi_mom_20" in result.columns
        assert "bdi_mom_60" in result.columns

    def test_bdi_momentum_direction(self, sample_bdi_df):
        """BDI 上涨时动量为正"""
        from factors.macro_commodities import compute_bdi_factors
        df = sample_bdi_df.copy()
        df["value"] = range(1000, 1000 + len(df))
        result = compute_bdi_factors(df)
        valid = result["bdi_mom_20"].dropna()
        assert (valid > 0).all()


# ============================================================
# Test: 中国商品指数因子
# ============================================================

class TestCNIndexFactor:
    """测试中国商品/能源指数因子"""

    def test_compute_cn_factors(self, sample_cn_index_df):
        """计算中国商品指数 20/60 日动量"""
        from factors.macro_commodities import compute_cn_index_factors
        result = compute_cn_index_factors(sample_cn_index_df, "cn_commodity")
        assert "cn_commodity_mom_20" in result.columns
        assert "cn_commodity_mom_60" in result.columns

    def test_energy_index_factors(self, sample_cn_index_df):
        """能源指数因子"""
        from factors.macro_commodities import compute_cn_index_factors
        result = compute_cn_index_factors(sample_cn_index_df, "cn_energy")
        assert "cn_energy_mom_20" in result.columns


# ============================================================
# Test: 跨品种信号
# ============================================================

class TestCrossCommodity:
    """测试跨品种信号"""

    def test_gold_copper_ratio(self, sample_commodity_df):
        """金铜比 = gold_mom_20 / copper_mom_20"""
        from factors.macro_commodities import compute_cross_signals
        gold_df = sample_commodity_df.copy()
        copper_df = sample_commodity_df.copy()
        copper_df["close"] = copper_df["close"].iloc[::-1].values
        result = compute_cross_signals(gold_df, copper_df)
        assert "gold_copper_ratio" in result.columns


# ============================================================
# Test: 主集成函数
# ============================================================

class TestMacroIntegration:
    """测试宏观因子集成到 A 股 DataFrame"""

    def test_compute_macro_factors_returns_dataframe(self, sample_astock_df, mock_cache_dir):
        """主函数返回 DataFrame"""
        from factors.macro_commodities import compute_macro_factors
        result = compute_macro_factors(sample_astock_df, data_dir=mock_cache_dir)
        assert isinstance(result, pd.DataFrame)

    def test_macro_factors_merged_by_date(self, sample_astock_df, mock_cache_dir):
        """宏观因子按 trade_date 合并，新增列数 > 0"""
        from factors.macro_commodities import compute_macro_factors
        result = compute_macro_factors(sample_astock_df, data_dir=mock_cache_dir)
        original_cols = set(sample_astock_df.columns)
        new_cols = set(result.columns) - original_cols
        assert len(new_cols) > 0, f"没有新增列，当前列: {result.columns.tolist()}"

    def test_no_future_leakage(self, sample_astock_df, mock_cache_dir):
        """滚动因子不泄露未来数据：前几行应为 NaN (EIA 等事件型因子除外)"""
        from factors.macro_commodities import compute_macro_factors
        result = compute_macro_factors(sample_astock_df, data_dir=mock_cache_dir)
        # 只检查滚动计算的因子（动量/波动率），不检查事件型因子（EIA surprise）
        rolling_factor_suffixes = ["_mom_5", "_mom_20", "_mom_60", "_vol_20"]
        macro_cols = [
            c for c in result.columns
            if c not in sample_astock_df.columns
            and any(c.endswith(s) for s in rolling_factor_suffixes)
        ]
        for col in macro_cols:
            first_valid = result[col].first_valid_index()
            if first_valid is not None:
                assert first_valid >= 5, f"{col} 在第 {first_valid} 行就有值，可能泄露未来数据"

    def test_expected_factor_count(self, sample_astock_df, mock_cache_dir):
        """应有约 28 个宏观因子"""
        from factors.macro_commodities import compute_macro_factors
        result = compute_macro_factors(sample_astock_df, data_dir=mock_cache_dir)
        original_cols = set(sample_astock_df.columns)
        new_cols = set(result.columns) - original_cols
        assert len(new_cols) >= 20, f"因子数不足: {len(new_cols)}, 新列: {sorted(new_cols)}"
