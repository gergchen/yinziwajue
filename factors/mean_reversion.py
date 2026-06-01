"""
均值回归因子 (4个)
============================================================
核心思想: 价格偏离均线后倾向于回归。
在震荡市和熊市中，均值回归因子通常优于动量因子。

因子列表:
  rsi_14            : 14日RSI (相对强弱指数)
  bollinger_pos     : 布林带位置 (价格在布林带中的位置, 0~1)
  dist_52w_high     : 距离52周最高价的距离
  mean_reversion_20 : 20日均值回归 (偏离MA20的反向信号)
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class RSI14(Factor):
    name = "rsi_14"
    description = "14日RSI (相对强弱指数), 用于捕捉超买超卖"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _rsi(group: pd.Series) -> pd.Series:
            delta = group.diff()
            gain = delta.clip(lower=0)
            loss = (-delta).clip(lower=0)
            avg_gain = gain.rolling(14, min_periods=14).mean()
            avg_loss = loss.rolling(14, min_periods=14).mean()
            rs = avg_gain / avg_loss.replace(0, np.nan)
            rsi = 100 - 100 / (1 + rs)
            # 转换为因子: RSI偏低 -> 因子值高 (均值回归逻辑)
            return (50 - rsi) / 50  # 正值 = 超卖 -> 看涨
        return df.groupby("ts_code")["close"].transform(_rsi)


@register_factor
class BollingerPos(Factor):
    name = "bollinger_pos"
    description = "布林带位置因子 (价格在布林带中的相对位置)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _bollinger(group: pd.Series) -> pd.Series:
            ma = group.rolling(20).mean()
            std = group.rolling(20).std()
            upper = ma + 2 * std
            lower = ma - 2 * std
            # 位置 = (price - lower) / (upper - lower)
            band_width = upper - lower
            pos = (group - lower) / band_width.replace(0, np.nan)
            # 均值回归: 位置越低 -> 因子值越高
            return 1 - pos  # 反转: 接近下轨 -> 正值(看涨)
        return df.groupby("ts_code")["close"].transform(_bollinger)


@register_factor
class Dist52wHigh(Factor):
    name = "dist_52w_high"
    description = "距离252日(约52周)最高价的距离"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _dist(group: pd.Series) -> pd.Series:
            rolling_high = group.rolling(252, min_periods=60).max()
            return (group - rolling_high) / rolling_high  # 负值, 越低离高点越远
        return df.groupby("ts_code")["close"].transform(_dist)


@register_factor
class MeanReversion20(Factor):
    name = "mean_reversion_20"
    description = "20日均值回归因子 (偏离MA20的反向信号)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _mr(group: pd.Series) -> pd.Series:
            ma20 = group.rolling(20).mean()
            deviation = (group - ma20) / ma20
            # 均值回归: 偏离越大, 回归信号越强 (取反)
            return -deviation
        return df.groupby("ts_code")["close"].transform(_mr)
