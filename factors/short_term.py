"""
短线因子 (10个)
============================================================
核心思想: 捕捉 1-5 个交易日的短期价格异象。
A股短线最有效的信号来源:
  - 短期反转 (跌多了反弹, 涨多了回调)
  - 隔夜跳空 (机构vs散户的资金流向)
  - 日内动量 (开盘到收盘的趋势延续)
  - 量价异常 (放量/缩量的短期含义)
  - 价格形态 (收盘位置、波幅压缩)

因子列表:
  rev_1           : 1日反转 (昨日收益取反)
  rev_3           : 3日反转 (3日累计收益取反)
  rev_5           : 5日反转 (5日累计收益取反)
  overnight_ret   : 隔夜收益 (今开/昨收 - 1)
  intraday_mom    : 日内动量 (今收/今开 - 1)
  rsi_6           : 6日RSI (快速超买超卖)
  volume_shock    : 成交量冲击 (今日量/5日均量)
  close_position  : 收盘位置 (今收在日内的相对位置)
  range_compress  : 波幅压缩 (5日ATR / 20日ATR)
  amihud_5        : 5日Amihud非流动性 (|ret|/amount)
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class Rev1(Factor):
    name = "rev_1"
    description = "1日反转 (昨日收益取反, 跌多=看涨)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        ret = df.groupby("ts_code")["close"].transform(lambda s: s.pct_change(1))
        return -ret  # 反转: 跌得越多, 因子值越高


@register_factor
class Rev3(Factor):
    name = "rev_3"
    description = "3日反转 (3日累计收益取反)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        ret = df.groupby("ts_code")["close"].transform(lambda s: s.pct_change(3))
        return -ret


@register_factor
class Rev5(Factor):
    name = "rev_5"
    description = "5日反转 (5日累计收益取反)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        ret = df.groupby("ts_code")["close"].transform(lambda s: s.pct_change(5))
        return -ret


@register_factor
class OvernightReturn(Factor):
    name = "overnight_ret"
    description = "隔夜收益 (今开/昨收 - 1, 捕捉隔夜信息)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _overnight(group: pd.DataFrame) -> pd.Series:
            prev_close = group["close"].shift(1)
            return (group["open"] - prev_close) / prev_close
        return df.groupby("ts_code", group_keys=False).apply(_overnight)


@register_factor
class IntradayMom(Factor):
    name = "intraday_mom"
    description = "日内动量 (今收/今开 - 1, 日内趋势延续)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        return (df["close"] - df["open"]) / df["open"]


@register_factor
class RSI6(Factor):
    name = "rsi_6"
    description = "6日RSI (快速超买超卖信号)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _rsi(group: pd.Series) -> pd.Series:
            delta = group.diff()
            gain = delta.clip(lower=0)
            loss = (-delta).clip(lower=0)
            avg_gain = gain.rolling(6, min_periods=6).mean()
            avg_loss = loss.rolling(6, min_periods=6).mean()
            rs = avg_gain / avg_loss.replace(0, np.nan)
            rsi = 100 - 100 / (1 + rs)
            return (50 - rsi) / 50
        return df.groupby("ts_code")["close"].transform(_rsi)


@register_factor
class VolumeShock(Factor):
    name = "volume_shock"
    description = "成交量冲击 (今日量/5日均量, 异常放量信号)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        return df.groupby("ts_code")["vol"].transform(
            lambda s: s / s.rolling(5, min_periods=3).mean()
        )


@register_factor
class ClosePosition(Factor):
    name = "close_position"
    description = "收盘位置 (今收在日内高低范围中的位置, 0=最低, 1=最高)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        hl_range = df["high"] - df["low"]
        hl_range = hl_range.replace(0, np.nan)
        return (df["close"] - df["low"]) / hl_range


@register_factor
class RangeCompress(Factor):
    name = "range_compress"
    description = "波幅压缩 (5日ATR/20日ATR, <1表示波幅收缩)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _compress(group: pd.DataFrame) -> pd.Series:
            high, low, close = group["high"], group["low"], group["close"]
            prev_close = close.shift(1)
            tr = pd.concat([
                high - low,
                (high - prev_close).abs(),
                (low - prev_close).abs(),
            ], axis=1).max(axis=1)
            atr5 = tr.rolling(5, min_periods=3).mean()
            atr20 = tr.rolling(20, min_periods=10).mean()
            return atr5 / atr20.replace(0, np.nan)
        return df.groupby("ts_code", group_keys=False).apply(_compress)


@register_factor
class Amihud5(Factor):
    name = "amihud_5"
    description = "5日Amihud非流动性 (|ret|/amount, 流动性冲击度量)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _amihud(group: pd.DataFrame) -> pd.Series:
            abs_ret = group["returns"].abs()
            amt = group["amount"].replace(0, np.nan)
            daily = abs_ret / amt * 1e8
            return daily.rolling(5, min_periods=3).mean()
        return df.groupby("ts_code", group_keys=False).apply(_amihud)
