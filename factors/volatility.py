"""
波动率因子 (3个)
============================================================
公式:
  volatility_20 : 20 日日收益率标准差
  volatility_60 : 60 日日收益率标准差
  ATR_20       : 20 日平均真实波幅 / 收盘价
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class Volatility20(Factor):
    name = "volatility_20"
    description = "20 日波动率 (日收益率标准差)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        returns = df.groupby("ts_code")["returns"]
        return returns.transform(lambda s: s.rolling(20).std())


@register_factor
class Volatility60(Factor):
    name = "volatility_60"
    description = "60 日波动率 (日收益率标准差)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        returns = df.groupby("ts_code")["returns"]
        return returns.transform(lambda s: s.rolling(60).std())


@register_factor
class ATR20(Factor):
    name = "ATR_20"
    description = "20 日平均真实波幅 (归一化)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _atr(group: pd.DataFrame) -> pd.Series:
            high, low, close = group["high"], group["low"], group["close"]
            prev_close = close.shift(1)
            tr = pd.concat([
                high - low,
                (high - prev_close).abs(),
                (low - prev_close).abs(),
            ], axis=1).max(axis=1)
            return tr.rolling(20).mean() / close

        return df.groupby("ts_code", group_keys=False).apply(_atr)
