"""data/download.py 覆盖测试"""
import numpy as np
import pandas as pd
import pytest


class TestValidateData:
    def test_detects_zero_close(self):
        from data.download import _validate_data
        df = pd.DataFrame({
            "ts_code": ["A", "B"],
            "trade_date": pd.to_datetime(["2026-01-01", "2026-01-01"]),
            "close": [10.0, 0.0],
            "vol": [1000, 500],
        })
        result = _validate_data(df)
        assert len(result) == 2

    def test_detects_zero_volume(self):
        from data.download import _validate_data
        df = pd.DataFrame({
            "ts_code": ["A"],
            "trade_date": pd.to_datetime(["2026-01-01"]),
            "close": [10.0],
            "vol": [0],
        })
        result = _validate_data(df)
        assert len(result) == 1

    def test_detects_extreme_returns(self):
        from data.download import _validate_data
        df = pd.DataFrame({
            "ts_code": ["A"] * 3,
            "trade_date": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"]),
            "close": [10.0, 15.0, 10.0],
            "vol": [1000] * 3,
            "returns": [float("nan"), 0.5, -0.333],
        })
        result = _validate_data(df)
        assert len(result) == 3

    def test_clean_data_no_issues(self):
        from data.download import _validate_data
        df = pd.DataFrame({
            "ts_code": ["A"] * 5,
            "trade_date": pd.to_datetime(["2026-01-0" + str(i+1) for i in range(5)]),
            "close": [10.0, 10.1, 10.2, 10.3, 10.4],
            "vol": [1000] * 5,
            "returns": [float("nan"), 0.01, 0.01, 0.01, 0.01],
        })
        result = _validate_data(df)
        assert len(result) == 5

    def test_empty_dataframe_no_crash(self):
        from data.download import _validate_data
        df = pd.DataFrame(columns=["ts_code", "trade_date", "close", "vol"])
        result = _validate_data(df)
        assert len(result) == 0

    def test_single_row(self):
        from data.download import _validate_data
        df = pd.DataFrame({
            "ts_code": ["A"],
            "trade_date": pd.to_datetime(["2026-01-01"]),
            "close": [10.0],
            "vol": [1000],
        })
        result = _validate_data(df)
        assert len(result) == 1


class TestComputeReturns:
    def test_basic_returns(self):
        from data.download import _compute_returns
        df = pd.DataFrame({
            "ts_code": ["A", "A", "A"],
            "trade_date": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"]),
            "close": [10.0, 11.0, 10.5],
            "amount": [10000, 11000, 10500],
            "vol": [1000, 1000, 1000],
        })
        result = _compute_returns(df)
        assert "returns" in result.columns
        assert "vwap" in result.columns
        assert result["returns"].iloc[1] == pytest.approx(0.1)

    def test_multi_stock(self):
        from data.download import _compute_returns
        df = pd.DataFrame({
            "ts_code": ["A", "A", "B", "B"],
            "trade_date": pd.to_datetime(["2026-01-01", "2026-01-02"] * 2),
            "close": [10.0, 11.0, 20.0, 22.0],
            "amount": [10000, 11000, 20000, 22000],
            "vol": [1000, 1000, 1000, 1000],
        })
        result = _compute_returns(df)
        assert "returns" in result.columns
        # A: 10% return, B: 10% return
        a_ret = result[result["ts_code"] == "A"]["returns"].iloc[1]
        b_ret = result[result["ts_code"] == "B"]["returns"].iloc[1]
        assert a_ret == pytest.approx(0.1)
        assert b_ret == pytest.approx(0.1)
