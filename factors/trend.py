"""
趋势类因子 (3个)
============================================================
公式:
  ma_gap_20_60    : (MA20 - MA60) / MA60       均线乖离率
  price_above_ma60: close / MA60 - 1            价格偏离度
  trend_strength  : 60 日线性回归斜率 / 标准误  趋势强度
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class MaGap20_60(Factor):
    name = "ma_gap_20_60"
    description = "20日与60日均线乖离率"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _gap(group: pd.Series) -> pd.Series:
            ma20 = group.rolling(20).mean()
            ma60 = group.rolling(60).mean()
            return (ma20 - ma60) / ma60
        return df.groupby("ts_code")["close"].transform(_gap)


@register_factor
class PriceAboveMA60(Factor):
    name = "price_above_ma60"
    description = "价格偏离60日均线程度"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _above(group: pd.Series) -> pd.Series:
            ma60 = group.rolling(60).mean()
            return group / ma60 - 1
        return df.groupby("ts_code")["close"].transform(_above)


@register_factor
class TrendStrength(Factor):
    name = "trend_strength"
    description = "趋势强度 (60日回归斜率 / 标准误，使用 numpy 实现)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _strength(group: pd.Series) -> pd.Series:
            result = pd.Series(np.nan, index=group.index)
            x = np.arange(60, dtype=float)
            x_mean = x.mean()
            x_demeaned = x - x_mean
            ss_xx = (x_demeaned ** 2).sum()

            for i in range(60, len(group) + 1):
                y = group.iloc[i - 60:i].values
                if np.any(np.isnan(y)):
                    continue
                y_mean = y.mean()
                # OLS slope: sum((x-x_mean)*(y-y_mean)) / sum((x-x_mean)^2)
                slope = (x_demeaned * (y - y_mean)).sum() / ss_xx
                # 残差标准误 se = sqrt(SSE / (n-2)) / sqrt(SS_xx)
                y_pred = slope * x + (y_mean - slope * x_mean)
                sse = ((y - y_pred) ** 2).sum()
                se = np.sqrt(sse / (len(x) - 2)) / np.sqrt(ss_xx) if sse > 0 else 0
                result.iloc[i - 1] = slope / se if se != 0 else np.nan
            return result

        return df.groupby("ts_code")["close"].transform(_strength)
