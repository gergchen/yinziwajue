"""
量价关系因子 (4个)
============================================================
核心思想: 成交量是价格的"燃料"。量价配合的股票趋势更可靠，
量价背离则预示反转。这是技术分析中最核心的维度之一。

因子列表:
  obv_trend           : OBV(能量潮)趋势 (20日OBV的线性回归斜率)
  volume_price_corr   : 20日量价相关性 (量增价涨为正)
  volume_weighted_mom : 成交量加权动量 (放量上涨得分更高)
  smart_money_flow    : 聪明资金流向 (大单占比代理: 高价量/低价量)
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class OBVTrend(Factor):
    name = "obv_trend"
    description = "OBV(能量潮)20日趋势方向"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _obv(group: pd.DataFrame) -> pd.Series:
            close = group["close"]
            vol = group["vol"]
            # OBV: 价涨加量, 价跌减量
            direction = np.sign(close.diff())
            obv = (direction * vol).cumsum()
            # OBV的20日线性回归斜率
            def _slope(x):
                if len(x) < 20 or np.any(np.isnan(x)):
                    return np.nan
                t = np.arange(len(x))
                slope = np.polyfit(t, x, 1)[0]
                return slope
            return obv.rolling(20, min_periods=15).apply(_slope, raw=True)
        return df.groupby("ts_code", group_keys=False).apply(_obv)


@register_factor
class VolumePriceCorr(Factor):
    name = "volume_price_corr"
    description = "20日量价相关性 (量增价涨=正相关, 量增价跌=负相关)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _corr(group: pd.DataFrame) -> pd.Series:
            return group["returns"].rolling(20, min_periods=10).corr(
                group["vol"].pct_change()
            )
        return df.groupby("ts_code", group_keys=False).apply(_corr)


@register_factor
class VolumeWeightedMom(Factor):
    name = "volume_weighted_mom"
    description = "成交量加权动量 (放量上涨得分更高)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _vwmom(group: pd.DataFrame) -> pd.Series:
            returns = group["returns"]
            vol = group["vol"]
            vol_ratio = vol / vol.rolling(20).mean()  # 成交量相对强度
            # 加权: 放量时的收益权重更大
            weighted_ret = returns * vol_ratio.clip(0.5, 3)
            return weighted_ret.rolling(20, min_periods=10).sum()
        return df.groupby("ts_code", group_keys=False).apply(_vwmom)


@register_factor
class SmartMoneyFlow(Factor):
    name = "smart_money_flow"
    description = "聪明资金流向代理 (高价日成交量占比 vs 低价日)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _smart(group: pd.DataFrame) -> pd.Series:
            close = group["close"]
            vol = group["vol"]
            # 日内涨跌方向
            daily_ret = group["returns"]
            # 高价日(涨)的成交量
            up_vol = vol.where(daily_ret > 0, 0).rolling(20, min_periods=10).sum()
            # 低价日(跌)的成交量
            down_vol = vol.where(daily_ret < 0, 0).rolling(20, min_periods=10).sum()
            total_vol = up_vol + down_vol
            # 聪明资金指标: 涨日成交量占比
            return up_vol / total_vol.replace(0, np.nan)
        return df.groupby("ts_code", group_keys=False).apply(_smart)
