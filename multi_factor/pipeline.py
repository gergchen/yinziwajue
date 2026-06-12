# -*- coding: utf-8 -*-
"""Multi-factor pipeline: load → preprocess → synthesize → backtest → report."""
from __future__ import annotations

import numpy as np
import pandas as pd

from multi_factor.preprocessing import Preprocessor
from multi_factor.synthesis import FactorSynthesizer
from multi_factor.layered_backtest import LayeredBacktest
from multi_factor.report import ReportGenerator


class MultiFactorPipeline:
    """End-to-end multi-factor stock selection pipeline."""

    def __init__(self, n_quantiles: int = 5, rebalance_freq: str = "W"):
        self.n_quantiles = n_quantiles
        self.rebalance_freq = rebalance_freq
        self.preprocessor = Preprocessor()
        self.synthesizer = FactorSynthesizer()
        self.backtester = LayeredBacktest(n_quantiles, rebalance_freq)
        self.reporter = ReportGenerator()

    def load_data(self, parquet_path: str = "data/cache/daily_full_factors.parquet") -> pd.DataFrame:
        """Load parquet data."""
        return pd.read_parquet(parquet_path)

    def run(
        self,
        parquet_path: str = "data/cache/daily_full_factors.parquet",
        factor_cols: list[str] | None = None,
        use_ic_weights: bool = True,
        ic_window: int = 60,
    ) -> dict:
        """Run the full pipeline.

        Args:
            parquet_path: Path to parquet data file
            factor_cols: List of factor column names to use. If None, auto-detect.
            use_ic_weights: If True, use IC-based weights; otherwise equal weight.
            ic_window: Rolling window for IC weight calculation.

        Returns dict with:
        - weights: Factor weights used
        - backtest: Raw backtest result
        - report: Generated report
        - data_info: Info about data used
        """
        # 1. Load data
        df = self.load_data(parquet_path)

        # 2. Auto-detect factor columns if not provided
        if factor_cols is None:
            # Exclude non-factor columns
            exclude = {"ts_code", "trade_date", "open", "high", "low", "close",
                       "vol", "amount", "returns", "next_return", "industry", "mktcap"}
            factor_cols = [c for c in df.columns if c not in exclude]

        # 3. Create industry/mktcap proxies if not present
        if "industry" not in df.columns:
            # Use stock code prefix as industry proxy
            df["industry"] = df["ts_code"].str[:3].map({
                "600": "main", "601": "main", "603": "main",
                "300": "chinext", "301": "chinext",
                "688": "star", "689": "star",
                "000": "sme", "001": "sme", "002": "sme", "003": "sme",
            }).fillna("other")

        if "mktcap" not in df.columns:
            # Use vol * close as mktcap proxy
            df["mktcap"] = df["vol"] * df["close"]

        # 4. Preprocess factors
        df = self.preprocessor.preprocess_panel(
            df, factor_cols, "trade_date", "industry", "mktcap"
        )

        # 5. Compute weights
        if use_ic_weights:
            weights = self.synthesizer.compute_ic_weights(
                df, factor_cols, "next_return", ic_window
            )
        else:
            weights = {col: 1.0 / len(factor_cols) for col in factor_cols}

        # 6. Synthesize composite score
        df["score"] = self.synthesizer.synthesize(df, factor_cols, weights)

        # 7. Run backtest
        backtest_result = self.backtester.run(
            df, "score", "next_return", "trade_date", "ts_code"
        )

        # 8. Generate report
        report = self.reporter.generate(backtest_result)

        return {
            "weights": weights,
            "backtest": backtest_result,
            "report": report,
            "data_info": {
                "n_stocks": df["ts_code"].nunique(),
                "n_dates": df["trade_date"].nunique(),
                "n_factors": len(factor_cols),
                "date_range": (str(df["trade_date"].min()), str(df["trade_date"].max())),
            },
        }
