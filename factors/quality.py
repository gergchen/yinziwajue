"""
质量/稳定性因子 (4个)
============================================================
核心思想: 高质量的股票具有稳定的收益、低下行风险、快速恢复能力。
这类因子在熊市中表现优异，是防御型策略的核心。

因子列表:
  rolling_sharpe_60  : 60日滚动Sharpe比率
  downside_deviation : 20日下行标准差 (只计算负收益)
  return_consistency : 60日正收益天数占比
  max_recovery_speed : 最近一次回撤的恢复速度
============================================================
"""
import pandas as pd
import numpy as np
from .base import Factor, register_factor


@register_factor
class RollingSharpe60(Factor):
    name = "rolling_sharpe_60"
    description = "60日滚动Sharpe比率 (收益/风险效率)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _sharpe(group: pd.Series) -> pd.Series:
            mean = group.rolling(60, min_periods=30).mean()
            std = group.rolling(60, min_periods=30).std()
            return mean / std.replace(0, np.nan) * np.sqrt(252)
        return df.groupby("ts_code")["returns"].transform(_sharpe)


@register_factor
class DownsideDeviation(Factor):
    name = "downside_deviation"
    description = "20日下行标准差 (仅负收益的波动, 值越低越好)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _downside(group: pd.Series) -> pd.Series:
            neg_returns = group.clip(upper=0)
            # 下行标准差
            return neg_returns.rolling(20, min_periods=10).std()
        result = df.groupby("ts_code")["returns"].transform(_downside)
        # 取反: 下行风险越低 -> 因子值越高
        return -result


@register_factor
class ReturnConsistency(Factor):
    name = "return_consistency"
    description = "60日收益稳定性 (正收益天数占比)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _consistency(group: pd.Series) -> pd.Series:
            positive = (group > 0).astype(float)
            return positive.rolling(60, min_periods=30).mean()
        return df.groupby("ts_code")["returns"].transform(_consistency)


@register_factor
class MaxRecoverySpeed(Factor):
    name = "max_recovery_speed"
    description = "回撤恢复速度 (从最大回撤恢复到前高的速度)"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        def _recovery(group: pd.Series) -> pd.Series:
            result = pd.Series(np.nan, index=group.index)
            values = group.values
            n = len(values)

            for i in range(60, n):
                # 取最近60天的窗口
                window = values[i - 60:i]
                peak = np.maximum.accumulate(window)
                drawdown = (window - peak) / peak
                max_dd = drawdown.min()

                if max_dd >= 0:
                    result.iloc[i] = 1.0  # 没有回撤
                    continue

                # 找到最大回撤的位置
                dd_idx = np.argmin(drawdown)
                # 看之后是否恢复
                recovery_days = 60 - dd_idx
                if recovery_days > 0 and window[-1] >= peak[dd_idx] * 0.95:
                    # 恢复速度: 越快越好
                    result.iloc[i] = 1.0 / recovery_days
                else:
                    # 未恢复
                    result.iloc[i] = -abs(max_dd)

            return result

        return df.groupby("ts_code")["close"].transform(_recovery)
