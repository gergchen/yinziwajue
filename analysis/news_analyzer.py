# -*- coding: utf-8 -*-
"""
News/Sentiment Analysis Module
============================================================
Four components:
  1. NewsCollector  - collect news from CCTV, announcements, akshare
  2. KeywordFilter  - keyword-based sentiment classification & stock matching
  3. LLMAnalyzer    - OpenAI-based deep sentiment analysis (cached)
  4. NewsAnalyzer   - orchestrator combining all components
"""
import json
import hashlib
import logging
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

try:
    import akshare as ak
except ImportError:
    ak = None

try:
    import openai
except ImportError:
    openai = None

import config

logger = logging.getLogger(__name__)


# ============================================================
# 1. NewsCollector
# ============================================================
class NewsCollector:
    """Collect news from multiple sources."""

    def collect_cctv_news(self, days: int = 3) -> list[dict]:
        """Load CCTV news from data/raw/news_cctv.parquet. Filter last N days."""
        path = config.DATA_DIR / "news_cctv.parquet"
        if not path.exists():
            logger.warning(f"CCTV news file not found: {path}")
            return []

        df = pd.read_parquet(path)
        cutoff = pd.Timestamp.now() - pd.Timedelta(days=days)
        df = df[df["date"] >= cutoff]

        return df.to_dict(orient="records")

    def collect_announcements(self, codes: list[str], days: int = 3) -> list[dict]:
        """Load announcements from data/announcements.parquet. Filter by codes and last N days."""
        path = config.DATA_DIR.parent / "announcements.parquet"
        if not path.exists():
            logger.warning(f"Announcements file not found: {path}")
            return []

        df = pd.read_parquet(path)
        cutoff = pd.Timestamp.now() - pd.Timedelta(days=days)
        df = df[df["date"] >= cutoff]
        df = df[df["code"].isin(codes)]

        return df.to_dict(orient="records")

    def collect_stock_news(self, code: str) -> list[dict]:
        """Load stock-specific news via akshare. Fallback to empty list on error."""
        if ak is None:
            return []
        try:
            df = ak.stock_news_em(symbol=code)
            if df is None or df.empty:
                return []
            return df.to_dict(orient="records")
        except Exception as e:
            logger.warning(f"akshare stock_news_em failed for {code}: {e}")
            return []

    def collect_all(self, codes: list[str], days: int = 3) -> list[dict]:
        """Combine all sources."""
        results = []
        results.extend(self.collect_cctv_news(days))
        results.extend(self.collect_announcements(codes, days))
        for code in codes:
            results.extend(self.collect_stock_news(code))
        return results


# ============================================================
# 2. KeywordFilter
# ============================================================
class KeywordFilter:
    """Keyword-based sentiment classification and stock matching."""

    POSITIVE_KEYWORDS = [
        "预增", "增长", "净利润增长", "中标", "签约", "合作",
        "回购", "增持", "超预期", "分红",
    ]
    NEGATIVE_KEYWORDS = [
        "减持", "质押", "违规", "立案", "退市", "风险警示",
        "被ST", "暂停上市", "终止上市", "立案调查", "行政处罚", "预减", "亏损",
    ]
    BLACKLIST_KEYWORDS = [
        "减持", "质押", "违规", "立案", "退市", "风险警示", "被ST",
    ]

    def classify(self, news_item: dict) -> dict:
        """
        Returns {sentiment: "positive"/"negative"/"neutral", score: float, matched_keywords: list}.
        """
        text = (news_item.get("title", "") or "") + " " + (news_item.get("content", "") or "")

        pos_matches = [kw for kw in self.POSITIVE_KEYWORDS if kw in text]
        neg_matches = [kw for kw in self.NEGATIVE_KEYWORDS if kw in text]

        all_matches = list(set(pos_matches + neg_matches))

        pos_score = len(pos_matches)
        neg_score = len(neg_matches)

        if pos_score > neg_score:
            sentiment = "positive"
            score = round(0.3 * pos_score, 2)
        elif neg_score > pos_score:
            sentiment = "negative"
            score = round(-0.3 * neg_score, 2)
        else:
            sentiment = "neutral"
            score = 0.0

        return {
            "sentiment": sentiment,
            "score": score,
            "matched_keywords": all_matches,
        }

    def match_stock(self, news_item: dict, codes: list[str]) -> list[str]:
        """Check if news title/content mentions stock code or company name."""
        text = (news_item.get("title", "") or "") + " " + (news_item.get("content", "") or "")
        matched = []
        for code in codes:
            if code in text:
                matched.append(code)
        return matched

    def filter_relevant(self, news_list: list[dict], codes: list[str]) -> list[dict]:
        """
        Filter news relevant to given stocks, add sentiment classification.
        Keep items that match at least one stock code.
        """
        relevant = []
        for item in news_list:
            matched_codes = self.match_stock(item, codes)
            if not matched_codes:
                continue
            classification = self.classify(item)
            enriched = {**item, **classification}
            enriched["matched_stocks"] = matched_codes
            relevant.append(enriched)
        return relevant


# ============================================================
# 3. LLMAnalyzer
# ============================================================
class LLMAnalyzer:
    """OpenAI-based deep sentiment analysis with caching."""

    def __init__(self):
        self.cache_file = Path(config.PROJECT_ROOT) / "data" / "analysis" / "news_llm_cache.json"
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        self.cache = self._load_cache()

    def _load_cache(self) -> dict:
        if self.cache_file.exists():
            try:
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return {}
        return {}

    def _save_cache(self):
        try:
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, ensure_ascii=False, indent=2)
        except IOError as e:
            logger.warning(f"Failed to save LLM cache: {e}")

    def _title_hash(self, title: str) -> str:
        return hashlib.md5(title.encode("utf-8")).hexdigest()

    def should_analyze(self, news_item: dict) -> bool:
        """Return True if keyword match count >= 2 (important news)."""
        matched = news_item.get("matched_keywords", [])
        return len(matched) >= 2

    def analyze(self, news_item: dict) -> dict:
        """
        Call OpenAI API to analyze sentiment.
        Returns {sentiment: float, impact: str, affected_stocks: list}.
        Caches results. Returns neutral on failure.
        """
        title = news_item.get("title", "")
        key = self._title_hash(title)

        if key in self.cache:
            return self.cache[key]

        default = {"sentiment": 0.0, "impact": "分析失败", "affected_stocks": [], "error": "api_failure"}

        if openai is None:
            self.cache[key] = default
            self._save_cache()
            return default

        content = (news_item.get("title", "") or "") + " " + (news_item.get("content", "") or "")
        content = content[:800]

        system_prompt = (
            "你是A股财经新闻分析师。分析以下新闻，返回JSON格式：\n"
            '{"sentiment": <-1到1的浮点数>, "impact": "<简短中文描述>", "affected_stocks": ["<提及的股票代码列表>"]}\n'
            "只返回JSON，不要其他内容。"
        )

        try:
            client = openai.OpenAI()
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": content},
                ],
                temperature=0.1,
                max_tokens=200,
            )
            raw = response.choices[0].message.content.strip()
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            result = json.loads(raw)
            result.setdefault("sentiment", 0.0)
            result.setdefault("impact", "")
            result.setdefault("affected_stocks", [])
            self.cache[key] = result
            self._save_cache()
            return result
        except Exception as e:
            logger.warning(f"LLM analysis failed: {e}")
            default["error"] = str(e)
            self.cache[key] = default
            self._save_cache()
            return default


# ============================================================
# 4. NewsAnalyzer (Orchestrator)
# ============================================================
class NewsAnalyzer:
    """Orchestrator combining all news analysis components."""

    def __init__(self):
        self.collector = NewsCollector()
        self.filter = KeywordFilter()
        self.llm = LLMAnalyzer()

    def analyze_stocks(self, codes: list[str], days: int = 3) -> dict:
        """
        Returns dict of code -> {sentiment, headline_count, positive, negative, neutral, key_news}.
        """
        raw_news = self.collector.collect_all(codes, days)
        relevant = self.filter.filter_relevant(raw_news, codes)

        result = {}
        for code in codes:
            stock_news = [n for n in relevant if code in n.get("matched_stocks", [])]
            if not stock_news:
                result[code] = {
                    "sentiment": "neutral",
                    "headline_count": 0,
                    "positive": 0,
                    "negative": 0,
                    "neutral": 0,
                    "key_news": [],
                }
                continue

            pos = sum(1 for n in stock_news if n.get("sentiment") == "positive")
            neg = sum(1 for n in stock_news if n.get("sentiment") == "negative")
            neu = sum(1 for n in stock_news if n.get("sentiment") == "neutral")

            if pos > neg:
                overall = "positive"
            elif neg > pos:
                overall = "negative"
            else:
                overall = "neutral"

            key_news = [n for n in stock_news if self.llm.should_analyze(n)][:3]

            result[code] = {
                "sentiment": overall,
                "headline_count": len(stock_news),
                "positive": pos,
                "negative": neg,
                "neutral": neu,
                "key_news": [{"title": n.get("title", ""), "sentiment": n.get("sentiment", "neutral"),
                              "keywords": n.get("matched_keywords", [])} for n in key_news],
            }

        return result

    def analyze_macro(self, days: int = 3) -> dict:
        """Returns {sentiment, headlines, summary} from CCTV news."""
        cctv_news = self.collector.collect_cctv_news(days)
        if not cctv_news:
            return {"sentiment": "neutral", "headlines": [], "summary": "无宏观新闻数据"}

        classified = []
        for item in cctv_news:
            c = self.filter.classify(item)
            classified.append({**item, **c})

        pos = sum(1 for n in classified if n.get("sentiment") == "positive")
        neg = sum(1 for n in classified if n.get("sentiment") == "negative")

        if pos > neg:
            overall = "positive"
        elif neg > pos:
            overall = "negative"
        else:
            overall = "neutral"

        headlines = [{"title": n.get("title", ""), "sentiment": n.get("sentiment", "neutral"),
                       "keywords": n.get("matched_keywords", [])} for n in classified[:20]]

        summary = f"近{days}日CCTV新闻{len(classified)}条，正面{pos}条，负面{neg}条"

        return {"sentiment": overall, "headlines": headlines, "summary": summary}

    def analyze(self, codes: list[str], days: int = 3) -> dict:
        """Returns {stocks: {...}, macro: {...}}."""
        return {
            "stocks": self.analyze_stocks(codes, days),
            "macro": self.analyze_macro(days),
        }
