# -*- coding: utf-8 -*-
"""Tests for SectorFlowAnalyzer."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from analysis.sector_flow import SectorFlowAnalyzer


@pytest.fixture
def analyzer():
    return SectorFlowAnalyzer()


class TestClassifySector:
    """test_classify_sector: Verify code->sector mapping."""

    def test_classify_sector_banking(self, analyzer):
        assert analyzer.classify_sector("000001") == "banking"

    def test_classify_sector_baijiu(self, analyzer):
        assert analyzer.classify_sector("600519") == "baijiu"

    def test_classify_sector_new_energy(self, analyzer):
        assert analyzer.classify_sector("300750") == "new_energy"

    def test_classify_sector_unknown_uses_prefix(self, analyzer):
        """999999 has no mapping; falls back to code prefix -> 'other'."""
        assert analyzer.classify_sector("999999") == "other"


class TestAnalyzeSector:
    """test_analyze_sector: stock list -> sector metrics."""

    def test_analyze_sector_returns_metrics(self, analyzer):
        stocks = [
            {"code": "600519", "change": 2.0, "volume": 100000},
            {"code": "000858", "change": 1.0, "volume": 80000},
        ]
        result = analyzer.analyze_sector(stocks)
        assert "sector_change" in result
        assert "flow_direction" in result
        assert "stock_count" in result
        assert "avg_volume" in result

    def test_analyze_sector_inflow(self, analyzer):
        stocks = [
            {"code": "600519", "change": 2.0, "volume": 100000},
            {"code": "000858", "change": 1.5, "volume": 80000},
        ]
        result = analyzer.analyze_sector(stocks)
        assert result["sector_change"] == pytest.approx(1.75)
        assert result["flow_direction"] == "inflow"
        assert result["stock_count"] == 2
        assert result["avg_volume"] == pytest.approx(90000)

    def test_analyze_sector_outflow(self, analyzer):
        stocks = [
            {"code": "600519", "change": -2.0, "volume": 100000},
            {"code": "000858", "change": -1.5, "volume": 80000},
        ]
        result = analyzer.analyze_sector(stocks)
        assert result["flow_direction"] == "outflow"

    def test_analyze_sector_neutral(self, analyzer):
        stocks = [
            {"code": "600519", "change": 0.1, "volume": 100000},
            {"code": "000858", "change": -0.1, "volume": 80000},
        ]
        result = analyzer.analyze_sector(stocks)
        assert result["flow_direction"] == "neutral"


class TestCompareStockToSector:
    """test_stock_vs_sector: stock_change=2.0 vs sector_change=1.0 -> 'stronger'."""

    def test_stronger(self, analyzer):
        assert analyzer.compare_stock_to_sector(2.5, 1.0) == "stronger"

    def test_weaker(self, analyzer):
        assert analyzer.compare_stock_to_sector(-1.0, 1.0) == "weaker"

    def test_inline(self, analyzer):
        assert analyzer.compare_stock_to_sector(1.0, 1.0) == "inline"


class TestAnalyzeAllSectors:
    """analyze_all_sectors groups by sector and adds vs_sector."""

    def test_groups_and_compares(self, analyzer):
        stock_data = [
            {"code": "600519", "change": 2.0, "volume": 100000},
            {"code": "000858", "change": 1.0, "volume": 80000},
            {"code": "000001", "change": -0.5, "volume": 50000},
        ]
        result = analyzer.analyze_all_sectors(stock_data)
        assert "baijiu" in result
        assert "banking" in result
        baijiu = result["baijiu"]
        assert baijiu["stock_count"] == 2
        # Each stock should have vs_sector added
        for stock in stock_data:
            if stock["code"] in ("600519", "000858"):
                assert "vs_sector" in stock
