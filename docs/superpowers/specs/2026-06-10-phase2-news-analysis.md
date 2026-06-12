# Phase 2: News/Sentiment Analysis - Design Spec

> **Date:** 2026-06-10
> **Scope:** News sentiment analysis for holdings/watchlist + macro news

## Problem Statement

Phase 1 (complete) provides technical analysis: factor trends, health, sector flow.
Missing: no way to assess news impact on stocks. User cannot answer:
- Is there negative news affecting my holdings?
- Are there macro policy changes I should be aware of?
- Which stocks have positive/negative catalysts today?

## Requirements

### R1: News Data Collection
- Source 1: AKShare news API (stock-specific news)
- Source 2: Existing CCTV news parquet (macro/policy)
- Source 3: Existing announcements parquet (company announcements)
- Collect news from last 3 trading days

### R2: Keyword-Based Fast Filtering
- Use existing BLACKLIST_KEYWORDS, SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE from config.py
- Match news titles/content against stock codes and keywords
- Classify: positive / negative / neutral
- Fast: no external API calls, pure string matching

### R3: LLM Analysis for Important News
- For news that passes keyword filter with high relevance:
  - Send to OpenAI API for sentiment analysis
  - Extract: sentiment score (-1 to +1), key impact, affected stocks
- Threshold: only LLM-analyze news with keyword match count >= 2
- Cache LLM results to avoid re-analysis

### R4: Integration with Analysis Engine
- Add NewsAnalyzer to RealtimeAnalysisEngine
- Output: per-stock news sentiment, macro news summary
- Dashboard: add news section to analysis tab

## Data Sources

### Existing
- data/raw/news_cctv.parquet: columns [date, title, content], 19K rows
- data/announcements.parquet: columns [code, name, title, type, date, url], 47K rows

### New (AKShare)
- ak.stock_news_em(symbol) - stock-specific news from East Money
- Returns: datetime, title, content, source
- Note: may be unstable, need fallback

## Architecture

    analysis/
        news_analyzer.py        # Phase 2: News sentiment
    tests/
        test_news_analyzer.py

Data flow:
1. Collect news from 3 sources (AKShare + CCTV + announcements)
2. Keyword filter: fast classification (positive/negative/neutral)
3. LLM analysis: for high-relevance news only
4. Aggregate: per-stock sentiment score, macro summary
5. Output: integrated into RealtimeAnalysisEngine result

## Output Format

    {
      "news": {
        "stocks": {
          "000001": {
            "sentiment": 0.3,        // -1 to +1
            "headline_count": 5,
            "positive": 3,
            "negative": 1,
            "neutral": 1,
            "key_news": [            // LLM-analyzed
              {"title": "...", "sentiment": 0.8, "impact": "..."}
            ]
          }
        },
        "macro": {
          "sentiment": 0.1,
          "headlines": [...],
          "summary": "..."           // LLM-generated
        }
      }
    }
