# -*- coding: utf-8 -*-
"""FactorTrendAnalyzer – detect market trend stage from factor data."""
from __future__ import annotations

import numpy as np
import pandas as pd


class FactorTrendAnalyzer:
    """Classify the current market regime into one of four stages.

    Stages: ``uptrend``, ``downtrend``, ``oscillating``, ``transitioning``.
    """

    VALID_STAGES = {"uptrend", "downtrend", "oscillating", "transitioning"}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def detect_trend(self, df: pd.DataFrame) -> dict:
        """Analyse *df* and return a trend dict.

        Parameters
        ----------
        df : pd.DataFrame
            Must contain columns: ``close``, ``ma5``, ``ma20``,
            ``momentum_20``, ``volatility_20``.

        Returns
        -------
        dict
            ``{stage, confidence, factors: {momentum, volatility, ma_relation},
            details: {score, mom, vol}}``
        """
        mom = self._momentum_signal(df)
        ma = self._ma_relation(df)
        vol = self._volatility_signal(df)

        # Combine into a score ∈ [-1, 1]
        score = np.clip(
            0.45 * mom + 0.35 * ma + 0.20 * vol,
            -1.0,
            1.0,
        )

        stage = self._score_to_stage(score)
        confidence = min(abs(score) / 0.9, 1.0)

        return {
            "stage": stage,
            "confidence": round(confidence, 4),
            "factors": {
                "momentum": round(mom, 4),
                "volatility": round(vol, 4),
                "ma_relation": round(ma, 4),
            },
            "details": {
                "score": round(score, 4),
                "mom": round(mom, 4),
                "vol": round(vol, 4),
            },
        }

    # ------------------------------------------------------------------
    # Signal helpers (each returns a value in [-1, 1])
    # ------------------------------------------------------------------

    @staticmethod
    def _momentum_signal(df: pd.DataFrame) -> float:
        """Average of the last 5 momentum_20 values, normalised."""
        tail = df["momentum_20"].tail(5).mean()
        # Map momentum to [-1, 1] with saturation at ±15
        return float(np.clip(tail / 15.0, -1.0, 1.0))

    @staticmethod
    def _ma_relation(df: pd.DataFrame) -> float:
        """Return +1 when close > MA5 > MA20, -1 when close < MA5 < MA20."""
        close = df["close"].iloc[-1]
        ma5 = df["close"].rolling(5).mean().iloc[-1] if len(df) >= 5 else close
        ma20 = df["close"].rolling(min(20, len(df))).mean().iloc[-1]

        if close > ma5 > ma20:
            return 1.0
        if close < ma5 < ma20:
            return -1.0
        # Partial alignment
        score = 0.0
        if close > ma5:
            score += 0.5
        elif close < ma5:
            score -= 0.5
        if ma5 > ma20:
            score += 0.5
        elif ma5 < ma20:
            score -= 0.5
        return float(np.clip(score, -1.0, 1.0))

    @classmethod
    def _volatility_signal(cls, df: pd.DataFrame) -> float:
        """Declining vol + positive momentum ⇒ +1; rising vol + negative mom ⇒ -1."""
        vol_dir = cls._trend_direction(df["volatility_20"], window=5)
        mom_avg = df["momentum_20"].tail(5).mean()

        if vol_dir == "down" and mom_avg > 0:
            return 1.0          # healthy uptrend
        if vol_dir == "up" and mom_avg < 0:
            return -1.0         # panic selling
        # Neutral / mixed
        if vol_dir == "down":
            return 0.3
        if vol_dir == "up":
            return -0.3
        return 0.0

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @staticmethod
    def _trend_direction(series: pd.Series, window: int = 5) -> str:
        """Return ``'up'`` / ``'down'`` / ``'neutral'`` via linear-regression slope."""
        tail = series.dropna().tail(window)
        if len(tail) < 2:
            return "neutral"
        x = np.arange(len(tail), dtype=float)
        slope = np.polyfit(x, tail.values, 1)[0]
        if slope > 1e-9:
            return "up"
        if slope < -1e-9:
            return "down"
        return "neutral"

    @staticmethod
    def _score_to_stage(score: float) -> str:
        if score > 0.5:
            return "uptrend"
        if score < -0.5:
            return "downtrend"
        if abs(score) < 0.2:
            return "oscillating"
        return "transitioning"
