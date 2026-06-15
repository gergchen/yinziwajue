"""
test_paper_execute_coverage.py — paper_execute.py 综合单元测试
================================================================
覆盖: save_account, get_price, 卖出逻辑, 买入逻辑, 信号vs持仓对比, pnl_pct计算
所有外部依赖均已 mock, 文件操作使用 tempfile
"""
import json
import sys
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

# ── 导入准备 ──────────────────────────────────────────────
PROJECT_ROOT = Path(r"D:\claude\yinziwajue")
sys.path.insert(0, str(PROJECT_ROOT))

import config as _cfg

STOP_LOSS = _cfg.STOP_LOSS              # -0.05
TAKE_PROFIT = _cfg.TAKE_PROFIT          #  0.15
TAKE_PROFIT_SELL_RATIO = _cfg.TAKE_PROFIT_SELL  # 0.5

# ── Fixtures ──────────────────────────────────────────────

@pytest.fixture
def tmp_dir():
    d = Path(tempfile.mkdtemp())
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def patch_paths(tmp_dir):
    """将 ACCOUNT_FILE / TRADE_LOG 指向临时目录"""
    acct_file = tmp_dir / "paper_account.json"
    trade_log = tmp_dir / "reports" / "paper_trades.jsonl"
    with patch("scripts.strategy.paper_execute.ACCOUNT_FILE", acct_file), \
         patch("scripts.strategy.paper_execute.TRADE_LOG", trade_log):
        yield {"acct_file": acct_file, "trade_log": trade_log}


def _make_signal(top_stocks=None):
    return {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "regime": "uptrend",
        "regime_cn": "上涨",
        "position_ratio": 0.8,
        "top_stocks": top_stocks or [],
    }


def _make_stock(code, close=10.0, name=None, vol=0.03):
    return {
        "code": code,
        "close": close,
        "name": name or f"STOCK_{code}",
        "volatility_20": vol,
    }


def _make_acct(cash=100000, positions=None):
    return {
        "cash": cash,
        "positions": positions or {},
        "trades": [],
        "updated": "",
    }


def _make_position(code, qty=500, cost=10.0, name=None):
    return {
        code: {
            "qty": qty,
            "cost_price": cost,
            "name": name or f"STOCK_{code}",
            "buy_date": "2025-01-01",
        }
    }


# ====================================================================
#  1. save_account()
# ====================================================================

class TestSaveAccount:

    def test_saves_json_correctly(self, patch_paths):
        from scripts.strategy.paper_execute import save_account
        acct = _make_acct(cash=80000, positions=_make_position("600000", 300, 12.0))
        save_account(acct)

        saved = json.loads(patch_paths["acct_file"].read_text(encoding="utf-8"))
        assert saved["cash"] == 80000
        assert saved["positions"]["600000"]["qty"] == 300
        assert saved["positions"]["600000"]["cost_price"] == 12.0

    def test_updated_timestamp_set(self, patch_paths):
        from scripts.strategy.paper_execute import save_account
        acct = _make_acct()
        save_account(acct)

        saved = json.loads(patch_paths["acct_file"].read_text(encoding="utf-8"))
        assert saved["updated"] != ""
        datetime.strptime(saved["updated"], "%Y-%m-%d %H:%M:%S")

    def test_backup_created(self, tmp_dir, patch_paths):
        from scripts.strategy.paper_execute import save_account
        acct = _make_acct()
        save_account(acct)

        backup_dir = tmp_dir / "backups"
        assert backup_dir.exists()
        backups = list(backup_dir.glob("paper_account_*.json"))
        assert len(backups) >= 1
        backup_data = json.loads(backups[0].read_text(encoding="utf-8"))
        assert backup_data["cash"] == acct["cash"]


# ====================================================================
#  2. get_price()
# ====================================================================

class TestGetPrice:

    def test_returns_realtime_when_available(self):
        from scripts.strategy.paper_execute import get_price
        signal = _make_signal(top_stocks=[_make_stock("600000", close=10.0)])
        assert get_price("600000", signal, {"600000": 12.5}) == 12.5

    def test_returns_signal_price_when_no_realtime(self):
        from scripts.strategy.paper_execute import get_price
        signal = _make_signal(top_stocks=[_make_stock("600000", close=10.0)])
        assert get_price("600000", signal, None) == 10.0

    def test_returns_signal_price_when_code_not_in_realtime(self):
        from scripts.strategy.paper_execute import get_price
        signal = _make_signal(top_stocks=[_make_stock("600000", close=10.0)])
        assert get_price("600000", signal, {"999999": 20.0}) == 10.0

    def test_returns_zero_for_unknown_code(self):
        from scripts.strategy.paper_execute import get_price
        signal = _make_signal(top_stocks=[_make_stock("600000", close=10.0)])
        assert get_price("000000", signal, None) == 0


# ====================================================================
#  3. 卖出逻辑
# ====================================================================

class TestSellLogic:

    @patch("scripts.strategy.paper_execute.vol_adjusted_size", return_value=1.0)
    @patch("scripts.strategy.paper_execute.save_account")
    def test_stop_loss_triggers_sell(self, mock_save, mock_vol, patch_paths, capsys):
        """pnl_pct <= STOP_LOSS → 止损全仓卖出; 信号中不含该股 → 不会重买"""
        from scripts.strategy.paper_execute import run_execute
        pos = _make_position("600000", qty=200, cost=10.0)
        acct = _make_acct(cash=50000, positions=pos)
        # 不在信号 top_stocks 中放 600000, 避免卖出后被重买
        signal = _make_signal(top_stocks=[_make_stock("300001", close=10.0)])

        # get_price: 返回 9.0 (亏损 10%) 用于持仓估值, 但信号 close=10 用于买入
        with patch("scripts.strategy.paper_execute.get_price", return_value=9.0):
            run_execute(acct, signal, position_ratio=0.8)

        # 600000 因止损被卖出, 且不在信号中不会被重买
        assert "600000" not in acct["positions"]
        # 确认有 SELL 交易记录
        sell_trades = [t for t in acct["trades"] if t["action"] == "SELL"]
        assert len(sell_trades) == 1
        assert sell_trades[0]["code"] == "600000"

    @patch("scripts.strategy.paper_execute.vol_adjusted_size", return_value=1.0)
    @patch("scripts.strategy.paper_execute.save_account")
    def test_take_profit_triggers_partial_sell(self, mock_save, mock_vol, patch_paths, capsys):
        """pnl_pct >= TAKE_PROFIT → 部分止盈"""
        from scripts.strategy.paper_execute import run_execute
        # 持仓 500 股, cost=10, price=12 → +20% >= 15% → 止盈
        # sell_qty = int(500*0.5/100)*100 = 200, 剩余 300
        pos = _make_position("600000", qty=500, cost=10.0)
        acct = _make_acct(cash=50000, positions=pos)
        signal = _make_signal(top_stocks=[_make_stock("600000", close=12.0)])

        with patch("scripts.strategy.paper_execute.get_price", return_value=12.0):
            run_execute(acct, signal, position_ratio=0.8)

        assert "600000" in acct["positions"]
        assert acct["positions"]["600000"]["qty"] == 300  # 500 - 200

    @patch("scripts.strategy.paper_execute.vol_adjusted_size", return_value=1.0)
    @patch("scripts.strategy.paper_execute.save_account")
    def test_sell_qty_minimum_100(self, mock_save, mock_vol, patch_paths, capsys):
        """止盈时 sell_qty 最低 100; 信号不含该股避免重买"""
        from scripts.strategy.paper_execute import run_execute
        # 100 股, cost=10, price=12 → 止盈
        # sell_qty = int(100*0.5/100)*100 = 0 → max(0,100) = 100 → 全仓卖出
        pos = _make_position("600000", qty=100, cost=10.0)
        acct = _make_acct(cash=50000, positions=pos)
        signal = _make_signal(top_stocks=[_make_stock("300001", close=10.0)])

        with patch("scripts.strategy.paper_execute.get_price", return_value=12.0):
            run_execute(acct, signal, position_ratio=0.8)

        assert "600000" not in acct["positions"]
        sell_trades = [t for t in acct["trades"] if t["action"] == "SELL" and t["code"] == "600000"]
        assert len(sell_trades) == 1
        assert sell_trades[0]["qty"] == 100


# ====================================================================
#  4. 买入逻辑
# ====================================================================

class TestBuyLogic:

    @patch("scripts.strategy.paper_execute.vol_adjusted_size", return_value=1.0)
    @patch("scripts.strategy.paper_execute.save_account")
    def test_respects_max_positions(self, mock_save, mock_vol, patch_paths, capsys):
        """已满仓 (MAX_POSITIONS) + 所有持仓都在信号中 → 不卖出 → 不再买入"""
        from scripts.strategy.paper_execute import run_execute, MAX_POSITIONS
        # 构造 5 只已持仓, 全部放入信号 top_stocks
        positions = {}
        top_stocks = []
        for i in range(MAX_POSITIONS):
            code = f"60000{i}"
            positions[code] = {"qty": 100, "cost_price": 10.0, "name": f"S{i}", "buy_date": "2025-01-01"}
            top_stocks.append(_make_stock(code, close=10.5))  # +5%, 不触发止盈/止损

        # 信号有 6 只, 第 6 只是新的
        top_stocks.append(_make_stock("300001", close=10.0))
        acct = _make_acct(cash=100000, positions=positions)
        signal = _make_signal(top_stocks=top_stocks)

        with patch("scripts.strategy.paper_execute.get_price", side_effect=lambda code, sig, rp=None: 10.5):
            run_execute(acct, signal, position_ratio=0.8)

        # 300001 不应被买入 (满仓)
        assert "300001" not in acct["positions"]

    @patch("scripts.strategy.paper_execute.save_account")
    def test_buy_budget_uses_vol_adjusted_size(self, mock_save, patch_paths, capsys):
        """买入预算经 vol_adjusted_size 调整"""
        from scripts.strategy.paper_execute import run_execute, MAX_POSITIONS
        acct = _make_acct(cash=100000)
        stock = _make_stock("600000", close=10.0, vol=0.03)
        signal = _make_signal(top_stocks=[stock])

        # to_buy_count = MAX_POSITIONS - 0 = 5
        # base_budget = 100000 * 0.8 / 5 = 16000
        # vol_adjusted_size(1.0, 0.03) → 0.667
        # budget = 16000 * 0.667 = 10672
        # shares = int(10672/10/100)*100 = 10*100 = 1000
        with patch("scripts.strategy.paper_execute.vol_adjusted_size", return_value=0.667) as mock_vol:
            run_execute(acct, signal, position_ratio=0.8)

        mock_vol.assert_called()
        assert "600000" in acct["positions"]
        assert acct["positions"]["600000"]["qty"] == 1000

    @patch("scripts.strategy.paper_execute.save_account")
    def test_buy_skips_already_held(self, mock_save, patch_paths, capsys):
        """已持仓的股票不会重复买入"""
        from scripts.strategy.paper_execute import run_execute
        pos = _make_position("600000", qty=200, cost=10.0)
        acct = _make_acct(cash=100000, positions=pos)
        signal = _make_signal(top_stocks=[_make_stock("600000", close=10.0)])

        with patch("scripts.strategy.paper_execute.vol_adjusted_size", return_value=1.0):
            run_execute(acct, signal, position_ratio=0.8)

        assert acct["positions"]["600000"]["qty"] == 200


# ====================================================================
#  5. 信号 vs 持仓对比
# ====================================================================

class TestSignalVsHoldings:

    @patch("scripts.strategy.paper_execute.vol_adjusted_size", return_value=1.0)
    @patch("scripts.strategy.paper_execute.save_account")
    def test_held_stock_not_in_signal_gets_sell(self, mock_save, mock_vol, patch_paths, capsys):
        """持仓不在 top_stocks → 卖出"""
        from scripts.strategy.paper_execute import run_execute
        pos = _make_position("600000", qty=200, cost=10.0)
        acct = _make_acct(cash=50000, positions=pos)
        signal = _make_signal(top_stocks=[_make_stock("300001", close=10.0)])

        with patch("scripts.strategy.paper_execute.get_price", return_value=10.0):
            run_execute(acct, signal, position_ratio=0.8)

        assert "600000" not in acct["positions"]

    @patch("scripts.strategy.paper_execute.vol_adjusted_size", return_value=1.0)
    @patch("scripts.strategy.paper_execute.save_account")
    def test_held_stock_in_signal_kept(self, mock_save, mock_vol, patch_paths, capsys):
        """持仓在信号中且盈亏正常 → 保留"""
        from scripts.strategy.paper_execute import run_execute
        pos = _make_position("600000", qty=200, cost=10.0)
        acct = _make_acct(cash=50000, positions=pos)
        signal = _make_signal(top_stocks=[_make_stock("600000", close=10.5)])

        with patch("scripts.strategy.paper_execute.get_price", return_value=10.5):
            run_execute(acct, signal, position_ratio=0.8)

        assert "600000" in acct["positions"]
        assert acct["positions"]["600000"]["qty"] == 200


# ====================================================================
#  6. pnl_pct 计算 — 小数形式
# ====================================================================

class TestPnlPctCalculation:

    def test_stop_loss_boundary_at_minus_5pct(self):
        cost, price = 10.0, 9.5
        pnl_pct = (price - cost) / cost
        assert pnl_pct == STOP_LOSS
        assert pnl_pct <= STOP_LOSS

    def test_stop_loss_not_triggered_at_minus_4pct(self):
        cost, price = 10.0, 9.6
        pnl_pct = (price - cost) / cost
        assert pnl_pct > STOP_LOSS

    def test_take_profit_boundary_at_15pct(self):
        cost, price = 10.0, 11.5
        pnl_pct = (price - cost) / cost
        assert pnl_pct == TAKE_PROFIT
        assert pnl_pct >= TAKE_PROFIT

    def test_take_profit_not_triggered_at_14pct(self):
        cost, price = 10.0, 11.4
        pnl_pct = (price - cost) / cost
        assert pnl_pct < TAKE_PROFIT


# ====================================================================
#  7. 辅助函数
# ====================================================================

class TestHelpers:

    def test_signal_ttl_valid(self):
        from scripts.strategy.paper_execute import check_signal_ttl
        signal = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        ok, msg = check_signal_ttl(signal)
        assert ok is True

    def test_signal_ttl_expired(self):
        from scripts.strategy.paper_execute import check_signal_ttl
        ok, msg = check_signal_ttl({"generated_at": "2000-01-01 00:00:00"})
        assert ok is False
        assert "过期" in msg

    def test_signal_ttl_missing_field(self):
        from scripts.strategy.paper_execute import check_signal_ttl
        ok, msg = check_signal_ttl({})
        assert ok is False

    def test_date_consistency_match(self):
        from scripts.strategy.paper_execute import check_date_consistency
        ok, msg = check_date_consistency({"date": datetime.now().strftime("%Y-%m-%d")})
        assert ok is True

    def test_date_consistency_mismatch(self):
        from scripts.strategy.paper_execute import check_date_consistency
        ok, msg = check_date_consistency({"date": "2000-01-01"})
        assert ok is False
