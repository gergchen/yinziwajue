# Phase 2: News/Sentiment Analysis - Implementation Plan

> **For agentic workers:** Use superpowers:subagent-driven-development or superpowers:executing-plans.

**Goal:** Add news sentiment analysis to the real-time analysis engine.
Hybrid approach: keyword filtering (fast) + LLM analysis (important news).

**Architecture:** New module analysis/news_analyzer.py with 3 components:
NewsCollector (data sources), KeywordFilter (fast classification),
LLMAnalyzer (deep analysis for important news). Integrated into RealtimeAnalysisEngine.

---

## Task 1: NewsCollector

Files: analysis/news_analyzer.py, tests/test_news_analyzer.py

- [ ] Step 1: Write tests for NewsCollector
  - test_collect_from_parquet: loads CCTV + announcements from parquet
  - test_collect_from_akshare: loads stock-specific news (mock/skip if unavailable)
- [ ] Step 2: Implement NewsCollector class
  - collect_cctv_news(days=3) -> list of {date, title, content, source="cctv"}
  - collect_announcements(codes, days=3) -> list of {date, code, title, type, source="announcement"}
  - collect_stock_news(code) -> list of {date, title, content, source="akshare"}
    (uses ak.stock_news_em, fallback to empty list on error)
  - collect_all(codes, days=3) -> combined list from all sources
- [ ] Step 3: Run tests

---

## Task 2: KeywordFilter

Files: analysis/news_analyzer.py (add to same file), tests/test_news_analyzer.py

- [ ] Step 1: Write tests for KeywordFilter
  - test_classify_positive: title with "预增" -> positive
  - test_classify_negative: title with "减持" -> negative
  - test_classify_neutral: title with no keywords -> neutral
  - test_match_stock: title with "平安银行" matches code 000001
- [ ] Step 2: Implement KeywordFilter class
  - Uses config.py: BLACKLIST_KEYWORDS, SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE
  - classify(news_item) -> {sentiment: "positive"/"negative"/"neutral", score: float, matched_keywords: list}
  - match_stock(news_item, codes) -> list of matched codes
  - filter_relevant(news_list, codes) -> filtered list with sentiment + stock matches
- [ ] Step 3: Run tests

---

## Task 3: LLMAnalyzer

Files: analysis/news_analyzer.py (add to same file), tests/test_news_analyzer.py

- [ ] Step 1: Write tests for LLMAnalyzer
  - test_should_analyze: keyword match >= 2 -> True, else False
  - test_analyze_sentiment: mock LLM response -> structured result
- [ ] Step 2: Implement LLMAnalyzer class
  - should_analyze(news_item) -> bool (keyword match count >= 2)
  - analyze(news_item) -> {sentiment: float, impact: str, affected_stocks: list}
    (calls OpenAI API, caches result)
  - Cache: analysis/data/news_llm_cache.json
- [ ] Step 3: Run tests

---

## Task 4: NewsAnalyzer (Orchestrator)

Files: analysis/news_analyzer.py (add to same file), tests/test_news_analyzer.py

- [ ] Step 1: Write tests for NewsAnalyzer
  - test_analyze_stocks: returns per-stock sentiment dict
  - test_analyze_macro: returns macro news summary
- [ ] Step 2: Implement NewsAnalyzer class
  - __init__: creates collector, filter, llm_analyzer
  - analyze_stocks(codes, days=3) -> dict of code -> {sentiment, headline_count, positive, negative, neutral, key_news}
  - analyze_macro(days=3) -> {sentiment, headlines, summary}
  - analyze(codes, days=3) -> {stocks: {...}, macro: {...}}
- [ ] Step 3: Run tests

---

## Task 5: Integration with RealtimeAnalysisEngine

Files: analysis/realtime_engine.py, analysis/__init__.py, tests/test_analysis_engine.py

- [ ] Step 1: Add NewsAnalyzer import to realtime_engine.py
- [ ] Step 2: Add news analysis step to analyze() method
  - After sector analysis, call news_analyzer.analyze(codes)
  - Add "news" key to result dict
- [ ] Step 3: Update __init__.py exports
- [ ] Step 4: Run full test suite

---

## Task 6: Dashboard Integration

Files: system_dashboard.py

- [ ] Step 1: Add news section to analysis tab
  - Per-stock news sentiment table
  - Macro news summary
  - Key news highlights (LLM-analyzed)
- [ ] Step 2: Verify dashboard loads

---

## Execution Notes

- Tasks 1-4 can be developed incrementally in same file (news_analyzer.py)
- Task 5 depends on Task 4
- Task 6 depends on Task 5
- LLM calls: use openai library, cache results, handle API errors gracefully
- AKShare: wrap in try/except, fallback to empty list
