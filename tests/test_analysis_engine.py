# -*- coding: utf-8 -*-
"""Tests for RealtimeAnalysisEngine."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from config import PARQUET_FILE


class TestEngineInit:
    """test_engine_init: Verify RealtimeAnalysisEngine can be created."""

    def test_engine_has_analyze(self):
        from analysis.realtime_engine import RealtimeAnalysisEngine
        engine = RealtimeAnalysisEngine()
        assert hasattr(engine, "analyze")
        assert callable(engine.analyze)


class TestAnalyzeStructure:
    """test_analyze_structure: Verify analyze() returns correct dict structure."""

    @pytest.mark.skipif(
        not PARQUET_FILE.exists(),
        reason="Parquet data file not found",
    )
    def test_analyze_returns_expected_keys(self):
        from analysis.realtime_engine import RealtimeAnalysisEngine
        engine = RealtimeAnalysisEngine()
        result = engine.analyze(codes=["000001"])

        assert isinstance(result, dict)
        for key in ("timestamp", "scope", "stocks", "factor_health",
                     "sectors", "portfolio"):
            assert key in result, f"Missing key: {key}"
