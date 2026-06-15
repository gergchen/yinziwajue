"""daily_review.py 覆盖测试"""
import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock


class TestCalcStockPnl:
    def test_profit(self):
        from scripts.pipeline.daily_review import calc_stock_pnl
        r = calc_stock_pnl(10.0, 12.0, 100)
        assert r["pnl"] == pytest.approx(200.0)
        assert r["pnl_pct"] == pytest.approx(20.0)

    def test_loss(self):
        from scripts.pipeline.daily_review import calc_stock_pnl
        r = calc_stock_pnl(10.0, 8.0, 100)
        assert r["pnl"] == pytest.approx(-200.0)

    def test_zero_cost(self):
        from scripts.pipeline.daily_review import calc_stock_pnl
        r = calc_stock_pnl(0, 10.0, 100)
        assert r["pnl_pct"] == 0


class TestCalcPortfolioSummary:
    def test_basic_summary(self):
        from scripts.pipeline.daily_review import calc_portfolio_summary
        positions = {"000001": {"qty": 100, "cost_price": 10.0}}
        prices = {"000001": 12.0}
        r = calc_portfolio_summary(positions, prices, 50000)
        assert r["cash"] == 50000
        assert r["total_market_value"] == pytest.approx(1200.0)
        assert r["total_assets"] == pytest.approx(51200.0)

    def test_empty_positions(self):
        from scripts.pipeline.daily_review import calc_portfolio_summary
        r = calc_portfolio_summary({}, {}, 100000)
        assert r["total_assets"] == 100000


class TestCalcBenchmarkReturn:
    def test_positive(self):
        from scripts.pipeline.daily_review import calc_benchmark_return
        assert calc_benchmark_return(100, 105) == pytest.approx(5.0)

    def test_negative(self):
        from scripts.pipeline.daily_review import calc_benchmark_return
        assert calc_benchmark_return(100, 95) == pytest.approx(-5.0)


class TestCalcWinRate:
    def test_all_win(self):
        from scripts.pipeline.daily_review import calc_win_rate
        r = calc_win_rate([100, 200, 50])
        assert r["win_rate"] == pytest.approx(100.0)

    def test_all_loss(self):
        from scripts.pipeline.daily_review import calc_win_rate
        r = calc_win_rate([-100, -200, -50])
        assert r["win_rate"] == pytest.approx(0.0)

    def test_mixed(self):
        from scripts.pipeline.daily_review import calc_win_rate
        r = calc_win_rate([100, -50, 200, -30])
        assert r["win_rate"] == pytest.approx(50.0)

    def test_empty(self):
        from scripts.pipeline.daily_review import calc_win_rate
        r = calc_win_rate([])
        assert r["win_rate"] == 0


class TestLoadFunctions:
    def test_load_signal_missing(self, tmp_path):
        import scripts.pipeline.daily_review as dr
        with patch.object(dr, "SIGNAL_FILE", tmp_path / "nope.json"):
            r = dr.load_signal()
            assert r == {}

    def test_load_signal_valid(self, tmp_path):
        import scripts.pipeline.daily_review as dr
        sig = {"date": "2026-01-01", "top_stocks": []}
        p = tmp_path / "latest_signal.json"
        p.write_text(json.dumps(sig), encoding="utf-8")
        with patch.object(dr, "SIGNAL_FILE", p):
            r = dr.load_signal()
            assert r["date"] == "2026-01-01"

    def test_load_account_missing(self, tmp_path):
        import scripts.pipeline.daily_review as dr
        with patch.object(dr, "ACCOUNT_FILE", tmp_path / "nope.json"):
            r = dr.load_account()
            assert r["cash"] == 170000
            assert r["positions"] == {}

    def test_load_account_valid(self, tmp_path):
        import scripts.pipeline.daily_review as dr
        acct = {"cash": 50000, "positions": {"A": {"qty": 100}}}
        p = tmp_path / "paper_account.json"
        p.write_text(json.dumps(acct), encoding="utf-8")
        with patch.object(dr, "ACCOUNT_FILE", p):
            r = dr.load_account()
            assert r["cash"] == 50000
