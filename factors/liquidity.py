"""
流动性因子 (3个)
============================================================
公式:
  turnover_rate : vol / 滚动 20 日均 vol  (标准化换手率替代)
  volume_ratio  : vol / 滚动 5 日均 vol      (量比)
  amount_change : amount 的 5 日变化率
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class TurnoverRate(Factor):
    name = "turnover_rate"
    description = "标准化换手率 (vol / 20日均vol)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        return df.groupby("ts_code")["vol"].transform(
            lambda s: s / s.rolling(20).mean()
        )


@register_factor
class VolumeRatio(Factor):
    name = "volume_ratio"
    description = "量比 (vol / 5日均vol)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        return df.groupby("ts_code")["vol"].transform(
            lambda s: s / s.rolling(5).mean()
        )


@register_factor
class AmountChange(Factor):
    name = "amount_change"
    description = "成交额 5 日变化率"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        return df.groupby("ts_code")["amount"].transform(
            lambda s: s.pct_change(5)
        )
