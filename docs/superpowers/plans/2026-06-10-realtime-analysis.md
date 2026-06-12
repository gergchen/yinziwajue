# Real-time Analysis Tool - Implementation Plan

> **For agentic workers:** Use superpowers:subagent-driven-development or superpowers:executing-plans.

**Goal:** Build a real-time factor analysis engine that identifies trend stages,
monitors factor health, analyzes sector correlation, and attributes portfolio
performance, integrated into the existing Streamlit dashboard.

**Architecture:** Polling-based analysis module. Dashboard triggers analysis on
tab open, caches result 60s. Reuses existing ICMonitor, FactorHealth, RegimeDetector.
New module analysis/ with 4 sub-components + dashboard tab.

**Tech Stack:** Python, pytdx, pandas, numpy, scipy, Streamlit, plotly

---

## Context: Current System State

- 47 active factors (filtered from 58, IC > 0.02 threshold)
- Regime-aware stop loss: bull -5%, sideways -7%, high_vol -8%
- Pipeline: morning_pipeline (09:20) + after_close_pipeline (15:05)
- Existing IC evaluation: ICMonitor (KEEP/REDUCE/ELIMINATE)
- Existing health scoring: FactorHealth (0-100)
- Existing regime detection: RegimeDetector (bull/sideways/high_vol/bear)
- Dashboard: system_dashboard.py at localhost:8502
- Data: pytdx forward-adjusted, parquet daily, TDX realtime

---

## File Structure

    analysis/
        __init__.py
        realtime_engine.py
        factor_trend.py
        factor_health_rt.py
        sector_flow.py
        portfolio_attribution.py
    tests/
        test_factor_trend.py
        test_factor_health_rt.py
        test_sector_flow.py
        test_portfolio_attribution.py
        test_analysis_engine.py
    Modified:
        config.py
        system_dashboard.py

---

## Task 1: Config + Package Setup

Files: config.py (modify), analysis/__init__.py (create)

- [ ] Step 1: Add ANALYSIS_CACHE_DIR, ANALYSIS_CACHE_FILE, ANALYSIS_CACHE_TTL to config.py
- [ ] Step 2: Create analysis/__init__.py with RealtimeAnalysisEngine export
- [ ] Step 3: Verify import works

---

## Task 2: FactorTrendAnalyzer

Files: analysis/factor_trend.py, tests/test_factor_trend.py

- [ ] Step 1: Write 3 tests (uptrend, downtrend, oscillating)
- [ ] Step 2: Run tests (expect ImportError)
- [ ] Step 3: Implement FactorTrendAnalyzer.detect_trend(df)
  - Uses: momentum_20 direction, MA5/MA20 crossover, volatility_20 trend
  - Returns: {stage, confidence, factors, details}
  - Stages: uptrend / oscillating / downtrend / transitioning
- [ ] Step 4: Run tests (expect PASS)

---

## Task 3: FactorHealthChecker (Real-time)

Files: analysis/factor_health_rt.py, tests/test_factor_health_rt.py

- [ ] Step 1: Write 3 tests (healthy, decaying, failed)
- [ ] Step 2: Run tests (expect ImportError)
- [ ] Step 3: Implement FactorHealthChecker
  - assess(factor_name, ic_series, historical_mean_ic) -> dict
  - assess_all(df, factor_names) -> dict
  - Reuses: evaluation.ic.calc_daily_ic_series
  - Thresholds: HEALTHY > 0.015, FAILED < 0.005, slope < -0.0005
- [ ] Step 4: Run tests (expect PASS)

---

## Task 4: SectorFlowAnalyzer

Files: analysis/sector_flow.py, tests/test_sector_flow.py

- [ ] Step 1: Write 3 tests (classify, analyze, compare)
- [ ] Step 2: Run tests (expect ImportError)
- [ ] Step 3: Implement SectorFlowAnalyzer
  - Hardcoded sector map + code prefix fallback
  - Methods: classify_sector, analyze_sector, compare_stock_to_sector
- [ ] Step 4: Run tests (expect PASS)

---

## Task 5: PortfolioAttributor

Files: analysis/portfolio_attribution.py, tests/test_portfolio_attribution.py

- [ ] Step 1: Write 2 tests (exposure, concentration)
- [ ] Step 2: Run tests (expect ImportError)
- [ ] Step 3: Implement PortfolioAttributor
  - compute_exposure(holdings) -> weighted factor exposure
  - compute_concentration(weights) -> HHI index
  - compute_pnl_attribution(holdings) -> factor-level PnL
- [ ] Step 4: Run tests (expect PASS)

---

## Task 6: RealtimeAnalysisEngine (Orchestrator)

Files: analysis/realtime_engine.py, tests/test_analysis_engine.py

- [ ] Step 1: Write 2 tests (init, structure)
- [ ] Step 2: Run tests (expect ImportError)
- [ ] Step 3: Implement RealtimeAnalysisEngine
  - analyze(codes): run full analysis, return structured dict
  - _get_codes(): load from paper_account.json + watchlist.json
  - _load_history(): load parquet last 120 days
  - _save_cache(result): write to ANALYSIS_CACHE_FILE
  - Output: {timestamp, scope, stocks, factor_health, sectors, portfolio}
- [ ] Step 4: Run tests (expect PASS)
- [ ] Step 5: Update __init__.py exports

---

## Task 7: Dashboard Integration

Files: system_dashboard.py (modify)

- [ ] Step 1: Add import with fallback (ANALYSIS_AVAILABLE flag)
- [ ] Step 2: Add render_analysis_tab() function
  - KPI row: stocks analyzed, last update, healthy factors count
  - Factor Trend table: code, name, price, change, trend, confidence, vs sector
  - Factor Health table: factor, status, IC_20d, IC_mean, trend
  - Sector Flow table: sector, avg change, flow direction, stock count
- [ ] Step 3: Add tab to st.tabs()
- [ ] Step 4: Verify dashboard loads at localhost:8502

---

## Task 8: Full Market Scan

Files: analysis/realtime_engine.py, system_dashboard.py

- [ ] Step 1: Add scan_market_top50() to engine
  - Get stock list from pytdx, batch quotes, rank by score
- [ ] Step 2: Add scan button to dashboard

---

## Execution Notes

- TDD: write test -> verify fail -> implement -> verify pass
- Parallel: Tasks 2-5 are independent
- Sequential: Task 6 depends on 2-5. Task 7 depends on 6. Task 8 depends on 6.
- Reuse: ICMonitor, FactorHealth, RegimeDetector, TdxDataSource, calc_daily_ic_series
- Verification: run specific test after each task. Full pytest after Task 7.
