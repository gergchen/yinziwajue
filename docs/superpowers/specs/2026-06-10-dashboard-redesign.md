# AStock Factor Trading System - Dashboard Redesign Spec

> Date: 2026-06-10
> Status: Approved

## 1. Goal

Refactor monolithic `system_dashboard.py` (413 lines) into modular architecture.

## 2. Tech Stack

- Framework: Streamlit
- Charts: Plotly (unified template)
- Style: CSS variables, light theme
- Data: existing `reports/` JSON/JSONL + `dashboard_data.py`

## 3. Directory Structure

```
dashboard/
  app.py                  - entry point, sidebar routing
  theme.py                - CSS variables + global style injection
  components/
    __init__.py
    kpi.py                - KPI card component
    charts.py             - Plotly chart factory
    tables.py             - data table component
    status.py             - status indicators
  pages/
    __init__.py
    overview.py           - home overview
    factors.py            - factor research
    trading.py            - signals and trading
    backtest.py           - backtest report
    risk.py               - risk monitoring
    system.py             - system ops
  data/
    __init__.py
    loader.py             - unified data loading with error boundary
```

## 4. Design Style - Light Theme

- Background: #ffffff / #f8fafc
- Primary: #4f46e5 (indigo)
- Secondary: #0ea5e9 (sky blue)
- Success: #10b981
- Warning: #f59e0b
- Danger: #ef4444
- Text title: #1e293b
- Text body: #475569
- Text muted: #94a3b8
- Border: #e2e8f0
- Card shadow: 0 1px 3px rgba(0,0,0,.08)
- Radius: 12px
- Reference: Linear / Notion / Stripe Dashboard

## 5. Pages

### 5.1 Overview
- KPI cards row: total assets, PnL, market regime, strong factors, positions
- Dual column: latest signal (left) + current holdings (right)
- Bottom: system health + recent activity feed

### 5.2 Factors
- IC bar chart (strong/weak/negative 3-color)
- Factor detail table
- Strong vs eliminated factor comparison
- Factor weight distribution

### 5.3 Trading
- Signal overview card
- TopN stock ranking
- Trade log timeline
- Paper trade history

### 5.4 Backtest
- Equity curve
- Per-trade PnL
- Performance metrics
- Factor attribution

### 5.5 Risk
- Position concentration
- Per-stock PnL
- Risk metrics
- Risk alerts

### 5.6 System
- Data freshness
- Scheduled tasks
- Test results
- System logs

## 6. Component Spec

### KPI Card
`kpi_card(icon, value, label, sub="", color="primary")`
White card + left color bar + icon + big number + label + sub-label

### Chart Factory
`bar_chart(df, x, y, color_map=None)`
`line_chart(df, x, y, fill=False)`
`pie_chart(df, names, values)`
Unified plotly_template, white bg, light gray grid, soft palette

### Data Table
`styled_dataframe(df, column_config=None, highlight_col=None)`
With formatting (precision, percentage, PnL coloring)

## 7. Data Layer

`data/loader.py` wraps all data reads:
- @st.cache_data(ttl=) caching
- try/except error boundary
- Chinese name mapping
- Missing data returns empty DataFrame

## 8. Migration

1. Create `dashboard/` directory
2. Implement each page independently
3. Switch entry point, keep old file as backup