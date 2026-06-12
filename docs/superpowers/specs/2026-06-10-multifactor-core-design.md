# Multi-Factor Stock Selection - Core Pipeline Design

> **Date:** 2026-06-10
> **Scope:** Preprocessing + Synthesis + Layered Backtest (core pipeline)
> **ML/PCA/Robustness deferred to Phase 2**

## Problem Statement

Current system has 47 factors with IC > 0.02, but:
- No strict preprocessing (industry/market-cap neutralization missing)
- Simple weighted scoring (no systematic factor synthesis)
- No layered backtest (no quantile analysis)
- No comprehensive metrics (missing IR, turnover, cost sensitivity)

## Architecture

    multi_factor/
        __init__.py
        preprocessing.py      # MAD winsorize + neutralize + zscore
        synthesis.py          # IC-weighted factor combination
        layered_backtest.py   # Quantile backtest engine
        report.py             # Evaluation metrics + report generation
    tests/
        test_preprocessing.py
        test_synthesis.py
        test_layered_backtest.py

## Data Flow

    Parquet (47 factors + returns)
        │
        ▼
    Preprocessing (per date cross-section)
        ├─ MAD winsorize (3x MAD)
        ├─ Industry neutralize (regression residual)
        ├─ Market-cap neutralize (regression residual)
        └─ Cross-sectional z-score
        │
        ▼
    Synthesis
        ├─ IC-weighted combination (weight = rolling IC mean)
        └─ Equal-weight baseline
        │
        ▼
    Layered Backtest
        ├─ Sort stocks by composite score each rebalance date
        ├─ Divide into 5 quantiles (Q1=worst, Q5=best)
        ├─ Track: return, Sharpe, IC, ICIR, turnover, drawdown
        └─ Generate report

## Key Design Decisions

1. **Preprocessing per cross-section**: All preprocessing done per date
   (not across time) to avoid look-ahead bias

2. **IC-weighted synthesis**: Weight each factor by its rolling 60-day IC mean
   Simple, interpretable, no overfitting risk

3. **5-quantile layered backtest**: Standard academic approach
   Q5 (highest score) should outperform Q1 (lowest score)

4. **No ML in Phase 1**: Avoid overfitting on 47 factors
   Establish baseline first, then consider ML for weight learning

5. **Rebalance frequency**: Weekly (balances signal capture vs turnover)

## Metrics

Per quantile: annualized return, volatility, Sharpe, max drawdown
Spread: Q5-Q1 return, Sharpe, IR
Factor: IC mean, ICIR, IC decay, t-stat
Portfolio: turnover, cost-adjusted return
