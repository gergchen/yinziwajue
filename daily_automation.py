# -*- coding: utf-8 -*-
"""
每日自动化流程
============================================================
P3 改进: 收盘后自动运行完整流程
============================================================
运行时间: 每日 15:30 (收盘后)
流程:
  1. 运行反馈闭环 (IC 评估 + 权重更新)
  2. 运行策略生成
  3. 生成订单
  4. 执行订单 (模拟)
  5. 生成报告
============================================================
"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
from datetime import datetime

from daily_feedback_loop import run_feedback_loop
import run_daily_strategy
from execution.auto_executor import executor

P = lambda *a, **kw: print(*a, **kw, flush=True)


def run_daily_automation():
    """运行每日自动化流程。"""
    P("=" * 70)
    P(f"  每日自动化流程  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    P("=" * 70)

    # 1. 反馈闭环
    P("\n" + "=" * 70)
    P("  阶段 1: 反馈闭环")
    P("=" * 70)
    try:
        health_report = run_feedback_loop()
        P("\n  [OK] 反馈闭环完成")
    except Exception as e:
        P(f"\n  [ERROR] 反馈闭环失败: {e}")
        health_report = None

    # 2. 策略生成
    P("\n" + "=" * 70)
    P("  阶段 2: 策略生成")
    P("=" * 70)
    try:
        exec(open('run_daily_strategy.py').read())
        P("\n  [OK] 策略生成完成")
    except Exception as e:
        P(f"\n  [ERROR] 策略生成失败: {e}")

    # 3. 生成订单
    P("\n" + "=" * 70)
    P("  阶段 3: 订单生成")
    P("=" * 70)
    try:
        orders = executor.generate_orders()
        P(f"\n  生成订单: {len(orders)} 笔")
        for order in orders:
            P(f"    {order['code']} {order['action']} {order['shares']}股 @ {order['price']:.2f}")
    except Exception as e:
        P(f"\n  [ERROR] 订单生成失败: {e}")
        orders = []

    # 4. 执行订单
    P("\n" + "=" * 70)
    P("  阶段 4: 订单执行")
    P("=" * 70)
    try:
        results = executor.execute_orders(orders)
        report = executor.generate_execution_report(orders, results)
        P(report)
    except Exception as e:
        P(f"\n  [ERROR] 订单执行失败: {e}")

    # 5. 完成
    P("\n" + "=" * 70)
    P("  每日自动化流程完成")
    P("=" * 70)


if __name__ == "__main__":
    run_daily_automation()

