"""dual_session.py 覆盖测试"""
import json
import pytest
from pathlib import Path
from dual_session import (
    REGIME_RULES, should_execute_session, get_session_position_ratio,
    save_trade_state, load_trade_state, mark_executed,
)


class TestRegimeRules:
    def test_no_shock_key(self):
        assert "shock" not in REGIME_RULES

    def test_has_required_keys(self):
        for key in ["bull", "sideways", "bear"]:
            assert key in REGIME_RULES

    def test_bull_morning_execute(self):
        assert REGIME_RULES["bull"]["morning"]["execute"] is True

    def test_bear_morning_no_execute(self):
        assert REGIME_RULES["bear"]["morning"]["execute"] is False


class TestShouldExecuteSession:
    def test_bull_morning(self):
        assert should_execute_session("morning", "bull") is True

    def test_bear_morning(self):
        assert should_execute_session("morning", "bear") is False

    def test_sideways_afternoon_after_morning(self):
        assert should_execute_session("afternoon", "sideways", True) is True

    def test_bear_afternoon_no_execute(self):
        assert should_execute_session("afternoon", "bear") is False

    def test_unknown_regime_falls_back(self):
        result = should_execute_session("morning", "nonexistent")
        assert isinstance(result, bool)


class TestGetPositionRatio:
    def test_bull(self):
        assert get_session_position_ratio("bull") == 1.0

    def test_sideways(self):
        assert get_session_position_ratio("sideways") == 0.7

    def test_unknown_fallback(self):
        r = get_session_position_ratio("nonexistent")
        assert isinstance(r, float)


class TestTradeState:
    def test_save_load_roundtrip(self, tmp_path):
        path = tmp_path / "state.json"
        state = {"morning_executed": True, "afternoon_executed": False}
        save_trade_state(state, path)
        loaded = load_trade_state(path)
        assert loaded["morning_executed"] is True
        assert loaded["afternoon_executed"] is False

    def test_load_missing_returns_empty(self, tmp_path):
        path = tmp_path / "nope.json"
        assert load_trade_state(path) == {}


class TestMarkExecuted:
    def test_mark_morning(self):
        state = {}
        result = mark_executed(state, "morning")
        assert result["morning_executed"] is True

    def test_mark_afternoon(self):
        state = {}
        result = mark_executed(state, "afternoon")
        assert result["afternoon_executed"] is True
