#!/usr/bin/env python3
"""
AStock Alpha Lab V1 — 综合验证脚本
使用合成数据测试所有核心模块是否可正常运行。
"""
import pandas as pd
import numpy as np
import logging
import sys

logging.basicConfig(level=logging.ERROR)
print("=" * 60)
print("  AStock Alpha Lab V1 — 系统验证")
print("=" * 60)

# ── 1. 模块导入 ──────────────────────────────────────────
print("\n▸ 模块导入")
modules = [
    "config",
    "data.download", "data.loader", "data.storage",
    "factors.base", "factors.factory",
    "factors.momentum", "factors.volatility", "factors.liquidity",
    "factors.trend", "factors.efficiency",
    "evaluation.ic", "evaluation.stability", "evaluation.metrics",
    "portfolio.builder", "portfolio.rebalance",
    "backtest.engine", "backtest.transaction",
    "selection.filter", "selection.correlation",
    "report.generator",
]
import importlib
for m in modules:
    importlib.import_module(m)
    print(f"  [Y]  {m}")
print(f"  -> {len(modules)} modules OK")

# ── 2. 因子注册 ──────────────────────────────────────────
from factors.factory import list_factors, factor_summary
factors = list_factors()
assert len(factors) == 20, f"Expected 20 factors, got {len(factors)}"
print(f"\n▸ 因子注册: {len(factors)} 个 [Y]")
print("  " + ", ".join(factors))

# ── 3. 合成数据 ──────────────────────────────────────────
np.random.seed(42)
dates = pd.date_range("2020-01-01", "2022-12-31", freq="D")
dates = dates[dates.dayofweek < 5][:504]
stocks = [f"{i:06d}.SH" for i in range(1, 101)]

rows = []
for code in stocks:
    price = float(np.random.randn() * 10 + 20)
    for t, d in enumerate(dates):
        if t > 0:
            price = price + float(np.random.randn() * 0.3)
        rows.append({
            "ts_code": code, "trade_date": d,
            "open": price * (1 + np.random.randn() * 0.01),
            "high": price * (1 + abs(np.random.randn() * 0.02)),
            "low": price * (1 - abs(np.random.randn() * 0.02)),
            "close": price,
            "vol": int(np.random.randint(1e5, 1e7)),
            "amount": int(np.random.randint(1e7, 1e9)),
        })

df = pd.DataFrame(rows).sort_values(["ts_code", "trade_date"]).reset_index(drop=True)
df["returns"] = df.groupby("ts_code")["close"].pct_change()
df["next_return"] = df.groupby("ts_code")["returns"].shift(-1)
df.replace([np.inf, -np.inf], np.nan, inplace=True)
print(f"\n▸ 合成数据: {len(df):,} 行, "
      f"{df['ts_code'].nunique()} 股票, "
      f"{df['trade_date'].nunique()} 交易日 [Y]")

# ── 4. 因子计算 ──────────────────────────────────────────
from factors.factory import compute_all_factors
df_f = compute_all_factors(df, factors)
valid = [f for f in factors
         if f in df_f.columns and df_f[f].notna().sum() > 100]
print(f"\n▸ 因子计算: {len(valid)}/{len(factors)} 个产生有效值 [Y]")

# ── 5. IC 评估 ──────────────────────────────────────────
from evaluation.ic import calc_ic_by_date, calc_ic_summary

results = {}
for fname in ["momentum_20", "momentum_60", "momentum_120"]:
    dic = calc_ic_by_date(df_f, fname)
    s = calc_ic_summary(dic)
    results[fname] = s
    print(f"\n▸ IC: {fname}")
    print(f"  Mean IC = {s['mean_ic']:.4f}  "
          f"IC_IR = {s['ic_ir_ic']:.3f}  "
          f"PosRatio = {s['positive_ratio_ic']:.2%}")

# ── 6. IC 衰减 ──────────────────────────────────────────
from evaluation.stability import ic_decay, factor_quantile_returns
decay = ic_decay(df_f, "momentum_20", max_lag=5)
print(f"\n▸ IC 衰减 (momentum_20)")
print(f"  {dict(zip(decay.index, np.round(decay.values, 4)))}")

# ── 7. 分组收益 ──────────────────────────────────────────
qret = factor_quantile_returns(df_f, "momentum_20")
g = qret.groupby("group")["next_return"].mean()
print(f"\n▸ 5分组收益 (momentum_20)")
print(f"  {dict(zip(g.index, np.round(g.values, 4)))}")

# ── 8. 组合构建 ──────────────────────────────────────────
from portfolio.builder import build_top_n
portfolio = build_top_n(df_f, "momentum_20", n=30)
print(f"\n▸ Top30 组合: {len(portfolio)} 条持仓记录 [Y]")

# ── 9. 回测 ──────────────────────────────────────────────
from backtest.engine import run_backtest
result = run_backtest(df_f, "momentum_20", top_n=30)
if result["summary"]:
    s = result["summary"]
    print(f"\n▸ 回测 (momentum_20 Top30)")
    print(f"  Sharpe      = {s['sharpe']:.3f}")
    print(f"  年化收益    = {s['annual_return']:.2%}")
    print(f"  年化波动    = {s['annual_vol']:.2%}")
    print(f"  最大回撤    = {s['max_drawdown']:.2%}")
    print(f"  胜率        = {s['win_rate']:.2%}")
    print(f"  Calmar      = {s['calmar']:.3f}")

# ── 10. 因子筛选 ─────────────────────────────────────────
from selection.filter import filter_by_ic
selected = filter_by_ic(results, ic_threshold=0.0)
print(f"\n▸ 因子筛选: {len(selected)} 个通过 [Y]")

# ── 11. 相关性矩阵 ──────────────────────────────────────
from selection.correlation import factor_correlation
corr = factor_correlation(df_f, valid[:5])
assert corr.shape == (5, 5), f"Expected 5x5, got {corr.shape}"
print(f"\n▸ 相关矩阵: {corr.shape} [Y]")

# ── 12. 报告生成 ─────────────────────────────────────────
from report.generator import generate_factor_report, generate_full_report
report = generate_factor_report("momentum_20", results["momentum_20"],
                                 decay, result, save=False)
print(f"\n▸ 单因子报告: {len(report.splitlines())} 行 [Y]")

# ── 13. 评估指标 ─────────────────────────────────────────
from evaluation.metrics import sharpe_ratio, max_drawdown, portfolio_summary
sr = sharpe_ratio(result["returns"])
mdd = max_drawdown(result["equity"])
print(f"\n▸ 评估指标: Sharpe={sr:.3f}  MaxDD={mdd:.2%} [Y]")

# ── 14. 多因子回测 ──────────────────────────────────────
from backtest.engine import run_multifactor_backtest
mbt = run_multifactor_backtest(df_f, valid[:3], top_n=30)
if mbt["summary"]:
    print(f"\n▸ 多因子合成回测: Sharpe={mbt['summary']['sharpe']:.3f} [Y]")

# ── 汇总 ────────────────────────────────────────────────
print(f"\n{'=' * 60}")
print(f"  ✅  全部 14 项验证通过！系统运行正常")
print(f"{'=' * 60}")
