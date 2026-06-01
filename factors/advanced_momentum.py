"""
高级动量因子 (4个)
============================================================
核心思想: 在简单动量基础上加入更多维度:
  - 动量的加速度 (二阶导数)
  - 成交量确认的动量 (放量确认)
  - 相对强度 (vs 市场平均)
  - 动量质量 (动量的平滑度)

因子列表:
  momentum_acceleration  : 动量加速度 (动量的变化率)
  volume_confirmed_mom   : 成交量确认的动量
  relative_strength_60   : 60日相对强度 (vs 截面均值)
  momentum_quality       : 动量质量 (动量/动量波动)
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class MomentumAcceleration(Factor):
    name = "momentum_acceleration"
    description = "动量加速度 (动量的变化率, 捕捉加速上涨)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _accel(group: pd.Series) -> pd.Series:
            mom_20 = group.pct_change(20)
            mom_20_prev = mom_20.shift(10)
            # 加速度 = 当前动量 - 10天前的动量
            return mom_20 - mom_20_prev
        return df.groupby("ts_code")["close"].transform(_accel)


@register_factor
class VolumeConfirmedMom(Factor):
    name = "volume_confirmed_mom"
    description = "成交量确认的动量 (放量时动量信号更强)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _vcm(group: pd.DataFrame) -> pd.Series:
            mom = group["close"].pct_change(20)
            vol_ratio = group["vol"] / group["vol"].rolling(20).mean()
            # 成交量放大确认: 只有放量时动量才有效
            confirmation = vol_ratio.clip(0.5, 2.0)
            return mom * confirmation
        return df.groupby("ts_code", group_keys=False).apply(_vcm)


@register_factor
class RelativeStrength60(Factor):
    name = "relative_strength_60"
    description = "60日相对强度 (个股收益 vs 全市场均值)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        # 先计算个股60日动量
        stock_mom = df.groupby("ts_code")["close"].transform(lambda s: s.pct_change(60))
        # 再计算每个截面日期的全市场均值
        market_mom = df.groupby("trade_date")[stock_mom.name if hasattr(stock_mom, 'name') and stock_mom.name else "close"].transform("mean") if "close" in df.columns else pd.Series(0, index=df.index)
        # 用实际方法: 按日期分组计算均值
        date_mean = stock_mom.groupby(df["trade_date"]).transform("mean")
        # 相对强度 = 个股 - 市场
        return stock_mom - date_mean


@register_factor
class MomentumQuality(Factor):
    name = "momentum_quality"
    description = "动量质量 (动量/动量波动, 越平滑越可靠)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _quality(group: pd.Series) -> pd.Series:
            # 每日收益率的滚动20日动量
            daily_mom = group.pct_change()
            # 20日累计动量
            cum_mom = group.pct_change(20)
            # 动量的波动 (用日收益的波动代理)
            mom_vol = daily_mom.rolling(20, min_periods=10).std()
            # 质量 = 累计动量 / 动量波动 (类似Sharpe)
            return cum_mom / mom_vol.replace(0, np.nan)
        return df.groupby("ts_code")["close"].transform(_quality)
