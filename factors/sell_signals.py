"""
卖出信号因子 (7个)
============================================================
核心思想: 识别何时应该卖出/减仓。
基于技术指标的卖出信号，而非简单的止盈止损阈值。

因子列表:
  rsi_overbought      : RSI超买 (RSI>70 → 卖出信号)
  bollinger_upper     : 布林带上轨触及 (价格触及上轨 → 卖出)
  volume_climax       : 量能高潮 (放量+上涨 → 派发信号)
  smart_money_outflow : 主力流出 (OBV背离 → 卖出)
  momentum_exhaustion : 动量衰竭 (动量加速度转负)
  atr_stop            : ATR止损位 (基于ATR的动态止损)
  turnover_spike      : 换手率飙升 (换手>2倍20日均值 → 卖出)
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class RSIOverbought(Factor):
    name = "rsi_overbought"
    description = "RSI超买 (RSI>70 → 卖出信号, 值越大信号越强)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _rsi(group: pd.Series) -> pd.Series:
            delta = group.diff()
            gain = delta.clip(lower=0)
            loss = (-delta).clip(lower=0)
            avg_gain = gain.rolling(14, min_periods=14).mean()
            avg_loss = loss.rolling(14, min_periods=14).mean()
            rs = avg_gain / avg_loss.replace(0, np.nan)
            rsi = 100 - 100 / (1 + rs)
            # 超买信号: RSI>70时返回正值，越大信号越强
            return (rsi - 70) / 30
        return df.groupby("ts_code")["close"].transform(_rsi)


@register_factor
class BollingerUpper(Factor):
    name = "bollinger_upper"
    description = "布林带上轨触及 (价格越接近上轨信号越强)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _bollinger(group: pd.DataFrame) -> pd.Series:
            close = group["close"]
            sma = close.rolling(20, min_periods=20).mean()
            std = close.rolling(20, min_periods=20).std()
            upper = sma + 2 * std
            band_width = upper - (sma - 2 * std)
            position = (close - (sma - 2 * std)) / band_width.replace(0, np.nan)
            return position.clip(0, 1.5)
        return df.groupby("ts_code", group_keys=False).apply(_bollinger)


@register_factor
class VolumeClimax(Factor):
    name = "volume_climax"
    description = "量能高潮 (放量+上涨 → 派发信号, 值越大信号越强)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _climax(group: pd.DataFrame) -> pd.Series:
            vol = group["vol"]
            close = group["close"]
            vol_ratio = vol / vol.rolling(20, min_periods=10).mean()
            ret = close.pct_change()
            signal = vol_ratio * ret.clip(lower=0)
            return signal
        return df.groupby("ts_code", group_keys=False).apply(_climax)


@register_factor
class SmartMoneyOutflow(Factor):
    name = "smart_money_outflow"
    description = "主力流出 (OBV背离: 价格涨但OBV跌 → 卖出信号)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _obv_divergence(group: pd.DataFrame) -> pd.Series:
            close = group["close"]
            vol = group["vol"]
            obv = (np.sign(close.diff()) * vol).cumsum()
            price_slope = close.rolling(20, min_periods=20).apply(
                lambda x: np.polyfit(range(len(x)), x, 1)[0] if len(x) >= 20 else 0
            )
            obv_slope = obv.rolling(20, min_periods=20).apply(
                lambda x: np.polyfit(range(len(x)), x, 1)[0] if len(x) >= 20 else 0
            )
            divergence = price_slope - obv_slope
            return divergence
        return df.groupby("ts_code", group_keys=False).apply(_obv_divergence)


@register_factor
class MomentumExhaustion(Factor):
    name = "momentum_exhaustion"
    description = "动量衰竭 (动量加速度转负 → 趋势即将反转)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _exhaustion(group: pd.Series) -> pd.Series:
            close = group
            mom_10 = close / close.shift(10) - 1
            mom_accel = mom_10.diff(5)
            signal = np.where((mom_10 > 0) & (mom_accel < 0), -mom_accel, 0)
            return pd.Series(signal, index=close.index)
        return df.groupby("ts_code")["close"].transform(_exhaustion)


@register_factor
class ATRStop(Factor):
    name = "atr_stop"
    description = "ATR止损位 (基于ATR的动态止损距离, 值=止损距离比例)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _atr_stop(group: pd.DataFrame) -> pd.Series:
            high, low, close = group["high"], group["low"], group["close"]
            prev_close = close.shift(1)
            tr = pd.concat([
                high - low,
                (high - prev_close).abs(),
                (low - prev_close).abs(),
            ], axis=1).max(axis=1)
            atr_14 = tr.rolling(14, min_periods=14).mean()
            stop_distance = atr_14 * 2
            return stop_distance / close
        return df.groupby("ts_code", group_keys=False).apply(_atr_stop)


@register_factor
class TurnoverSpike(Factor):
    name = "turnover_spike"
    description = "换手率飙升 (换手>2倍20日均值 → 派发信号)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _turnover(group: pd.DataFrame) -> pd.Series:
            vol = group["vol"]
            turnover_ratio = vol / vol.rolling(20, min_periods=10).mean()
            signal = np.where(turnover_ratio > 2, turnover_ratio - 2, 0)
            return pd.Series(signal, index=vol.index)
        return df.groupby("ts_code", group_keys=False).apply(_turnover)
