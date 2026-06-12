# Multi-Factor Stock Selection - Core Pipeline Plan

> **For agentic workers:** Use superpowers:subagent-driven-development or superpowers:executing-plans.

**Goal:** Build end-to-end multi-factor stock selection pipeline: preprocessing + synthesis + layered backtest.

**Architecture:** New module multi_factor/ with 4 components. Weekly rebalance, 5-quantile backtest.

---

## Task 1: Preprocessing Pipeline

Files: multi_factor/preprocessing.py, tests/test_preprocessing.py

- [ ] Step 1: Write tests
  - test_mad_winsorize: extreme values clipped to 3x MAD
  - test_neutralize: regression residual removes industry/mktcap effect
  - test_zscore: cross-sectional mean=0, std=1
  - test_pipeline: full preprocessing chain on sample data

- [ ] Step 2: Implement Preprocessor class

    class Preprocessor:
        def winsorize_mad(self, series, n_mad=3) -> Series:
            """Clip values beyond median +/- n_mad * MAD."""
            
        def neutralize(self, factor, industry, mktcap) -> Series:
            """Regress factor on industry dummies + log(mktcap), return residual."""
            
        def standardize(self, series) -> Series:
            """Cross-sectional z-score: (x - mean) / std."""
            
        def preprocess_cross_section(self, df, factor_cols, industry_col, mktcap_col) -> DataFrame:
            """Apply full pipeline to one date cross-section."""
            
        def preprocess_panel(self, df, factor_cols, industry_col, mktcap_col) -> DataFrame:
            """Apply preprocessing to entire panel (grouped by date)."""

- [ ] Step 3: Run tests

---

## Task 2: Factor Synthesis

Files: multi_factor/synthesis.py, tests/test_synthesis.py

- [ ] Step 1: Write tests
  - test_equal_weight: simple average of factor z-scores
  - test_ic_weight: weight = rolling IC mean, higher IC = higher weight
  - test_compute_weights: returns dict of factor -> weight, sum = 1

- [ ] Step 2: Implement FactorSynthesizer class

    class FactorSynthesizer:
        def compute_ic_weights(self, df, factor_cols, target_col, window=60) -> dict:
            """Compute IC-based weights: weight_i = IC_mean_i / sum(IC_mean)."""
            
        def synthesize(self, df, factor_cols, weights=None) -> Series:
            """Combine factors into composite score. If weights=None, equal weight."""

- [ ] Step 3: Run tests

---

## Task 3: Layered Backtest Engine

Files: multi_factor/layered_backtest.py, tests/test_layered_backtest.py

- [ ] Step 1: Write tests
  - test_quantile_assignment: stocks assigned to Q1-Q5 based on score
  - test_quantile_returns: each quantile has correct return calculation
  - test_spread: Q5-Q1 spread is positive when factor is effective

- [ ] Step 2: Implement LayeredBacktest class

    class LayeredBacktest:
        def __init__(self, n_quantiles=5, rebalance_freq="W"):
            
        def assign_quantiles(self, df, score_col, date_col) -> Series:
            """Assign each stock to a quantile based on composite score."""
            
        def run(self, df, score_col, return_col, date_col, code_col) -> dict:
            """Run layered backtest. Returns:
            {
              "quantiles": {Q1: {...}, Q5: {...}},
              "spread": {"return": ..., "sharpe": ..., "ir": ...},
              "ic": {"mean": ..., "std": ..., "ir": ..., "t_stat": ...},
              "turnover": ...,
              "dates": [...]
            }"""

- [ ] Step 3: Run tests

---

## Task 4: Report Generator

Files: multi_factor/report.py, tests/test_report.py

- [ ] Step 1: Write tests
  - test_metrics_calculation: correct Sharpe, drawdown, turnover
  - test_report_structure: returns expected dict keys

- [ ] Step 2: Implement ReportGenerator class

    class ReportGenerator:
        def compute_metrics(self, returns_series) -> dict:
            """Annualized return, volatility, Sharpe, max drawdown."""
            
        def generate(self, backtest_result) -> dict:
            """Generate full report from backtest result."""

- [ ] Step 3: Run tests

---

## Task 5: End-to-End Pipeline

Files: multi_factor/pipeline.py, tests/test_pipeline.py

- [ ] Step 1: Write test
  - test_e2e_pipeline: load parquet -> preprocess -> synthesize -> backtest -> report

- [ ] Step 2: Implement MultiFactorPipeline class

    class MultiFactorPipeline:
        def __init__(self):
            self.preprocessor = Preprocessor()
            self.synthesizer = FactorSynthesizer()
            self.backtest = LayeredBacktest()
            self.reporter = ReportGenerator()
            
        def run(self, factor_cols=None, use_ic_weights=True) -> dict:
            """Full pipeline: load -> preprocess -> synthesize -> backtest -> report."""

- [ ] Step 3: Run test

---

## Task 6: Integration + Visualization

Files: multi_factor/__init__.py, system_dashboard.py (optional tab)

- [ ] Step 1: Update __init__.py exports
- [ ] Step 2: Add CLI entry point (python -m multi_factor.pipeline)
- [ ] Step 3: Run full test suite

---

## Execution Notes

- Tasks 1-4 can be developed in parallel (independent modules)
- Task 5 depends on 1-4
- Task 6 depends on 5
- Rebalance: weekly (every 5 trading days)
- Quantiles: 5 groups, equal count per group
- IC calculation: Spearman rank correlation
- Industry: use existing get_board() or code prefix grouping
- Market cap: use vol * price as proxy if actual mktcap not available
