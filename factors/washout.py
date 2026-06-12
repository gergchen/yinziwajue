"""
洗盘检测因子 v3 — 仅保留IC验证有效的因子
============================================================
验证结论 (2026-06-04, 全A股数据):

  因子                      IC    Q5收益/日    判定
  ─────────────────────────────────────────────────
  decline_fade             ≈0    +0.324%    ✅ 唯一有效
  price_silence/activity   −0.031 -0.036%   ❌ 反向/噪音
  accumulation_whisper     −0.046 -0.011%   ❌ 反向/噪音
  volume_drought           ≈0    +0.084%    ❌ 噪音
  ma_entanglement          ≈0    +0.057%    ❌ 噪音

v3 = decline_fade 单因子。不强行组合，不造无效指标。
washout_composite = decline_fade (别名)
============================================================
"""
import pandas as pd
import numpy as np

from .base import Factor, register_factor


@register_factor
class DeclineFade(Factor):
    """下跌衰减 — 近期下跌幅度 vs 中期下跌幅度，衰减越明显信号越强"""

    name = "decline_fade"
    description = "下跌衰减: 5日跌幅/20日跌幅取反 (Q5=+0.324%/日)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        close = df["close"]
        g = df["ts_code"]

        returns = close.groupby(g).pct_change()

        # 仅负收益（下跌日）
        neg_ret = returns.where(returns < 0, 0).abs()

        # 近期 vs 中期下跌均值
        neg_ma5 = neg_ret.groupby(g).transform(
            lambda x: x.rolling(5, min_periods=3).mean()
        )
        neg_ma20 = neg_ret.groupby(g).transform(
            lambda x: x.rolling(20, min_periods=10).mean()
        )

        # 衰减比: 近5日下跌 / 近20日下跌
        ratio = (neg_ma5 / neg_ma20.replace(0, np.nan)).clip(0, 1)
        fade = 1.0 - ratio  # 高值 = 下跌显著减弱

        # 平滑的"下跌区域"权重:
        ma20 = close.groupby(g).transform(lambda x: x.rolling(20).mean())
        pct_above = (close / ma20 - 1).clip(0, 0.03) / 0.03
        decline_weight = 1.0 - pct_above * 0.7
        decline_weight = decline_weight.clip(0, 1).fillna(0)

        return (fade * decline_weight).fillna(0)


@register_factor
class WashoutComposite(Factor):
    """洗盘综合评分 v3 = decline_fade (单因子，别名)"""

    name = "washout_composite"
    description = "洗盘综合v3 = decline_fade (唯一验证有效的洗盘因子)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        return DeclineFade().compute(df)
