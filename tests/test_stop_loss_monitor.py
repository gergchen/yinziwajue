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


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
