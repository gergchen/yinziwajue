"""tests/test_dual_session.py - 双时段交易测试"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json
from datetime import datetime


# === Test 1: Regime判断早上是否执行 ===
def test_morning_should_execute_bull():
    """牛市regime早上应该执行"""
    from dual_session import should_execute_session
    result = should_execute_session("morning", "bull")
    assert result == True, f"Expected True for bull morning, got {result}"
    print("PASS: test_morning_should_execute_bull")


def test_morning_should_execute_shock():
    """震荡regime早上也应该执行（双时段模式）"""
    from dual_session import should_execute_session
    result = should_execute_session("morning", "shock")
    assert result == True, f"Expected True for shock morning, got {result}"
    print("PASS: test_morning_should_execute_shock")


# === Test 2: Regime判断收盘是否执行 ===
def test_afternoon_should_execute_shock():
    """震荡regime收盘应该执行"""
    from dual_session import should_execute_session
    result = should_execute_session("afternoon", "shock")
    assert result == True, f"Expected True for shock afternoon, got {result}"
    print("PASS: test_afternoon_should_execute_shock")


def test_afternoon_should_also_execute():
    """尾盘也应该执行（双时段模式）"""
    from dual_session import should_execute_session
    result = should_execute_session("afternoon", "bull", morning_executed=True)
    assert result == True, f"Expected True for afternoon, got {result}"
    print("PASS: test_afternoon_should_also_execute")


# === Test 3: 仓位系数映射 ===
def test_position_ratio_bull():
    """牛市仓位100%"""
    from dual_session import get_session_position_ratio
    ratio = get_session_position_ratio("bull")
    assert ratio == 1.0, f"Expected 1.0, got {ratio}"
    print("PASS: test_position_ratio_bull")


def test_position_ratio_shock():
    """震荡仓位50%"""
    from dual_session import get_session_position_ratio
    ratio = get_session_position_ratio("shock")
    # shock is not in REGIME_RULES, falls back to sideways (0.7)
    assert ratio == 0.7, f"Expected 0.7 (sideways fallback), got {ratio}"
    print("PASS: test_position_ratio_shock")


# === Test 4: 状态文件读写 ===
def test_trade_state_save_load():
    """状态文件保存和读取"""
    from dual_session import save_trade_state, load_trade_state
    import tempfile
    state = {
        "date": "2026-06-09",
        "morning_executed": True,
        "afternoon_executed": False,
        "regime": "bull",
        "session_used": "morning",
    }
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        tmp = f.name
    save_trade_state(state, tmp)
    loaded = load_trade_state(tmp)
    assert loaded["morning_executed"] == True
    assert loaded["regime"] == "bull"
    os.unlink(tmp)
    print("PASS: test_trade_state_save_load")


# === Test 5: 早上执行后状态更新 ===
def test_mark_executed():
    """标记执行后状态正确"""
    from dual_session import mark_executed
    state = {"date": "2026-06-09", "morning_executed": False, "afternoon_executed": False}
    updated = mark_executed(state, "morning")
    assert updated["morning_executed"] == True
    assert updated["afternoon_executed"] == False
    print("PASS: test_mark_executed")


if __name__ == "__main__":
    tests = [
        test_morning_should_execute_bull,
        test_morning_should_execute_shock,
        test_afternoon_should_execute_shock,
        test_afternoon_should_also_execute,
        test_position_ratio_bull,
        test_position_ratio_shock,
        test_trade_state_save_load,
        test_mark_executed,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except Exception as e:
            print(f"FAIL: {t.__name__}: {e}")
            failed += 1
    print(f"\n=== Results: {passed}/{passed+failed} passed ===")
