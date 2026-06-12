# -*- coding: utf-8 -*-
"""Tests for News/Sentiment Analysis Module."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
import pandas as pd
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

from analysis.news_analyzer import (
    NewsCollector,
    KeywordFilter,
    LLMAnalyzer,
    NewsAnalyzer,
)


# ============================================================
# NewsCollector Tests
# ============================================================
class TestNewsCollector:
    """Tests for NewsCollector component."""

    def test_collect_cctv_news_returns_list_of_dicts(self):
        """collect_cctv_news returns list[dict] with date/title/content keys."""
        collector = NewsCollector()
        result = collector.collect_cctv_news(days=30)  # use 30 days to ensure data

        assert isinstance(result, list), f"Expected list, got {type(result)}"
        assert len(result) > 0, "Expected at least some CCTV news items"

        item = result[0]
        assert isinstance(item, dict), f"Expected dict, got {type(item)}"
        assert "date" in item, f"Missing 'date' key, got {list(item.keys())}"
        assert "title" in item, f"Missing 'title' key, got {list(item.keys())}"
        assert "content" in item, f"Missing 'content' key, got {list(item.keys())}"

    def test_collect_cctv_news_filters_by_days(self):
        """collect_cctv_news respects days parameter."""
        collector = NewsCollector()
        result_3 = collector.collect_cctv_news(days=3)
        result_30 = collector.collect_cctv_news(days=30)

        assert len(result_30) >= len(result_3), \
            f"30-day window ({len(result_30)}) should have >= items than 3-day ({len(result_3)})"

    def test_collect_announcements_filters_by_codes(self):
        """collect_announcements filters by stock codes."""
        collector = NewsCollector()
        codes = ["600519"]  # 贵州茅台
        result = collector.collect_announcements(codes=codes, days=365)

        assert isinstance(result, list)
        # If there are results, verify they belong to the queried code
        for item in result:
            assert item.get("code") == "600519", \
                f"Expected code '600519', got '{item.get('code')}'"

    def test_collect_stock_news_fallback(self):
        """collect_stock_news returns empty list when akshare fails."""
        collector = NewsCollector()
        # Patch akshare to simulate failure
        with patch("analysis.news_analyzer.ak") as mock_ak:
            mock_ak.stock_news_em.side_effect = Exception("API error")
            result = collector.collect_stock_news("600519")

        assert isinstance(result, list)
        assert len(result) == 0, "Should return empty list on API failure"

    def test_collect_all_combines_sources(self):
        """collect_all returns combined news from all sources."""
        collector = NewsCollector()
        # Patch stock_news to avoid live API calls
        with patch.object(collector, "collect_stock_news", return_value=[
            {"code": "600519", "title": "茅台测试", "content": "test", "date": datetime.now()}
        ]):
            result = collector.collect_all(codes=["600519"], days=3)

        assert isinstance(result, list)
        assert len(result) > 0, "collect_all should return combined results"


# ============================================================
# KeywordFilter Tests
# ============================================================
class TestKeywordFilter:
    """Tests for KeywordFilter component."""

    def test_classify_positive(self):
        """Title with positive keyword -> positive sentiment."""
        kf = KeywordFilter()
        news = {"title": "公司发布业绩预增公告", "content": ""}
        result = kf.classify(news)

        assert result["sentiment"] == "positive", \
            f"Expected 'positive', got '{result['sentiment']}'"
        assert result["score"] > 0, f"Expected positive score, got {result['score']}"
        assert "预增" in result["matched_keywords"], \
            f"Expected '预增' in matched_keywords, got {result['matched_keywords']}"

    def test_classify_negative(self):
        """Title with negative keyword -> negative sentiment."""
        kf = KeywordFilter()
        news = {"title": "大股东减持公告", "content": ""}
        result = kf.classify(news)

        assert result["sentiment"] == "negative", \
            f"Expected 'negative', got '{result['sentiment']}'"
        assert result["score"] < 0, f"Expected negative score, got {result['score']}"
        assert "减持" in result["matched_keywords"]

    def test_classify_neutral(self):
        """No keywords -> neutral sentiment."""
        kf = KeywordFilter()
        news = {"title": "公司召开年度股东大会", "content": "讨论日常经营事项"}
        result = kf.classify(news)

        assert result["sentiment"] == "neutral", \
            f"Expected 'neutral', got '{result['sentiment']}'"
        assert result["score"] == 0.0
        assert result["matched_keywords"] == []

    def test_match_stock_by_code(self):
        """Title containing stock code -> matches that stock."""
        kf = KeywordFilter()
        news = {"title": "600519贵州茅台发布年报", "content": ""}
        codes = ["600519"]
        result = kf.match_stock(news, codes)

        assert "600519" in result, f"Expected '600519' in matches, got {result}"

    def test_match_stock_no_match(self):
        """Title not containing any stock code -> empty match."""
        kf = KeywordFilter()
        news = {"title": "市场整体表现平稳", "content": ""}
        codes = ["600519", "000001"]
        result = kf.match_stock(news, codes)

        assert result == [], f"Expected empty list, got {result}"

    def test_filter_relevant_adds_sentiment(self):
        """filter_relevant returns news items with sentiment classification."""
        kf = KeywordFilter()
        news_list = [
            {"title": "600519业绩预增公告", "content": ""},
            {"title": "今天天气不错", "content": ""},
            {"title": "600519大股东减持", "content": ""},
        ]
        codes = ["600519"]
        result = kf.filter_relevant(news_list, codes)

        assert len(result) == 2, f"Expected 2 relevant items, got {len(result)}"
        for item in result:
            assert "sentiment" in item, f"Missing 'sentiment' in {item.keys()}"
            assert "matched_keywords" in item, f"Missing 'matched_keywords'"


# ============================================================
# LLMAnalyzer Tests
# ============================================================
class TestLLMAnalyzer:
    """Tests for LLMAnalyzer component."""

    def test_should_analyze_true_when_many_keywords(self):
        """should_analyze returns True when match_count >= 2."""
        llm = LLMAnalyzer()
        # News with 2+ keyword matches
        news = {
            "title": "公司业绩预增且净利润增长超预期",
            "content": "",
            "matched_keywords": ["预增", "净利润增长", "超预期"],
        }
        assert llm.should_analyze(news) is True, \
            "Should analyze when match_count >= 2"

    def test_should_analyze_false_when_few_keywords(self):
        """should_analyze returns False when match_count < 2."""
        llm = LLMAnalyzer()
        news = {
            "title": "公司召开股东大会",
            "content": "",
            "matched_keywords": [],
        }
        assert llm.should_analyze(news) is False, \
            "Should not analyze when match_count < 2"

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    def test_analyze_uses_cache(self):
        """analyze caches results by title hash."""
        llm = LLMAnalyzer()
        # Clear cache first
        llm.cache = {}
        news = {
            "title": "测试新闻标题ABC",
            "content": "测试内容",
            "matched_keywords": ["预增", "增长"],
        }
        # First call: mock OpenAI
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '{"sentiment": 0.8, "impact": "利好", "affected_stocks": ["600519"]}'
        with patch("analysis.news_analyzer.openai.OpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_response
            mock_cls.return_value = mock_client
            result1 = llm.analyze(news)
            assert result1["sentiment"] == 0.8
            # Second call should use cache (no API call)
            result2 = llm.analyze(news)
            assert result2["sentiment"] == 0.8

    def test_analyze_handles_api_error(self):
        """analyze returns neutral on API failure."""
        llm = LLMAnalyzer()
        llm.cache = {}
        news = {
            "title": "错误测试新闻XYZ",
            "content": "test",
            "matched_keywords": ["预增", "增长"],
        }
        with patch("analysis.news_analyzer.openai.OpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_client.chat.completions.create.side_effect = Exception("API error")
            mock_cls.return_value = mock_client
            result = llm.analyze(news)

        assert result["sentiment"] == 0.0, f"Expected neutral (0.0), got {result['sentiment']}"
        assert "error" in result, "Expected 'error' key in result"


# ============================================================
# NewsAnalyzer (Orchestrator) Tests
# ============================================================
class TestNewsAnalyzer:
    """Tests for NewsAnalyzer orchestrator."""

    def test_analyze_stocks_returns_per_stock_dict(self):
        """analyze_stocks returns dict keyed by stock code."""
        analyzer = NewsAnalyzer()
        # Patch collector to return controlled data
        with patch.object(analyzer.collector, "collect_all", return_value=[
            {"title": "600519业绩预增超预期", "content": "贵州茅台发布预增公告", "date": datetime.now(), "code": "600519"},
            {"title": "000001平安银行减持公告", "content": "平安银行大股东减持", "date": datetime.now(), "code": "000001"},
        ]):
            result = analyzer.analyze_stocks(codes=["600519", "000001"], days=3)

        assert isinstance(result, dict), f"Expected dict, got {type(result)}"
        assert "600519" in result or "000001" in result, \
            f"Expected at least one stock code in result keys: {list(result.keys())}"

        # Check structure of a stock result
        for code, data in result.items():
            assert "sentiment" in data, f"Missing 'sentiment' for {code}"
            assert "headline_count" in data, f"Missing 'headline_count' for {code}"
            assert "positive" in data, f"Missing 'positive' for {code}"
            assert "negative" in data, f"Missing 'negative' for {code}"
            assert "neutral" in data, f"Missing 'neutral' for {code}"
            assert "key_news" in data, f"Missing 'key_news' for {code}"

    def test_analyze_macro_returns_summary(self):
        """analyze_macro returns macro sentiment summary."""
        analyzer = NewsAnalyzer()
        result = analyzer.analyze_macro(days=30)

        assert isinstance(result, dict), f"Expected dict, got {type(result)}"
        assert "sentiment" in result, f"Missing 'sentiment' in {list(result.keys())}"
        assert "headlines" in result, f"Missing 'headlines'"
        assert "summary" in result, f"Missing 'summary'"

    def test_analyze_returns_stocks_and_macro(self):
        """analyze returns both stocks and macro analysis."""
        analyzer = NewsAnalyzer()
        with patch.object(analyzer.collector, "collect_all", return_value=[
            {"title": "600519利好消息", "content": "测试", "date": datetime.now(), "code": "600519"},
        ]), patch.object(analyzer.collector, "collect_cctv_news", return_value=[
            {"title": "经济向好发展", "content": "宏观利好", "date": datetime.now()},
        ]):
            result = analyzer.analyze(codes=["600519"], days=3)

        assert "stocks" in result, f"Missing 'stocks' key"
        assert "macro" in result, f"Missing 'macro' key"
        assert isinstance(result["stocks"], dict)
        assert isinstance(result["macro"], dict)
