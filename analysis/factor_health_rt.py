# -*- coding: utf-8 -*-
"""
analysis/factor_health_rt.py - Real-time Factor Health Checker
==============================================================
Lightweight real-time assessment of factor IC health.

Compares with ICMonitor (evaluation/ic_monitor.py) which uses
keep/reduce/eliminate verdicts with persistence.  This module
provides a simpler healthy/decaying/failed status suitable for
dashboards and quick checks.

Usage:
    from analysis.factor_health_rt import FactorHealthChecker
    checker = FactorHealthChecker()
    result = checker.assess("my_factor", ic_series)
    all_results = checker.assess_all(df, factor_names)
"""
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from scipy import stats


class FactorHealthChecker:
    """Real-time factor health assessment via IC series analysis."""

    HEALTHY_THRESHOLD = 0.015   # ic_20d must exceed this for healthy
    DECAY_THRESHOLD = -0.0005   # slope below this => declining / decaying
    FAILED_THRESHOLD = 0.005    # ic_20d below this => failed

    # ------------------------------------------------------------------
    #  Single-factor assessment
    # ------------------------------------------------------------------

    def assess(
        self,
        factor_name: str,
        ic_series: pd.Series,
        historical_mean_ic: float = 0.03,
    ) -> dict:
        """
        Assess the health of a single factor based on its IC series.

        Parameters
        ----------
        factor_name : str
            Name of the factor.
        ic_series : pd.Series
            Daily IC values (index = dates, values = IC).
        historical_mean_ic : float
            Historical mean IC (unused in current logic, reserved for
            future weighted blending).

        Returns
        -------
        dict with keys:
            factor, status, ic_20d, ic_mean, slope, trend
        """
        arr = ic_series.dropna().sort_index()

        # --- metrics ---
        ic_20d = float(arr.tail(20).mean()) if len(arr) >= 20 else float(arr.mean())
        ic_mean = float(arr.mean())
        slope = self._calc_slope(arr)

        # --- status ---
        if ic_20d < self.FAILED_THRESHOLD:
            status = "failed"
        elif ic_20d > self.HEALTHY_THRESHOLD and slope > self.DECAY_THRESHOLD:
            status = "healthy"
        else:
            status = "decaying"

        # --- trend ---
        if slope > 0.0005:
            trend = "improving"
        elif slope < self.DECAY_THRESHOLD:
            trend = "declining"
        else:
            trend = "stable"

        return {
            "factor": factor_name,
            "status": status,
            "ic_20d": round(ic_20d, 6),
            "ic_mean": round(ic_mean, 6),
            "slope": round(slope, 8),
            "trend": trend,
        }

    # ------------------------------------------------------------------
    #  Batch assessment
    # ------------------------------------------------------------------

    def assess_all(
        self,
        df: pd.DataFrame,
        factor_names: List[str],
        target_col: str = "next_return",
    ) -> Dict[str, dict]:
        """
        Assess health for multiple factors from a single DataFrame.

        Parameters
        ----------
        df : DataFrame
            Must contain ``trade_date``, ``target_col``, and each
            factor column.
        factor_names : list of str
            Factor column names to evaluate.
        target_col : str
            Target return column (default ``next_return``).

        Returns
        -------
        dict mapping factor_name -> health assessment dict.
        """
        from evaluation.ic import calc_daily_ic_series

        results: Dict[str, dict] = {}
        for name in factor_names:
            if name not in df.columns:
                results[name] = {
                    "factor": name,
                    "status": "missing_data",
                    "ic_20d": None,
                    "ic_mean": None,
                    "slope": None,
                    "trend": None,
                }
                continue
            try:
                ic_s = calc_daily_ic_series(df, name, target_col)
                if ic_s.empty:
                    results[name] = {
                        "factor": name,
                        "status": "insufficient_data",
                        "ic_20d": None,
                        "ic_mean": None,
                        "slope": None,
                        "trend": None,
                    }
                else:
                    results[name] = self.assess(name, ic_s)
            except Exception as e:
                results[name] = {
                    "factor": name,
                    "status": "error",
                    "ic_20d": None,
                    "ic_mean": None,
                    "slope": None,
                    "trend": None,
                    "error": str(e),
                }
        return results

    # ------------------------------------------------------------------
    #  Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _calc_slope(series: pd.Series) -> float:
        """Linear regression slope over the series index positions."""
        arr = series.dropna()
        if len(arr) < 2:
            return 0.0
        x = np.arange(len(arr), dtype=float)
        y = arr.values.astype(float)
        try:
            slope, _, _, _, _ = stats.linregress(x, y)
            return float(slope)
        except Exception:
            return 0.0
