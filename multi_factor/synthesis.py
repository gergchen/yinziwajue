# -*- coding: utf-8 -*-
"""Factor synthesis: IC-weighted and equal-weight combination."""
from __future__ import annotations

import numpy as np
import pandas as pd

from evaluation.ic import calc_daily_ic_series


class FactorSynthesizer:
    """Combine multiple factors into a composite score."""

    def compute_ic_weights(
        self,
        df: pd.DataFrame,
        factor_cols: list[str],
        target_col: str = "next_return",
        window: int = 60,
    ) -> dict[str, float]:
        """Compute IC-based weights: weight_i = abs(IC_mean_i) / sum(abs(IC_mean)).

        Uses rolling window IC mean. Higher absolute IC = higher weight.
        """
        ic_means = {}
        for col in factor_cols:
            if col not in df.columns or target_col not in df.columns:
                continue
            try:
                ic = calc_daily_ic_series(df, col, target_col)
                if len(ic) > 0:
                    recent = ic.tail(window)
                    ic_means[col] = abs(float(recent.mean()))
            except Exception:
                continue

        if not ic_means:
            # Fallback: equal weight
            n = len(factor_cols)
            return {col: 1.0 / n for col in factor_cols}

        total = sum(ic_means.values())
        if total < 1e-10:
            n = len(factor_cols)
            return {col: 1.0 / n for col in factor_cols}

        return {col: v / total for col, v in ic_means.items()}

    def synthesize(
        self,
        df: pd.DataFrame,
        factor_cols: list[str],
        weights: dict[str, float] | None = None,
    ) -> pd.Series:
        """Combine factors into composite score.

        If weights is None, use equal weight.
        Score = sum(weight_i * factor_i)
        """
        available = [c for c in factor_cols if c in df.columns]
        if not available:
            return pd.Series(0.0, index=df.index)

        if weights is None:
            weights = {col: 1.0 / len(available) for col in available}

        score = pd.Series(0.0, index=df.index)
        for col in available:
            w = weights.get(col, 0.0)
            score += w * df[col].fillna(0)

        return score
