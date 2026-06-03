"""
做T信号因子 (4个)
============================================================
核心思想: 识别日内高抛低吸的机会。
A股T+1制度下，做T需要持有底仓，当天买入的股票不能当天卖。

因子列表:
  intraday_range        : 日内振幅 (振幅大 → T机会多)
  gap_reversal          : 跳空反转 (跳空后回补 → T机会)
  close_position_extreme: 收盘极端 (收在日内高/低位 → 次日T信号)
  volume_reversal       : 量价反转 (放量+反转 → T信号)
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class IntradayRange(Factor):
    name = "intraday_range"
    description = "日内振幅 ((high-low)/close, 振幅越大T机会越多)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        hl_range = df["high"] - df["low"]
        return hl_range / df["close"].replace(0, np.nan)


@register_factor
class GapReversal(Factor):
    name = "gap_reversal"
    description = "跳空反转 (跳空后回补程度, 值越大T机会越好)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _gap(group: pd.DataFrame) -> pd.Series:
            open_price = group["open"]
            close = group["close"]
            high = group["high"]
            low = group["low"]
            prev_close = close.shift(1)
            
            # 跳空幅度
            gap = (open_price - prev_close) / prev_close
            
            # 回补程度 (开盘后价格向反方向移动的距离)
            # 向上跳空: 回补 = (open - low) / (open - prev_close)
            # 向下跳空: 回补 = (high - open) / (prev_close - open)
            reversal = np.where(
                gap > 0,
                (open_price - low) / (open_price - prev_close).replace(0, np.nan),
                np.where(
                    gap < 0,
                    (high - open_price) / (prev_close - open_price).replace(0, np.nan),
                    0
                )
            )
            return pd.Series(reversal, index=group.index).clip(0, 2)
        return df.groupby("ts_code", group_keys=False).apply(_gap)


@register_factor
class ClosePositionExtreme(Factor):
    name = "close_position_extreme"
    description = "收盘极端 (收在日内高/低位的程度, 越极端次日T机会越大)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        hl_range = df["high"] - df["low"]
        # 收盘在日内的相对位置 (0=最低, 1=最高)
        position = (df["close"] - df["low"]) / hl_range.replace(0, np.nan)
        # 极端程度: 越接近0或1越极端
        # 返回值: 正数=收在高位(可能低开), 负数=收在低位(可能高开)
        return position - 0.5


@register_factor
class VolumeReversal(Factor):
    name = "volume_reversal"
    description = "量价反转 (放量+价格反转 → T信号, 值越大信号越强)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _vol_reversal(group: pd.DataFrame) -> pd.Series:
            vol = group["vol"]
            close = group["close"]
            # 成交量相对于5日均量的倍数
            vol_ratio = vol / vol.rolling(5, min_periods=3).mean()
            # 价格反转程度 (相对于前一日)
            ret = close.pct_change()
            # 反转信号: 放量+反向运动
            # 前一日涨，今日放量跌 = 高位派发
            # 前一日跌，今日放量跌 = 恐慌性抛售后可能反弹
            prev_ret = ret.shift(1)
            reversal = np.where(
                (vol_ratio > 1.5) & (ret * prev_ret < 0),  # 放量+反向
                vol_ratio * abs(ret),
                0
            )
            return pd.Series(reversal, index=group.index)
        return df.groupby("ts_code", group_keys=False).apply(_vol_reversal)
