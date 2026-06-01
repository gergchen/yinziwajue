"""
效率类因子 (3个) + 补充因子 (5个)
============================================================
V1 共 20 个因子，此处实现后 8 个。

效率类 (3):
  efficiency_ratio : |close - shift(close, N)| / sum(|returns|, N)  效率系数
  up_efficiency    : sum(pos_returns, N) / sum(|returns|, N)       上涨效率
  down_efficiency  : sum(neg_returns, N) / sum(|returns|, N)       下跌效率

补充类 (5):
  high_low_ratio   : 20 日 (high - low) / close 均值             振幅比
  return_skew_20   : 20 日收益率偏度                               收益偏度
  price_reversal_5 : 短期反转 (5日动量反号)                        反转信号
  volume_trend     : vol MA5 / vol MA20                            量能趋势
  ma_gap_5_20      : (MA5 - MA20) / MA20                           短期乖离率
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor

# ============================================================
#  效率类 (3)
# ============================================================

@register_factor
class EfficiencyRatio(Factor):
    name = "efficiency_ratio"
    description = "效率系数 (20日净变动 / 总波动)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _er(group: pd.DataFrame) -> pd.Series:
            close = group["close"]
            returns = group["returns"]
            net_change = (close - close.shift(20)).abs()
            total_vol = returns.abs().rolling(20).sum()
            return net_change / total_vol
        return df.groupby("ts_code", group_keys=False).apply(_er)


@register_factor
class UpEfficiency(Factor):
    name = "up_efficiency"
    description = "上涨效率 (20日正收益占比)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _up(group: pd.DataFrame) -> pd.Series:
            pos = group["returns"].clip(lower=0)
            total_abs = group["returns"].abs().rolling(20).sum()
            return pos.rolling(20).sum() / total_abs
        return df.groupby("ts_code", group_keys=False).apply(_up)


@register_factor
class DownEfficiency(Factor):
    name = "down_efficiency"
    description = "下跌效率 (20日负收益占比)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _down(group: pd.DataFrame) -> pd.Series:
            neg = group["returns"].clip(upper=0).abs()
            total_abs = group["returns"].abs().rolling(20).sum()
            return neg.rolling(20).sum() / total_abs
        return df.groupby("ts_code", group_keys=False).apply(_down)


# ============================================================
#  补充因子 (5) — 使 V1 达到 20 个
# ============================================================

@register_factor
class HighLowRatio(Factor):
    name = "high_low_ratio"
    description = "20日平均振幅比 (high-low)/close"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _hl(group: pd.DataFrame) -> pd.Series:
            hl = (group["high"] - group["low"]) / group["close"]
            return hl.rolling(20).mean()
        return df.groupby("ts_code", group_keys=False).apply(_hl)


@register_factor
class ReturnSkew20(Factor):
    name = "return_skew_20"
    description = "20日收益率偏度"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _skew(group: pd.Series) -> pd.Series:
            return group.rolling(20).apply(
                lambda x: x.skew() if len(x) >= 20 and x.nunique() > 1 else np.nan,
                raw=False,
            )
        return df.groupby("ts_code")["returns"].transform(_skew)


@register_factor
class PriceReversal5(Factor):
    name = "price_reversal_5"
    description = "5日短期反转因子 (负的5日收益)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        # 短期反转：过去 5 日涨幅越大则因子值越低
        ret5 = df.groupby("ts_code")["close"].transform(lambda s: s.pct_change(5))
        return -ret5


@register_factor
class VolumeTrend(Factor):
    name = "volume_trend"
    description = "量能趋势 (vol MA5 / vol MA20)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _vt(group: pd.Series) -> pd.Series:
            ma5 = group.rolling(5).mean()
            ma20 = group.rolling(20).mean()
            return ma5 / ma20
        return df.groupby("ts_code")["vol"].transform(_vt)


@register_factor
class MaGap5_20(Factor):
    name = "ma_gap_5_20"
    description = "短期均线乖离率 (MA5-MA20)/MA20"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _gap(group: pd.Series) -> pd.Series:
            ma5 = group.rolling(5).mean()
            ma20 = group.rolling(20).mean()
            return (ma5 - ma20) / ma20
        return df.groupby("ts_code")["close"].transform(_gap)
