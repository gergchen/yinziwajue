# -*- coding: utf-8 -*-
"""Tests for RealtimeAnalysisEngine."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
import pandas as pd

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
        # 检查Parquet文件是否可以正常读取
        try:
            df = pd.read_parquet(PARQUET_FILE)
            if df.empty:
                pytest.skip("Parquet file is empty")
        except Exception as e:
            pytest.skip(f"Parquet file is corrupted: {e}")
        
        from analysis.realtime_engine import RealtimeAnalysisEngine
        engine = RealtimeAnalysisEngine()
        result = engine.analyze(codes=["000001"])

        assert isinstance(result, dict)
        for key in ("timestamp", "scope", "stocks", "factor_health",
                     "sectors", "portfolio"):
            assert key in result, f"Missing key: {key}"


class TestLoadHistory:
    """test_load_history: Verify _load_history handles corrupted files gracefully."""

    def test_load_history_with_corrupted_file(self, tmp_path):
        """测试_load_history在文件损坏时是否返回空DataFrame"""
        # 创建一个损坏的Parquet文件
        corrupted_file = tmp_path / "corrupted.parquet"
        corrupted_file.write_text("This is not a parquet file")
        
        from analysis.realtime_engine import RealtimeAnalysisEngine
        engine = RealtimeAnalysisEngine()
        
        # 临时修改PARQUET_FILE路径（必须在 realtime_engine 模块级别修改，
        # 因为 _load_history() 使用的是该模块的本地引用）
        import analysis.realtime_engine as rte
        original_parquet = rte.PARQUET_FILE
        rte.PARQUET_FILE = corrupted_file
        
        try:
            result = engine._load_history()
            assert isinstance(result, pd.DataFrame)
            assert result.empty
        finally:
            rte.PARQUET_FILE = original_parquet

    def test_load_history_with_missing_file(self, tmp_path):
        """测试_load_history在文件不存在时是否返回空DataFrame"""
        missing_file = tmp_path / "missing.parquet"
        
        from analysis.realtime_engine import RealtimeAnalysisEngine
        engine = RealtimeAnalysisEngine()
        
        # 临时修改PARQUET_FILE路径（必须在 realtime_engine 模块级别修改，
        # 因为 _load_history() 使用的是该模块的本地引用）
        import analysis.realtime_engine as rte
        original_parquet = rte.PARQUET_FILE
        rte.PARQUET_FILE = missing_file
        
        try:
            result = engine._load_history()
            assert isinstance(result, pd.DataFrame)
            assert result.empty
        finally:
            rte.PARQUET_FILE = original_parquet


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
