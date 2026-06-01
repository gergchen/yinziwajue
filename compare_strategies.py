#!/usr/bin/env python3
"""
compare_strategies.py — 策略净值曲线叠加对比
======================================================
同时跑多个策略，画叠加净值曲线。
用法:  python compare_strategies.py
"""
import sys, json, io
from pathlib import Path

# 强制 UTF-8 输出，避免 Windows GBK 编码问题
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data.loader import load_data
from factors.factory import list_factors, get_factor
from config import HOLDING_COST
from live_trader import ShortTermTrader, get_trade_dates, FACTOR_DIRECTION

# ── 配置 ──
STRATEGIES = [
    {"name": "隔夜动量",   "factors": ["overnight_ret"],  "top_n": 30, "freq": "D"},
    {"name": "1日反转动量","factors": ["rev_1"],          "top_n": 50, "freq": "D"},
    {"name": "收盘强度",   "factors": ["close_position"], "top_n": 30, "freq": "D"},
    {"name": "日内动量",   "factors": ["intraday_mom"],   "top_n": 30, "freq": "D"},
    {"name": "流动性精选", "factors": ["amihud_5"],       "top_n": 50, "freq": "D"},
    {"name": "缩量反转",   "factors": ["rev_1","volume_shock"], "top_n": 30, "freq": "D"},
    {"name": "短线三因子", "factors": ["rev_1","overnight_ret","close_position"], "top_n": 30, "freq": "D"},
]

INITIAL_CASH = 1_000_000
OUTPUT_DIR = Path("reports")
OUTPUT_DIR.mkdir(exist_ok=True)


def run_strategy(name, factors, top_n, freq, df, factor_data):
    print(f"  -> {name} ... ", end="", flush=True)
    trader = ShortTermTrader(df, factor_data, top_n, factors, freq,
                             INITIAL_CASH, HOLDING_COST)
    while trader.step():
        pass
    eq = trader.get_equity_df()
    rets = eq["daily_return"].dropna() / 100
    sharpe = np.sqrt(252) * rets.mean() / (rets.std() + 1e-10)
    ann_ret = (eq["total_asset"].iloc[-1] / INITIAL_CASH) ** (252 / max(len(rets), 1)) - 1
    peak = INITIAL_CASH
    mdd = 0
    for v in eq["total_asset"]:
        if v > peak:
            peak = v
        mdd = min(mdd, (v - peak) / peak)
    print(f"Sharpe {sharpe:.2f}  年化 {ann_ret*100:.1f}%  DD {mdd*100:.1f}%  "
          f"交易 {len(trader.trades)}笔")
    return {
        "name": name,
        "equity": eq,
        "sharpe": sharpe,
        "ann_ret": ann_ret,
        "mdd": mdd,
        "n_trades": len(trader.trades),
        "final_value": eq["total_asset"].iloc[-1],
    }


def plot_comparison(results):
    """多策略净值叠加图 + 汇总表格"""
    colors = ["#2196F3", "#FF5722", "#4CAF50", "#FFC107",
              "#9C27B0", "#00BCD4", "#E91E63"]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 9),
                                    gridspec_kw={"height_ratios": [3, 1]})
    fig.patch.set_facecolor("#1a1a2e")

    # 主图: 净值曲线
    ax1.set_facecolor("#1a1a2e")
    for i, res in enumerate(results):
        eq = res["equity"]
        dates = pd.to_datetime(eq["date"])
        cum_ret = eq["cumulative_return"]
        ax1.plot(dates, cum_ret, color=colors[i % len(colors)],
                 linewidth=1.5, alpha=0.9,
                 label=f"{res['name']}  S={res['sharpe']:.2f}  R={res['ann_ret']*100:.0f}%")

    ax1.axhline(y=0, color="gray", linewidth=0.5, linestyle="--", alpha=0.5)
    ax1.set_ylabel("累计收益 %", color="white", fontsize=12)
    ax1.tick_params(colors="white")
    ax1.legend(loc="upper left", fontsize=9, facecolor="#1a1a2e",
               edgecolor="#333", labelcolor="white")
    ax1.grid(True, alpha=0.15, color="white")
    ax1.set_title("短线因子策略对比 - 848天日频轮动",
                  color="white", fontsize=14, fontweight="bold", pad=15)

    # 回撤图
    ax2.set_facecolor("#1a1a2e")
    for i, res in enumerate(results):
        eq = res["equity"]
        dates = pd.to_datetime(eq["date"])
        peak = eq["total_asset"].cummax()
        dd = (eq["total_asset"] - peak) / peak * 100
        ax2.fill_between(dates, dd, 0, color=colors[i % len(colors)],
                          alpha=0.3, linewidth=0)

    ax2.set_ylabel("回撤 %", color="white", fontsize=12)
    ax2.set_xlabel("日期", color="white", fontsize=12)
    ax2.tick_params(colors="white")
    ax2.grid(True, alpha=0.15, color="white")
    ax2.set_ylim(-60, 5)

    plt.tight_layout()
    path = OUTPUT_DIR / "strategy_comparison.png"
    plt.savefig(path, dpi=150, bbox_inches="tight", facecolor="#1a1a2e")
    print(f"\n  [图] 对比图已保存: {path}")
    plt.close()


def print_summary(results):
    """打印汇总表格"""
    print(f"\n{'='*75}")
    print(f"  策略对比汇总 (初始资金 {INITIAL_CASH/10000:.0f}万)")
    print(f"{'='*75}")
    print(f"  {'策略':<14} {'Sharpe':<8} {'年化':<10} {'MDD':<8} {'终值':<14} {'交易笔数':<10}")
    print(f"  {'-'*54}")
    for r in sorted(results, key=lambda x: x["sharpe"], reverse=True):
        fv = r["final_value"]
        if fv >= 1e8:
            fv_str = f"{fv/1e8:.1f}亿"
        elif fv >= 1e4:
            fv_str = f"{fv/1e4:.0f}万"
        else:
            fv_str = f"{fv:.0f}"
        print(f"  {r['name']:<14} {r['sharpe']:<8.2f} {r['ann_ret']*100:<9.1f}% "
              f"{r['mdd']*100:<7.1f}% {fv_str:<14} {r['n_trades']:<10}")
    print(f"{'='*75}")
    print(f"  ⚠ 回测年化为理想情况，真实预期打 2-3 折")
    print(f"  ⚠ 适合资金 < 50万，资金过大会被冲击成本吃掉")


def save_results(results):
    """保存汇总数据"""
    rows = []
    for r in results:
        rows.append({
            "strategy": r["name"],
            "sharpe": round(r["sharpe"], 3),
            "ann_ret_pct": round(r["ann_ret"] * 100, 1),
            "mdd_pct": round(r["mdd"] * 100, 1),
            "final_value": round(r["final_value"], 2),
            "n_trades": r["n_trades"],
        })
    df = pd.DataFrame(rows)
    path = OUTPUT_DIR / "comparison_summary.csv"
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"  [表] 汇总表: {path}")


def main():
    print(f"加载全市场数据 + 计算因子 ...")
    df = load_data(use_cache=True)
    df = df.replace([np.inf, -np.inf], np.nan)
    for col in ["returns", "next_return"]:
        if col not in df.columns:
            df[col] = df.groupby("ts_code")["close"].pct_change()
            if col == "next_return":
                df[col] = df.groupby("ts_code")["returns"].shift(-1)

    print(f"预计算因子 (共 {len(list_factors())} 个) ...")
    factor_data = {}
    for name in list_factors():
        try:
            factor_data[name] = get_factor(name).compute(df)
        except Exception as e:
            print(f"    跳过 {name}: {e}")

    print(f"\n开始 {len(STRATEGIES)} 个策略的完整模拟 ...\n")
    results = []
    for s in STRATEGIES:
        res = run_strategy(s["name"], s["factors"], s["top_n"], s["freq"],
                          df, factor_data)
        results.append(res)

    print_summary(results)
    plot_comparison(results)
    save_results(results)

    print(f"\n全部完成。文件在 {OUTPUT_DIR}/")
    print(f"   对比图: strategy_comparison.png")
    print(f"   汇总表: comparison_summary.csv")


if __name__ == "__main__":
    main()
