# AStock Quantitative System - Data Source Policy
# ============================================================
# Effective: 2026-06-03
# Principle: ONLY use official/authoritative data sources
# ============================================================

## ALLOWED Data Sources (Official)

### 1. Exchange Data (上交所/深交所)
- Real-time quotes: pytdx (通达信) 
- Historical K-line: akshare stock_zh_a_hist
- Tick data: akshare stock_zh_a_tick
- Source: Direct exchange feed

### 2. Company Financial Reports (公司财报)
- Financial abstract: akshare stock_financial_abstract
- Earnings forecast: akshare stock_yjyg_em
- Balance sheet: akshare stock_balance_sheet_by_report
- Income statement: akshare stock_profit_sheet_by_report
- Cash flow: akshare stock_cash_flow_sheet_by_report
- Source: Company filings to exchange

### 3. Regulatory Announcements (证监会/交易所公告)
- Exchange notices: akshare stock_notice_report
- CSRC announcements: akshare stock_csrc_announcements
- Source: Official regulatory filings

### 4. Price/Volume Technical Data (价量行情)
- Daily factors: local parquet cache (120-day window)
- Technical indicators: RSI, MACD, Bollinger, ATR
- Volume analysis: OBV, volume shock, turnover
- Source: Derived from exchange data

## FORBIDDEN Data Sources (Unofficial)

### DO NOT USE:
- Social media (微博, 雪球, 东方财富股吧)
- News aggregators (新浪, 网易财经)
- Analyst ratings (自媒体, KOL opinions)
- Sentiment indices (百度指数, 微信指数)
- AI-generated news summaries

### WHY:
- Unverified accuracy
- Potential manipulation
- Noise vs signal
- Compliance risk

## Implementation

### Data Pipeline:
```
Exchange Feed → pytdx/akshare → Factor Calculation → Signal Generation
      ↓
Financial Reports → Fundamental Filter → Quality Score
      ↓
Official Announcements → Event Filter → Risk Adjustment
```

### Factor System (18 factors, all from official data):
- Buy factors (8): overnight_ret, rev_1, close_position, intraday_mom, amihud_5, volume_shock, volatility_60, rev_3
- Sell factors (6): rsi_overbought, bollinger_upper, volume_climax, smart_money_outflow, momentum_exhaustion, turnover_spike
- T-trading factors (4): intraday_range, gap_reversal, close_position_extreme, volume_reversal

### Verification:
- All data must have traceable source
- Cross-check prices against multiple feeds
- Validate financial data against exchange filings

## Compliance Note
This policy ensures:
1. Data accuracy (official sources)
2. Regulatory compliance (exchange data)
3. Reproducibility (documented pipeline)
4. Auditability (clear data lineage)
