# -*- coding: utf-8 -*-
"""Factor preprocessing: MAD winsorize + neutralize + z-score."""
from __future__ import annotations

import numpy as np
import pandas as pd


class Preprocessor:
    """Cross-sectional factor preprocessing pipeline."""

    def winsorize_mad(self, series: pd.Series, n_mad: float = 3.0) -> pd.Series:
        """Clip values beyond median +/- n_mad * MAD.

        MAD = median absolute deviation. Converted to std equivalent: MAD * 1.4826.
        """
        s = series.dropna()
        if len(s) < 5:
            return series
        median = s.median()
        mad = (s - median).abs().median()
        mad_std = mad * 1.4826
        if mad_std < 1e-10:
            return series
        lower = median - n_mad * mad_std
        upper = median + n_mad * mad_std
        return series.clip(lower, upper)

    def neutralize(
        self,
        factor: pd.Series,
        industry: pd.Series,
        mktcap: pd.Series,
    ) -> pd.Series:
        """Regress factor on industry dummies + log(mktcap), return residual.

        Uses numpy lstsq for minimal dependency.
        """
        mask = factor.notna() & industry.notna() & mktcap.notna()
        if mask.sum() < 10:
            return factor

        y = factor[mask].values.astype(float)
        ind = industry[mask]

        # Industry dummies
        dummies = pd.get_dummies(ind, drop_first=True, dtype=float).values

        # Log market cap (proxy)
        log_mkt = np.log1p(mktcap[mask].values.astype(float)).reshape(-1, 1)

        X = np.hstack([dummies, log_mkt])

        try:
            beta, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
            residual = y - X @ beta
        except Exception:
            return factor

        result = pd.Series(np.nan, index=factor.index)
        result[mask] = residual
        return result

    def standardize(self, series: pd.Series) -> pd.Series:
        """Cross-sectional z-score: (x - mean) / std."""
        s = series.dropna()
        if len(s) < 2:
            return series
        mean = s.mean()
        std = s.std()
        if std < 1e-10:
            return pd.Series(0.0, index=series.index)
        return (series - mean) / std

    def preprocess_cross_section(
        self,
        df: pd.DataFrame,
        factor_cols: list[str],
        industry_col: str = "industry",
        mktcap_col: str = "mktcap",
    ) -> pd.DataFrame:
        """Apply full pipeline to one date cross-section:
        1. Winsorize each factor (MAD)
        2. Neutralize each factor (industry + mktcap)
        3. Standardize each factor (z-score)
        """
        result = df.copy()
        for col in factor_cols:
            if col not in result.columns:
                continue
            s = result[col].copy()
            s = self.winsorize_mad(s)
            if industry_col in result.columns and mktcap_col in result.columns:
                s = self.neutralize(s, result[industry_col], result[mktcap_col])
            s = self.standardize(s)
            result[col] = s
        return result

    def preprocess_panel(
        self,
        df: pd.DataFrame,
        factor_cols: list[str],
        date_col: str = "trade_date",
        industry_col: str = "industry",
        mktcap_col: str = "mktcap",
    ) -> pd.DataFrame:
        """Apply preprocessing to entire panel, grouped by date."""
        if date_col not in df.columns:
            return self.preprocess_cross_section(df, factor_cols, industry_col, mktcap_col)

        groups = []
        for date, group in df.groupby(date_col):
            processed = self.preprocess_cross_section(group, factor_cols, industry_col, mktcap_col)
            groups.append(processed)
        return pd.concat(groups, ignore_index=True)
