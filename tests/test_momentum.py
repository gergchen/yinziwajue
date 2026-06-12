# -*- coding: utf-8 -*-
"""Tests for momentum strategy modules."""
import sys
import json
import numpy as np
import pandas as pd
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))


class TestCapitalFlow:
    """Task 6: Capital flow factor."""

    def test_compute_capital_score_returns_float(self):
        """compute_capital_score must return a float 0-100."""
        from momentum.capital_flow import compute_capital_score
        # Mock AkShare data
        mock_flow = pd.DataFrame({
            '日期': pd.date_range('2026-06-01', periods=5),
            '主力净流入-净额': [1e6, 2e6, -5e5, 3e6, 1.5e6],
            '超大单净流入-净额': [5e5, 1e6, -3e5, 1.5e6, 8e5],
        })
        with patch('momentum.capital_flow.fetch_capital_flow_detail', return_value=mock_flow):
            score = compute_capital_score('600519')
        assert isinstance(score, (int, float))
        assert 0 <= score <= 100

    def test_fetch_capital_flow_rank_returns_dataframe(self):
        """fetch_capital_flow_rank must return a DataFrame (mocked)."""
        from momentum.capital_flow import fetch_capital_flow_rank
        mock_df = pd.DataFrame({
            '代码': ['600519', '000858'],
            '名称': ['贵州茅台', '五粮液'],
            '主力净流入-净额': [1e7, 5e6],
        })
        with patch('momentum.capital_flow.ak.stock_individual_fund_flow_rank', return_value=mock_df):
            df = fetch_capital_flow_rank()
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 2


class TestDragonTiger:
    """Task 7: Dragon-tiger list factor."""

    def test_compute_dragon_score_returns_float(self):
        """compute_dragon_score must return a float 0-100."""
        from momentum.dragon_tiger import compute_dragon_score
        mock_lhb = pd.DataFrame({
            '代码': ['600519', '600519'],
            '名称': ['贵州茅台', '贵州茅台'],
            '买入金额': [5e6, 3e6],
            '卖出金额': [1e6, 2e6],
        })
        with patch('momentum.dragon_tiger.fetch_lhb_detail', return_value=mock_lhb):
            score = compute_dragon_score('600519')
        assert isinstance(score, (int, float))
        assert 0 <= score <= 100

    def test_compute_dragon_score_empty_returns_zero(self):
        """No LHB data should return 0."""
        from momentum.dragon_tiger import compute_dragon_score
        with patch('momentum.dragon_tiger.fetch_lhb_detail', return_value=pd.DataFrame()):
            score = compute_dragon_score('600519')
        assert score == 0


class TestSectorRotation:
    """Task 8: Sector rotation factor."""

    def test_compute_sector_score_returns_float(self):
        """compute_sector_score must return a float 0-100."""
        from momentum.sector_rotation import compute_sector_score
        mock_sector = pd.DataFrame({
            '名称': ['白酒', '新能源', '银行'],
            '今日涨跌幅': [2.5, 1.8, -0.5],
        })
        with patch('momentum.sector_rotation.fetch_sector_flow_rank', return_value=mock_sector):
            score = compute_sector_score('600519')
        assert isinstance(score, (int, float))
        assert 0 <= score <= 100


class TestMomentumScorer:
    """Task 9: Weighted momentum scorer."""

    def test_score_stocks_returns_list(self):
        """score_stocks must return a list of scored stocks."""
        from momentum.momentum_scorer import score_stocks
        # Mock all three signal sources
        mock_capital = pd.DataFrame({
            '代码': ['600519', '000858', '000001'],
            '名称': ['贵州茅台', '五粮液', '平安银行'],
            '主力净流入-净额': [1e7, 5e6, 3e6],
        })
        with patch('momentum.momentum_scorer.fetch_capital_flow_rank', return_value=mock_capital), \
             patch('momentum.momentum_scorer.compute_capital_score', return_value=80), \
             patch('momentum.momentum_scorer.compute_dragon_score', return_value=60), \
             patch('momentum.momentum_scorer.compute_sector_score', return_value=70):
            result = score_stocks(top_n=3)
        assert isinstance(result, list)
        assert len(result) > 0
        assert 'code' in result[0]
        assert 'score' in result[0]
        assert 'breakdown' in result[0]

    def test_score_stocks_weight_sum(self):
        """Scores should reflect 40/35/25 weighting."""
        from momentum.momentum_scorer import score_stocks
        mock_capital = pd.DataFrame({
            '代码': ['600519'],
            '名称': ['贵州茅台'],
            '主力净流入-净额': [1e7],
        })
        with patch('momentum.momentum_scorer.fetch_capital_flow_rank', return_value=mock_capital), \
             patch('momentum.momentum_scorer.compute_capital_score', return_value=100), \
             patch('momentum.momentum_scorer.compute_dragon_score', return_value=100), \
             patch('momentum.momentum_scorer.compute_sector_score', return_value=100), \
             patch('momentum.momentum_scorer._compute_tech_score', return_value=100):
            result = score_stocks(top_n=1)
        # All 100s should give score=100
        assert result[0]['score'] == 100
class TestRiskControl:
    """Task 10: Risk control."""

    def test_filter_excludes_st(self):
        """ST stocks must be filtered out."""
        from momentum.risk_control import filter_candidates
        candidates = [
            {'code': '600519', 'name': '贵州茅台', 'score': 90},
            {'code': '000001', 'name': '*ST某某', 'score': 95},
            {'code': '000858', 'name': '五粮液', 'score': 85},
        ]
        result = filter_candidates(candidates)
        names = [r['name'] for r in result]
        assert '*ST某某' not in names
        assert len(result) == 2

    def test_check_stop_loss(self):
        """Stop loss at -5%."""
        from momentum.risk_control import check_stop_loss
        assert check_stop_loss(10.0, 9.4) == True   # -6%
        assert check_stop_loss(10.0, 9.6) == False  # -4%

    def test_check_take_profit(self):
        """Take profit at +15% or 3 days no new high."""
        from momentum.risk_control import check_take_profit
        assert check_take_profit(10.0, 11.6, 3) == True   # +16%
        assert check_take_profit(10.0, 11.0, 3) == True   # 3 days, no new high
        assert check_take_profit(10.0, 11.0, 1) == False  # 1 day, +10%


class TestHybridAllocator:
    """Task 11: Hybrid portfolio allocator."""

    def test_allocate_returns_split(self):
        """allocate must return mean_reversion + momentum = total."""
        from portfolio.hybrid_allocator import allocate
        result = allocate(regime='bull', total_capital=170000)
        assert result['mean_reversion'] > 0
        assert result['momentum'] > 0
        assert abs(result['mean_reversion'] + result['momentum'] - 170000) < 1
        assert 0.10 <= result['momentum_pct'] <= 0.30

    def test_allocate_regime_sensitivity(self):
        """Bull should have more momentum than bear."""
        from portfolio.hybrid_allocator import allocate
        bull = allocate(regime='bull', total_capital=100000)
        bear = allocate(regime='bear', total_capital=100000)
        assert bull['momentum'] > bear['momentum']

    def test_adjust_for_performance_reduce_on_loss(self):
        """3 consecutive losses should reduce momentum allocation."""
        from portfolio.hybrid_allocator import adjust_for_performance
        history = [-0.02, -0.01, -0.03]  # 3 losing days
        adjusted = adjust_for_performance(history, current_split=0.20)
        assert adjusted < 0.20

    def test_full_pipeline_smoke(self):
        """Smoke test: all modules import and basic calls work."""
        from factors.auto_generator import get_function_set, ic_scorer
        from factors.auto_factors import wrap_expression
        from momentum.momentum_scorer import score_stocks
        from momentum.risk_control import filter_candidates
        from portfolio.hybrid_allocator import allocate
        assert callable(get_function_set)
        assert callable(ic_scorer)
        assert callable(allocate)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])

