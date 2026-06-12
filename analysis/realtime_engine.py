# -*- coding: utf-8 -*-
"""Real-time analysis orchestrator.

Coordinates factor trend, health, sector flow, and portfolio attribution
analyses into a single structured result dict.
"""

import json
import os
from datetime import datetime

import pandas as pd

from config import (
    ANALYSIS_CACHE_DIR,
    ANALYSIS_CACHE_FILE,
    BUY_FACTORS,
    PARQUET_FILE,
    get_name,
)
from data_pipeline import TdxDataSource
from analysis.factor_trend import FactorTrendAnalyzer
from analysis.factor_health_rt import FactorHealthChecker
from analysis.sector_flow import SectorFlowAnalyzer
from analysis.portfolio_attribution import PortfolioAttributor
from analysis.news_analyzer import NewsAnalyzer


class RealtimeAnalysisEngine:
    """Orchestrator that combines all analysis modules into one result."""

    def __init__(self):
        self.tdx = TdxDataSource()
        self.trend_analyzer = FactorTrendAnalyzer()
        self.health_checker = FactorHealthChecker()
        self.sector_analyzer = SectorFlowAnalyzer()
        self.attributor = PortfolioAttributor()
        self.news_analyzer = NewsAnalyzer()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def analyze(self, codes: list = None) -> dict:
        """Run full real-time analysis and return structured result.

        Parameters
        ----------
        codes : list of str, optional
            Stock codes to analyse.  Falls back to :meth:`_get_codes`.

        Returns
        -------
        dict with keys: timestamp, scope, stocks, factor_health,
        sectors, portfolio.
        """
        if codes is None:
            codes = self._get_codes()

        # 1. Real-time quotes
        quotes = self.tdx.get_quotes(codes)
        quote_map = {q["code"]: q for q in quotes}

        # 2. Historical data
        history = self._load_history()

        # 3. Per-stock trend analysis
        stocks = []
        for code in codes:
            stock_hist = self._filter_stock(history, code)
            stock_hist = self._prepare_trend_columns(stock_hist)
            trend = self.trend_analyzer.detect_trend(stock_hist)
            q = quote_map.get(code, {})
            stocks.append({
                "code": code,
                "name": get_name(code),
                "price": q.get("price", 0),
                "change": q.get("change", 0),
                "volume": q.get("volume", 0),
                "trend": trend,
            })

        # 4. Factor health
        factor_health = {}
        if not history.empty:
            factor_health = self.health_checker.assess_all(
                history, list(BUY_FACTORS.keys())
            )

        # 5. Sector analysis
        stock_data = [
            {"code": s["code"], "change": s["change"], "volume": s["volume"]}
            for s in stocks
        ]
        sectors = self.sector_analyzer.analyze_all_sectors(stock_data)

        # 6. Enrich stocks with sector info
        for s in stocks:
            sector_name = self.sector_analyzer.classify_sector(s["code"])
            sector_info = sectors.get(sector_name, {})
            s["sector"] = sector_name
            s["sector_change"] = sector_info.get("sector_change", 0)
            s["stock_vs_sector"] = s.get("vs_sector", "")

        # 7. News analysis
        try:
            news_result = self.news_analyzer.analyze(codes, days=3)
        except Exception:
            news_result = {"stocks": {}, "macro": {"sentiment": 0, "headlines": [], "summary": ""}}

        # 8. Portfolio placeholder
        portfolio = {"total_value": 0, "holdings": []}

        result = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "scope": codes,
            "stocks": stocks,
            "factor_health": factor_health,
            "sectors": sectors,
            "news": news_result,
            "portfolio": portfolio,
        }

        # 8. Cache
        self._save_cache(result)
        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _filter_stock(history: pd.DataFrame, code: str) -> pd.DataFrame:
        """Filter history rows matching *code* (handles ``ts_code`` format)."""
        if history.empty:
            return history
        col = "ts_code" if "ts_code" in history.columns else "code"
        # ts_code is like "000001.SZ"; match prefix before the dot
        mask = history[col].str.startswith(code)
        return history[mask].copy()

    @staticmethod
    def _prepare_trend_columns(df: pd.DataFrame) -> pd.DataFrame:
        """Add ma5, ma20, momentum_20, volatility_20 if missing."""
        df = df.copy()
        if "close" not in df.columns:
            return df
        if "ma5" not in df.columns:
            df["ma5"] = df["close"].rolling(5, min_periods=1).mean()
        if "ma20" not in df.columns:
            df["ma20"] = df["close"].rolling(20, min_periods=1).mean()
        if "momentum_20" not in df.columns:
            df["momentum_20"] = df["close"].pct_change(20)
        if "volatility_20" not in df.columns:
            df["volatility_20"] = df["close"].pct_change().rolling(
                20, min_periods=1
            ).std()
        return df


    def scan_market_top50(self) -> dict:
        """Scan full market, return Top50 ranked by momentum * volume score."""
        from pytdx.hq import TdxHq_API
        from config import TDX_SERVERS

        api = TdxHq_API()
        connected = False
        for host, port in TDX_SERVERS:
            try:
                if api.connect(host, port):
                    connected = True
                    break
            except Exception:
                continue

        if not connected:
            return {"error": "Cannot connect to TDX", "top50": []}

        # Get stock lists
        codes = []
        for market in [0, 1]:
            start = 0
            while True:
                batch = api.get_security_list(market=market, start=start)
                if not batch:
                    break
                for s in batch:
                    code = s["code"]
                    if market == 0 and code.startswith(("000", "001", "002", "003", "300", "301")):
                        codes.append(code)
                    elif market == 1 and code.startswith(("600", "601", "603", "605", "688", "689")):
                        codes.append(code)
                start += len(batch)
                if len(batch) < 1000:
                    break

        api.disconnect()

        # Get realtime quotes in batches
        all_quotes = []
        for i in range(0, len(codes), 80):
            batch = codes[i:i+80]
            quotes = self.tdx.get_quotes(batch)
            all_quotes.extend(quotes)

        # Filter: volume > 0 (active stocks only)
        active = [q for q in all_quotes if q.get("volume", 0) > 0]

        # Score: abs(change) * volume / 1e6
        for q in active:
            q["score"] = round(abs(q.get("change", 0)) * q.get("volume", 0) / 1e6, 2)

        # Rank and take top 50
        ranked = sorted(active, key=lambda x: x.get("score", 0), reverse=True)[:50]

        # Add sector info
        for q in ranked:
            q["sector"] = self.sector_analyzer.classify_sector(q.get("code", ""))

        return {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_scanned": len(codes),
            "active_stocks": len(active),
            "top50": ranked,
        }

    def _get_codes(self) -> list:
        """Load codes from paper_account.json / watchlist.json with fallback."""
        # Try paper_account positions
        pa_path = os.path.join(os.getcwd(), "paper_account.json")
        if os.path.exists(pa_path):
            for enc in ("utf-8", "gbk"):
                try:
                    with open(pa_path, encoding=enc) as f:
                        pa = json.load(f)
                    positions = pa.get("positions", {})
                    if positions:
                        return list(positions.keys())
                    break
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue

        # Try watchlist
        wl_path = os.path.join(os.getcwd(), "watchlist.json")
        if os.path.exists(wl_path):
            try:
                with open(wl_path, encoding="utf-8") as f:
                    wl = json.load(f)
                stocks = wl.get("stocks", [])
                if stocks:
                    return stocks
            except (json.JSONDecodeError, OSError):
                pass

        return ["000001", "600519"]

    def _load_history(self, window: int = 120) -> pd.DataFrame:
        """Load last *window* trading days from the parquet cache."""
        if not PARQUET_FILE.exists():
            return pd.DataFrame()
        df = pd.read_parquet(PARQUET_FILE)
        df = df.replace([float("inf"), float("-inf")], pd.NA)
        if "trade_date" in df.columns:
            dates = sorted(df["trade_date"].unique())[-window:]
            df = df[df["trade_date"].isin(dates)]
        return df

    def _save_cache(self, result: dict) -> None:
        """Persist *result* to ANALYSIS_CACHE_FILE as JSON."""
        os.makedirs(ANALYSIS_CACHE_DIR, exist_ok=True)
        with open(ANALYSIS_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

    def load_cache(self) -> dict:
        """Read cached result, returning empty dict if missing."""
        if not os.path.exists(ANALYSIS_CACHE_FILE):
            return {}
        with open(ANALYSIS_CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
