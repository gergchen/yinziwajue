"""
动量因子 (3个)
============================================================
公式:
  momentum_20  : close / shift(close, 20) - 1
  momentum_60  : close / shift(close, 60) - 1
  momentum_120 : close / shift(close, 120) - 1
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class Momentum20(Factor):
    name = "momentum_20"
    description = "20 日简单收益率动量"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        return df.groupby("ts_code")["close"].transform(lambda s: s.pct_change(20))


@register_factor
class Momentum60(Factor):
    name = "momentum_60"
    description = "60 日简单收益率动量"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        return df.groupby("ts_code")["close"].transform(lambda s: s.pct_change(60))


@register_factor
class Momentum120(Factor):
    name = "momentum_120"
    description = "120 日简单收益率动量"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        return df.groupby("ts_code")["close"].transform(lambda s: s.pct_change(120))
