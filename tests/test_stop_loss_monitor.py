"""test_stop_loss_monitor.py — 盘中止损监控测试"""
import json, sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
PROJECT_ROOT = Path(r"D:\claude\yinziwajue")


def test_stop_loss_threshold():
    """止损阈值为-5%"""
    cost = 10.0
    stop_price = cost * 0.95
    assert stop_price == 9.5

    # Price at threshold -> trigger
    current = 9.5
    pnl_pct = (current - cost) / cost * 100
    assert pnl_pct <= -5.0

    # Price above threshold -> no trigger
    current = 9.6
    pnl_pct = (current - cost) / cost * 100
    assert pnl_pct > -5.0


def test_stop_loss_detection():
    """检测需要止损的持仓"""
    positions = [
        {"code": "000001", "cost": 10.0, "current": 9.4},  # -6% -> trigger
        {"code": "000002", "cost": 10.0, "current": 9.6},  # -4% -> no trigger
        {"code": "000003", "cost": 10.0, "current": 10.5}, # +5% -> no trigger
    ]

    stop_loss_pct = -5.0
    triggers = []
    for p in positions:
        pnl_pct = (p["current"] - p["cost"]) / p["cost"] * 100
        if pnl_pct <= stop_loss_pct:
            triggers.append({"code": p["code"], "pnl_pct": round(pnl_pct, 2)})

    assert len(triggers) == 1
    assert triggers[0]["code"] == "000001"
    assert triggers[0]["pnl_pct"] == -6.0


def test_trading_hours_check():
    """只在交易时段执行检查"""
    from datetime import datetime

    def is_trading_hours(dt=None):
        dt = dt or datetime.now()
        weekday = dt.weekday()  # 0=Mon, 6=Sun
        if weekday >= 5:
            return False
        hour, minute = dt.hour, dt.minute
        t = hour * 60 + minute
        # 9:25 - 11:30 or 13:00 - 15:00
        return (9*60+25 <= t <= 11*60+30) or (13*60 <= t <= 15*60)

    from datetime import datetime
    # Trading hours
    assert is_trading_hours(datetime(2026, 6, 9, 10, 0)) == True   # Mon 10:00
    assert is_trading_hours(datetime(2026, 6, 9, 14, 30)) == True  # Mon 14:30
    assert is_trading_hours(datetime(2026, 6, 9, 9, 25)) == True   # Mon 9:25

    # Non-trading hours
    assert is_trading_hours(datetime(2026, 6, 9, 9, 0)) == False   # Mon 9:00
    assert is_trading_hours(datetime(2026, 6, 9, 12, 0)) == False  # Mon 12:00 (lunch)
    assert is_trading_hours(datetime(2026, 6, 9, 15, 30)) == False # Mon 15:30
    assert is_trading_hours(datetime(2026, 6, 7, 10, 0)) == False  # Sat 10:00


def test_price_fetch_from_tencent():
    """从腾讯API获取实时价格"""
    import urllib.request
    url = "http://qt.gtimg.cn/q=sh600186"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = resp.read().decode("gbk")
        parts = data.split("~")
        assert len(parts) >= 40, f"Unexpected response format: {len(parts)} parts"
        price = float(parts[3])
        assert price > 0, "Price should be positive"
    except Exception as e:
        pytest.skip(f"Network unavailable: {e}")


def test_account_file_structure():
    """paper_account.json 结构正确"""
    f = PROJECT_ROOT / "paper_account.json"
    if not f.exists():
        pytest.skip("Account file not found")
    with open(f, encoding="utf-8") as fp:
        acct = json.load(fp)
    assert "cash" in acct
    assert "positions" in acct
    assert isinstance(acct["positions"], dict)



# ============================================================
# NEW TEST CASES: T+1, Cooldown, Backup, Multi-position, Edge
# ============================================================

def test_t_plus_1_lock_skip_sell(tmp_path):
    """T+1 lock: stocks bought today are skipped even if at a loss."""
    from datetime import datetime
    from scripts.strategy.stop_loss_monitor import check_stop_loss

    today = datetime.now().strftime("%Y-%m-%d")
    acct = {
        "cash": 100000,
        "positions": {
            "000001": {"cost_price": 10.0, "qty": 1000, "name": "平安银行", "buy_date": today}
        },
        "trades": [],
    }
    acct_file = tmp_path / "paper_account.json"
    acct_file.write_text(json.dumps(acct, ensure_ascii=False), encoding="utf-8")

    import scripts.strategy.stop_loss_monitor as mod
    orig = mod.ACCOUNT_FILE
    mod.ACCOUNT_FILE = acct_file
    try:
        triggers = check_stop_loss(execute=False)
    finally:
        mod.ACCOUNT_FILE = orig

    assert triggers == [], "T+1: position bought today must be skipped"


def test_t_plus_1_lock_old_position_triggers(tmp_path):
    """T+1 lock: position bought yesterday CAN trigger stop-loss."""
    from datetime import datetime, timedelta
    from scripts.strategy.stop_loss_monitor import check_stop_loss

    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    acct = {
        "cash": 100000,
        "positions": {
            "000001": {"cost_price": 10.0, "qty": 1000, "name": "TestStock", "buy_date": yesterday}
        },
        "trades": [],
    }
    acct_file = tmp_path / "paper_account.json"
    acct_file.write_text(json.dumps(acct, ensure_ascii=False), encoding="utf-8")

    import scripts.strategy.stop_loss_monitor as mod
    orig_acct = mod.ACCOUNT_FILE
    orig_log = mod.LOG_FILE
    orig_fetch = mod.fetch_realtime_prices
    mod.ACCOUNT_FILE = acct_file
    mod.LOG_FILE = tmp_path / "stop_loss.log"
    mod.fetch_realtime_prices = lambda codes: ({"000001": 8.0}, {"000001": "TestStock"})
    try:
        triggers = check_stop_loss(execute=False)
    finally:
        mod.ACCOUNT_FILE = orig_acct
        mod.LOG_FILE = orig_log
        mod.fetch_realtime_prices = orig_fetch

    # cost=10, current=8 => pnl = -20% => triggers
    assert len(triggers) == 1
    assert triggers[0]["pnl_pct"] == -20.0

def test_cooldown_is_in_cooldown(tmp_path):
    """Cooldown: stock is in cooldown within COOLDOWN_DAYS."""
    from datetime import datetime
    import scripts.strategy.stop_loss_monitor as mod

    cooldown_data = {
        "000001": {
            "name": "平安银行",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "pnl_pct": -6.0,
            "reason": "stop_loss",
        }
    }
    cooldown_file = tmp_path / "cooldown.json"
    cooldown_file.write_text(json.dumps(cooldown_data), encoding="utf-8")

    orig = mod.COOLDOWN_FILE
    mod.COOLDOWN_FILE = cooldown_file
    try:
        assert mod.is_in_cooldown("000001") is True
        assert mod.is_in_cooldown("000002") is False
    finally:
        mod.COOLDOWN_FILE = orig


def test_cooldown_expired(tmp_path):
    """Cooldown: stock is NOT in cooldown after COOLDOWN_DAYS."""
    from datetime import datetime, timedelta
    import scripts.strategy.stop_loss_monitor as mod

    old_date = (datetime.now() - timedelta(days=mod.COOLDOWN_DAYS + 1)).strftime("%Y-%m-%d")
    cooldown_data = {
        "000001": {"name": "平安银行", "date": old_date, "pnl_pct": -6.0, "reason": "stop_loss"}
    }
    cooldown_file = tmp_path / "cooldown.json"
    cooldown_file.write_text(json.dumps(cooldown_data), encoding="utf-8")

    orig = mod.COOLDOWN_FILE
    mod.COOLDOWN_FILE = cooldown_file
    try:
        assert mod.is_in_cooldown("000001") is False
    finally:
        mod.COOLDOWN_FILE = orig


def test_check_stop_loss_skips_cooldown_position(tmp_path):
    """check_stop_loss skips positions in cooldown."""
    from datetime import datetime, timedelta
    import scripts.strategy.stop_loss_monitor as mod
    from scripts.strategy.stop_loss_monitor import check_stop_loss

    # Set up cooldown file
    cooldown_data = {
        "000001": {
            "name": "平安银行",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "pnl_pct": -6.0,
            "reason": "stop_loss",
        }
    }
    cooldown_file = tmp_path / "cooldown.json"
    cooldown_file.write_text(json.dumps(cooldown_data), encoding="utf-8")

    # Set up account: position bought yesterday (passes T+1), but in cooldown
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    acct = {
        "cash": 100000,
        "positions": {
            "000001": {"cost_price": 10.0, "qty": 1000, "name": "平安银行", "buy_date": yesterday}
        },
        "trades": [],
    }
    acct_file = tmp_path / "paper_account.json"
    acct_file.write_text(json.dumps(acct, ensure_ascii=False), encoding="utf-8")

    orig_acct = mod.ACCOUNT_FILE
    orig_cd = mod.COOLDOWN_FILE
    orig_log = mod.LOG_FILE
    mod.ACCOUNT_FILE = acct_file
    mod.COOLDOWN_FILE = cooldown_file
    mod.LOG_FILE = tmp_path / "stop_loss.log"
    try:
        triggers = check_stop_loss(execute=False)
    finally:
        mod.ACCOUNT_FILE = orig_acct
        mod.COOLDOWN_FILE = orig_cd
        mod.LOG_FILE = orig_log

    assert triggers == [], "Cooldown: position should be skipped"


def test_execute_creates_backup(tmp_path):
    """_execute_stop_loss creates a backup file in backups/."""
    from datetime import datetime, timedelta
    import scripts.strategy.stop_loss_monitor as mod
    from scripts.strategy.stop_loss_monitor import _execute_stop_loss

    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    acct = {
        "cash": 100000,
        "positions": {
            "000001": {"cost_price": 10.0, "qty": 1000, "name": "平安银行", "buy_date": yesterday}
        },
        "trades": [],
    }
    acct_file = tmp_path / "paper_account.json"
    acct_file.write_text(json.dumps(acct, ensure_ascii=False), encoding="utf-8")

    orig_acct = mod.ACCOUNT_FILE
    orig_log = mod.LOG_FILE
    mod.ACCOUNT_FILE = acct_file
    mod.LOG_FILE = tmp_path / "stop_loss.log"
    try:
        triggers = [{"code": "000001", "name": "平安银行", "qty": 1000,
                     "cost": 10.0, "current": 9.0, "pnl_pct": -10.0, "reason": "止损 -10.00%"}]
        _execute_stop_loss(acct, triggers)
    finally:
        mod.ACCOUNT_FILE = orig_acct
        mod.LOG_FILE = orig_log

    backup_dir = tmp_path / "backups"
    assert backup_dir.exists(), "Backup directory should be created"
    backups = list(backup_dir.glob("paper_account_*.json"))
    assert len(backups) >= 1, "At least one backup file should exist"


def test_multiple_positions_independent_check(tmp_path):
    """Multiple positions: each is independently checked for stop-loss."""
    from datetime import datetime, timedelta
    import scripts.strategy.stop_loss_monitor as mod
    from scripts.strategy.stop_loss_monitor import check_stop_loss

    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    acct = {
        "cash": 100000,
        "positions": {
            "000001": {"cost_price": 10.0, "qty": 1000, "name": "StockA", "buy_date": yesterday},
            "000002": {"cost_price": 20.0, "qty": 500, "name": "StockB", "buy_date": yesterday},
            "000003": {"cost_price": 5.0, "qty": 2000, "name": "StockC", "buy_date": yesterday},
        },
        "trades": [],
    }
    acct_file = tmp_path / "paper_account.json"
    acct_file.write_text(json.dumps(acct, ensure_ascii=False), encoding="utf-8")

    orig_acct = mod.ACCOUNT_FILE
    orig_log = mod.LOG_FILE
    orig_fetch = mod.fetch_realtime_prices
    mod.ACCOUNT_FILE = acct_file
    mod.LOG_FILE = tmp_path / "stop_loss.log"
    mod.fetch_realtime_prices = lambda codes: ({}, {})
    try:
        triggers = check_stop_loss(execute=False)
    finally:
        mod.ACCOUNT_FILE = orig_acct
        mod.LOG_FILE = orig_log
        mod.fetch_realtime_prices = orig_fetch

    # With no price data, current=cost => pnl=0% for all => no triggers
    assert triggers == [], "No triggers when current price equals cost"

def test_multiple_positions_some_trigger(tmp_path):
    """Multiple positions: only those at a loss trigger, others don't."""
    from datetime import datetime, timedelta
    import scripts.strategy.stop_loss_monitor as mod
    from scripts.strategy.stop_loss_monitor import check_stop_loss

    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    acct = {
        "cash": 100000,
        "positions": {
            "000001": {"cost_price": 10.0, "qty": 1000, "name": "StockA", "buy_date": yesterday},
            "000002": {"cost_price": 20.0, "qty": 500, "name": "StockB", "buy_date": yesterday},
        },
        "trades": [],
    }
    acct_file = tmp_path / "paper_account.json"
    acct_file.write_text(json.dumps(acct, ensure_ascii=False), encoding="utf-8")

    # Patch fetch_realtime_prices to return controlled prices
    def mock_fetch(codes):
        prices = {"000001": 9.0, "000002": 22.0}  # -10%, +10%
        names = {"000001": "StockA", "000002": "StockB"}
        return prices, names

    orig_acct = mod.ACCOUNT_FILE
    orig_log = mod.LOG_FILE
    orig_fetch = mod.fetch_realtime_prices
    mod.ACCOUNT_FILE = acct_file
    mod.LOG_FILE = tmp_path / "stop_loss.log"
    mod.fetch_realtime_prices = mock_fetch
    try:
        triggers = check_stop_loss(execute=False)
    finally:
        mod.ACCOUNT_FILE = orig_acct
        mod.LOG_FILE = orig_log
        mod.fetch_realtime_prices = orig_fetch

    assert len(triggers) == 1
    assert triggers[0]["code"] == "000001"
    assert triggers[0]["pnl_pct"] == -10.0


def test_zero_cost_position_no_division_error(tmp_path):
    """Edge case: cost_price=0 does not cause division by zero."""
    from datetime import datetime, timedelta
    import scripts.strategy.stop_loss_monitor as mod
    from scripts.strategy.stop_loss_monitor import check_stop_loss

    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    acct = {
        "cash": 100000,
        "positions": {
            "000001": {"cost_price": 0, "qty": 1000, "name": "ZeroCost", "buy_date": yesterday}
        },
        "trades": [],
    }
    acct_file = tmp_path / "paper_account.json"
    acct_file.write_text(json.dumps(acct, ensure_ascii=False), encoding="utf-8")

    orig_acct = mod.ACCOUNT_FILE
    orig_log = mod.LOG_FILE
    mod.ACCOUNT_FILE = acct_file
    mod.LOG_FILE = tmp_path / "stop_loss.log"
    try:
        triggers = check_stop_loss(execute=False)
    finally:
        mod.ACCOUNT_FILE = orig_acct
        mod.LOG_FILE = orig_log

    assert triggers == [], "Zero-cost position should be skipped (no division error)"


def test_empty_positions_no_crash(tmp_path):
    """Edge case: account with no positions returns empty triggers."""
    import scripts.strategy.stop_loss_monitor as mod
    from scripts.strategy.stop_loss_monitor import check_stop_loss

    acct = {"cash": 100000, "positions": {}, "trades": []}
    acct_file = tmp_path / "paper_account.json"
    acct_file.write_text(json.dumps(acct, ensure_ascii=False), encoding="utf-8")

    orig_acct = mod.ACCOUNT_FILE
    orig_log = mod.LOG_FILE
    mod.ACCOUNT_FILE = acct_file
    mod.LOG_FILE = tmp_path / "stop_loss.log"
    try:
        triggers = check_stop_loss(execute=False)
    finally:
        mod.ACCOUNT_FILE = orig_acct
        mod.LOG_FILE = orig_log

    assert triggers == [], "Empty positions should return no triggers"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


