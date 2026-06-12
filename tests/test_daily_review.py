"""tests/test_daily_review.py - 每日复盘脚本测试"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json
import pandas as pd
from datetime import datetime


# === Test 1: 持仓盈亏计算 ===
def test_calculate_pnl():
    """计算单只股票盈亏"""
    from daily_review import calc_stock_pnl
    result = calc_stock_pnl(
        cost_price=20.0,
        current_price=22.0,
        qty=1000,
    )
    assert result["pnl"] == 2000.0, f"Expected pnl=2000, got {result['pnl']}"
    assert result["pnl_pct"] == 10.0, f"Expected pnl_pct=10%, got {result['pnl_pct']}"
    assert result["market_value"] == 22000.0
    print("PASS: test_calculate_pnl")


def test_calculate_pnl_loss():
    """亏损情况"""
    from daily_review import calc_stock_pnl
    result = calc_stock_pnl(cost_price=20.0, current_price=18.0, qty=1000)
    assert result["pnl"] == -2000.0
    assert result["pnl_pct"] == -10.0
    print("PASS: test_calculate_pnl_loss")


# === Test 2: 组合盈亏汇总 ===
def test_portfolio_summary():
    """汇总组合盈亏"""
    from daily_review import calc_portfolio_summary
    positions = {
        "300831": {"qty": 1600, "cost_price": 20.92, "name": "300831"},
        "000608": {"qty": 5600, "cost_price": 6.0, "name": "阳光股份"},
    }
    prices = {"300831": 21.50, "000608": 5.80}
    summary = calc_portfolio_summary(positions, prices, cash=11907.0)
    assert summary["total_positions"] == 2
    assert summary["total_market_value"] > 0
    assert "total_pnl" in summary
    assert "total_pnl_pct" in summary
    print("PASS: test_portfolio_summary")


# === Test 3: 大盘基准收益 ===
def test_benchmark_return():
    """计算大盘当日收益"""
    from daily_review import calc_benchmark_return
    ret = calc_benchmark_return(
        prev_close=3500.0,
        current_close=3535.0,
    )
    assert abs(ret - 1.0) < 0.01, f"Expected ~1%, got {ret}"
    print("PASS: test_benchmark_return")


# === Test 4: 因子归因 ===
def test_factor_attribution():
    """从交易日志中提取因子归因"""
    from daily_review import extract_factor_attribution
    trades = [
        {"action": "BUY", "code": "300831", "score": 36.04, "reason": "评分最高(36.0), 液冷散热龙头"},
        {"action": "BUY", "code": "000608", "score": 8.68, "reason": "低价高评分"},
    ]
    signal = {
        "top_stocks": [
            {"code": "300831", "score": 36.04, "rank": 1},
            {"code": "000608", "score": 8.68, "rank": 2},
        ]
    }
    attr = extract_factor_attribution(trades, signal)
    assert "300831" in attr
    assert attr["300831"]["score"] == 36.04
    assert attr["300831"]["rank"] == 1
    print("PASS: test_factor_attribution")


# === Test 5: 胜率统计 ===
def test_win_rate():
    """计算胜率"""
    from daily_review import calc_win_rate
    pnl_list = [100, -50, 200, -30, 150]
    wr = calc_win_rate(pnl_list)
    assert wr["win_count"] == 3
    assert wr["loss_count"] == 2
    assert abs(wr["win_rate"] - 60.0) < 0.01
    assert wr["avg_win"] == 150.0
    assert wr["avg_loss"] == -40.0
    print("PASS: test_win_rate")


# === Test 6: 复盘报告生成 ===
def test_generate_review_report():
    """生成完整复盘报告"""
    from daily_review import generate_review
    account = {
        "cash": 11907.0,
        "positions": {
            "300831": {"qty": 1600, "cost_price": 20.92, "name": "300831"},
        },
        "trades": [
            {"action": "BUY", "code": "300831", "score": 36.04, "reason": "评分最高", "price": 20.92}
        ],
    }
    prices = {"300831": 21.50}
    benchmark_ret = 0.5
    signal = {"top_stocks": [{"code": "300831", "score": 36.04, "rank": 1}]}

    report = generate_review(account, prices, benchmark_ret, signal)
    assert "date" in report
    assert "portfolio" in report
    assert "benchmark_return_pct" in report
    assert "alpha_pct" in report
    assert "positions" in report
    assert report["positions"][0]["code"] == "300831"
    print("PASS: test_generate_review_report")


if __name__ == "__main__":
    tests = [
        test_calculate_pnl,
        test_calculate_pnl_loss,
        test_portfolio_summary,
        test_benchmark_return,
        test_factor_attribution,
        test_win_rate,
        test_generate_review_report,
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
