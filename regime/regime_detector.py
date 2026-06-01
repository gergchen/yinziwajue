"""
regime_detector.py - 市场状态识别 (v4 最终版)
============================================================
核心改进:
  1. 按股票分组计算 (防污染)
  2. 用市场等权指数判断
  3. 用中期趋势 + 波动率判断, 不用短期反转
  4. 牛市: 短期>长期 + 波动率低
  5. 熊市: 短期<长期 + 波动率高
  6. 震荡: 趋势不明确
  7. 高波动: 波动率极高
============================================================
"""
import pandas as pd
import numpy as np


class RegimeDetector:

    def __init__(self):
        pass

    def classify(self, df):
        df = df.copy()

        # 按股票分组计算
        df["_ma20"] = df.groupby("ts_code")["close"].transform(lambda s: s.rolling(20, min_periods=10).mean())
        df["_ma60"] = df.groupby("ts_code")["close"].transform(lambda s: s.rolling(60, min_periods=30).mean())
        df["_ma120"] = df.groupby("ts_code")["close"].transform(lambda s: s.rolling(120, min_periods=60).mean())
        df["_vol60"] = df.groupby("ts_code")["returns"].transform(lambda s: s.rolling(60, min_periods=30).std())

        # 市场等权平均
        market = df.groupby("trade_date").agg(
            ma20=("_ma20", "mean"),
            ma60=("_ma60", "mean"),
            ma120=("_ma120", "mean"),
            vol60=("_vol60", "mean"),
        ).reset_index()

        # 趋势指标
        market["trend_short"] = market["ma20"] / market["ma120"]
        market["trend_mid"] = market["ma60"] / market["ma120"]
        market["vol_q"] = market["vol60"].rolling(252, min_periods=60).rank(pct=True)

        # 分类
        def _classify(row):
            ts = row["trend_short"]
            tm = row["trend_mid"]
            v = row["vol_q"]

            if pd.isna(ts) or pd.isna(tm):
                return "sideways"

            # 牛市: 中期和短期均线都在长期之上
            if ts > 1.03 and tm > 1.02:
                return "bull"
            # 熊市: 中期和短期均线都在长期之下
            if ts < 0.97 and tm < 0.98:
                return "bear"
            # 高波动: 波动率极高
            if not pd.isna(v) and v > 0.85:
                return "high_vol"
            return "sideways"

        market["regime"] = market.apply(_classify, axis=1)

        # 映射
        regime_map = market.set_index("trade_date")["regime"]
        df["regime"] = df["trade_date"].map(regime_map)

        # 清理
        df = df.drop(columns=["_ma20", "_ma60", "_ma120", "_vol60"], errors="ignore")

        return df

    def get_regime_summary(self, df):
        if "regime" not in df.columns:
            return {}
        regime_by_date = df.groupby("trade_date")["regime"].first()
        counts = regime_by_date.value_counts()
        total = len(regime_by_date)
        return {r: {"count": int(c), "ratio": float(c / total)} for r, c in counts.items()}
