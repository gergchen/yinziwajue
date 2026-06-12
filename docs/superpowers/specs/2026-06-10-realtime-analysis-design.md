# Real-time Factor Analysis Tool - Design Spec

> **Date:** 2026-06-10
> **Status:** Draft
> **Scope:** Technical analysis only (news/sentiment deferred)

## Problem Statement

The current factor trading system operates in batch mode: data is downloaded daily,
factors are computed after market close, and signals are generated once per day.
During market hours, the only real-time capability is position monitoring (P&L tracking).

**Missing capability:** No way to judge whether factors are still effective in the
current market regime. The user cannot answer:
- Is this factor still working in today volatile market?
- Has the trend shifted from oscillation to uptrend?
- Is my stock following its sector or diverging?

## Requirements

### R1: Factor Trend Identification
- For each stock in portfolio/watchlist, identify the current trend stage
- Stages: uptrend / oscillating / downtrend / transitioning
- Based on: momentum factor direction, MA relationships, volatility changes
- Update: every 60 seconds during market hours (09:30-15:00)

### R2: Factor Health Monitoring (Real-time)
- Compute rolling IC (20-day) for each factor using latest available data
- Compare current IC to historical IC mean
- Status: healthy / decaying / failed
- Detect factors that were effective historically but are failing now

### R3: Sector Capital Flow + Stock-Sector Correlation
- Group stocks by sector (using existing board detection)
- Compute sector-level metrics: avg change, volume trend
- For each stock: compare individual performance vs sector
- Status: following_sector / stronger / weaker / diverging

### R4: Portfolio Attribution
- Factor exposure distribution for current holdings
- Today P&L attribution by factor
- Risk metrics: concentration, volatility, factor correlation

### R5: Full Market Scan
- Default: portfolio + watchlist only
- Option: scan full market Top50 (triggered by button click)
- Top50 ranked by composite score

### R6: Dashboard Integration
- New tab in existing system_dashboard.py
- Auto-refresh with 60-second TTL cache
- KPI cards at top, detail sections below

## Non-Requirements (Explicitly Out of Scope)
- News/sentiment analysis (deferred to Phase 2)
- WebSocket real-time push (polling is sufficient)
- Background service (on-demand computation with cache)
- Trade execution signals (this is analysis only, not execution)

## Architecture

### Data Flow

TDX Server (pytdx) -> RealtimeAnalysisEngine -> analysis_result.json -> Dashboard Tab

### Module Structure

    analysis/
        __init__.py
        realtime_engine.py      # Main orchestrator
        factor_trend.py         # R1: Trend identification
        factor_health_rt.py     # R2: Real-time factor health
        sector_flow.py          # R3: Sector capital flow + correlation
        portfolio_attribution.py # R4: Portfolio attribution

### Integration Points

1. data_pipeline.py - Reuse TdxDataSource for real-time quotes
2. factor_calculator.py - Reuse FactorCalculator for scoring
3. evaluation/ic.py - Reuse IC calculation functions
4. evaluation/ic_monitor.py - Reuse ICMonitor for health assessment
5. config.py - Reuse BUY_FACTORS, get_board(), factor configs
6. system_dashboard.py - Add new tab

### Key Design Decisions

1. Polling vs Push: Polling with 60s TTL cache. Simpler, no extra process.
2. Computation scope: Default portfolio+watchlist (~20 stocks). Full market scan on-demand.
3. Factor values: Compute from TDX real-time data + recent parquet history.
   - Last 20 days from parquet (for IC calculation)
   - Today from real-time TDX (for trend detection)
4. Sector classification: Use existing get_board() + simple sector mapping.
5. IC computation: Use existing calc_daily_ic_series() on parquet data.

## Implementation Phases

### Phase 1: Core Engine (Tasks 1-4)
- RealtimeAnalysisEngine orchestrator
- FactorTrendAnalyzer
- FactorHealthChecker (real-time)
- Tests for each component

### Phase 2: Sector + Attribution (Tasks 5-6)
- SectorFlowAnalyzer
- PortfolioAttributor

### Phase 3: Dashboard Integration (Task 7)
- Add tab to system_dashboard.py
- KPI cards, tables, charts

### Phase 4: Full Market Scan (Task 8)
- scan_market_top50() method
- Dashboard integration for scan results

## Risks and Mitigations

| Risk | Mitigation |
|------|-----------|
| TDX connection drops | Auto-reconnect in TdxDataSource (already exists) |
| Factor cache is 1 day behind | Use parquet history + real-time TDX for today |
| IC computation slow for 35 factors | Cache IC results, only recompute every 5 minutes |
| Full market scan slow (~5000 stocks) | Run in background thread, show loading spinner |