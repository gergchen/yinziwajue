"""
run_fixed.py - 修复版全流程验证
============================================================
修复内容:
  1. Regime Detector: groupby防污染 + 市场指数判断
  2. IC计算: 逐日截面 + t-test
  3. 数据: 792只A股, 62万行
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

from config import REPORT_DIR
from data.loader import load_data
from factors.factory import list_factors, get_factor
from evaluation.ic import calc_daily_ic_series, calc_ic_stats, calc_ic_decay
from regime.regime_detector import RegimeDetector
from backtest.walk_forward import WalkForwardEngine
from backtest.realistic_backtest import RealisticBacktester

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)

SEP = "=" * 80

# ============================================================
# 1. Load Data
# ============================================================
print(SEP)
print("  AStock Alpha Engine - FIXED PIPELINE")
print(SEP)

print("\n[1/8] Loading data ...")
df = load_data()
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

print(f"  {df['ts_code'].nunique()} stocks, {df['trade_date'].nunique()} days")
print(f"  {df['trade_date'].min().date()} ~ {df['trade_date'].max().date()}")
print(f"  {len(df):,} rows")

# ============================================================
# 2. Regime Detection (FIXED)
# ============================================================
print("\n[2/8] Regime Detection (FIXED: market index) ...")
regime_detector = RegimeDetector()
df = regime_detector.classify(df)

regime_summary = regime_detector.get_regime_summary(df)
for regime, info in sorted(regime_summary.items()):
    print(f"  {regime:<12} {info['count']:>5} days ({info['ratio']:.1%})")

current_regime = df.groupby('trade_date')['regime'].last().mode()[0]
print(f"  Current: {current_regime}")

# ============================================================
# 3. Factor Calculation
# ============================================================
print(f"\n[3/8] Computing {len(list_factors())} factors ...")
factor_names = list_factors()
for name in factor_names:
    try:
        factor = get_factor(name)
        df[name] = factor.compute(df)
    except Exception as e:
        print(f"  [ERR] {name}: {e}")

# ============================================================
# 4. IC Analysis (FIXED: daily cross-sectional)
# ============================================================
print("\n[4/8] IC Analysis (FIXED: daily cross-sectional) ...")
ic_results = {}

for name in factor_names:
    if name not in df.columns:
        continue
    try:
        daily_ic = calc_daily_ic_series(df, name, 'next_return')
        if len(daily_ic) < 30:
            continue
        stats = calc_ic_stats(daily_ic)
        ic_results[name] = stats
    except:
        pass

# Print significant factors
print(f"\n  {'Factor':<28} {'Mean IC':>8} {'Std IC':>8} {'IC_IR':>8} {'t-stat':>8} {'p-value':>10} {'Sig':>4}")
print(f"  {'-'*80}")

sig_factors = []
for name, stats in sorted(ic_results.items(), key=lambda x: abs(x[1]['mean_ic']), reverse=True):
    sig = "***" if stats['p_value'] < 0.001 else "**" if stats['p_value'] < 0.01 else "*" if stats['p_value'] < 0.05 else ""
    print(f"  {name:<28} {stats['mean_ic']:>8.4f} {stats['std_ic']:>8.4f} {stats['ic_ir']:>8.3f} {stats['t_stat']:>8.2f} {stats['p_value']:>10.4f} {sig:>4}")
    if stats['p_value'] < 0.05:
        sig_factors.append(name)

print(f"\n  Significant factors (p<0.05): {len(sig_factors)}/{len(ic_results)}")

# ============================================================
# 5. Health Score + Walk-Forward
# ============================================================
print("\n[5/8] Health Score + Walk-Forward ...")
from evaluation.factor_health import FactorHealth
health_engine = FactorHealth()
health_scores = {}
wf_engine = WalkForwardEngine(train_size=120, test_size=30)

for name in factor_names:
    if name not in df.columns:
        continue
    try:
        daily_ic = calc_daily_ic_series(df, name, 'next_return')
        rolling_ic = daily_ic.rolling(20, min_periods=10).mean().dropna()
        score = health_engine.score(rolling_ic=rolling_ic, ic_series=rolling_ic, turnover=0.2)

        try:
            wf_res = wf_engine.run(df, factor_name=name)
            if not wf_res.empty:
                drift = abs(wf_res['ic_train'].mean() - wf_res['ic_test'].mean())
                stability = 1 - wf_res['ic_test'].std()
                score = score * 0.7 + stability * 100 * 0.3
                if drift > 0.05:
                    score *= 0.8
        except:
            pass

        health_scores[name] = score
    except:
        health_scores[name] = 0

top_health = sorted(health_scores.items(), key=lambda x: x[1], reverse=True)[:10]
print("  Top 10 by Health Score:")
for name, score in top_health:
    print(f"    {name:<30} Score={score:.1f}")

# ============================================================
# 6. Multi-Strategy Backtest
# ============================================================
print(f"\n[6/8] Multi-Strategy Backtest (Top 30, Monthly) ...")

defensive_factors = ['momentum_120', 'volatility_60', 'dist_52w_high', 'return_consistency', 'rolling_sharpe_60']
defensive_factors = [f for f in defensive_factors if f in df.columns]

strategies = {
    "Defensive5": defensive_factors,
    "Top5_IC": sorted(ic_results.items(), key=lambda x: abs(x[1]['mean_ic']), reverse=True)[:5],
    "Top5_Health": [x[0] for x in top_health[:5]],
}

equity_curves = {}
bt_summaries = {}

for strat_name, factors in strategies.items():
    try:
        if isinstance(factors, list) and isinstance(factors[0], tuple):
            factor_list = [x[0] for x in factors]
        else:
            factor_list = [f for f in factors if f in df.columns]

        if not factor_list:
            continue

        df_copy = df.copy()
        composite = pd.Series(0.0, index=df_copy.index)
        valid = 0
        for col in factor_list:
            if col not in df_copy.columns:
                continue
            z = df_copy.groupby('trade_date')[col].transform(
                lambda x: (x - x.mean()) / (x.std() + 1e-10)
            )
            composite += z.fillna(0)
            valid += 1

        if valid == 0:
            continue

        df_copy['composite'] = composite / valid

        bt = RealisticBacktester(initial_cash=1_000_000, top_n=30, rebalance_freq='M')
        result = bt.run(df_copy, 'composite')

        if result and 'equity' in result:
            equity_curves[strat_name] = result['equity']
            bt_summaries[strat_name] = result['summary']
            s = result['summary']
            print(f"  {strat_name:<25} Sharpe={s.get('sharpe',0):>7.3f}  Annual={s.get('annual_return',0):>7.1%}  MaxDD={s.get('max_drawdown',0):>7.1%}  WinRate={s.get('win_rate',0):>6.1%}")
    except Exception as e:
        print(f"  {strat_name:<25}  ERR: {e}")

# ============================================================
# 7. Generate Charts
# ============================================================
print(f"\n[7/8] Generating charts ...")

# Chart 1: IC Comparison (fixed)
fig, ax = plt.subplots(figsize=(12, 10))
ic_sorted = sorted(ic_results.items(), key=lambda x: x[1]['mean_ic'])
names = [x[0] for x in ic_sorted]
values = [x[1]['mean_ic'] for x in ic_sorted]
colors = ['#e74c3c' if v < 0 else '#2ecc71' for v in values]
ax.barh(names, values, color=colors, height=0.7)
ax.axvline(x=0, color='gray', linewidth=0.8)
ax.set_title(f'{len(ic_results)} Factors IC (Daily Cross-Sectional, {df["ts_code"].nunique()} stocks)', fontsize=13, fontweight='bold')
ax.set_xlabel('Mean IC (daily cross-sectional)')
plt.tight_layout()
fig.savefig(CHART_DIR / "fixed_ic_all.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> fixed_ic_all.png")

# Chart 2: Equity curves
fig, ax = plt.subplots(figsize=(14, 6))
for i, (name, eq) in enumerate(equity_curves.items()):
    ax.plot(eq.index, eq.values, label=name, linewidth=1.5)
ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=0.5)
ax.set_title(f'Strategy Equity Curves ({df["ts_code"].nunique()} stocks, Realistic Cost)', fontsize=13, fontweight='bold')
ax.set_xlabel('Date')
ax.set_ylabel('Portfolio Value')
ax.legend(fontsize=10)
plt.tight_layout()
fig.savefig(CHART_DIR / "fixed_equity.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> fixed_equity.png")

# Chart 3: Regime timeline
fig, ax = plt.subplots(figsize=(14, 4))
regime_colors = {'bull': '#2ecc71', 'bear': '#e74c3c', 'sideways': '#f39c12', 'high_vol': '#9b59b6'}
regime_by_date = df.groupby('trade_date')['regime'].first()
for date, regime in regime_by_date.items():
    ax.axvspan(date, date + pd.Timedelta(days=1), color=regime_colors.get(regime, 'gray'), alpha=0.3)
market_price = df.groupby('trade_date')['close'].mean()
ax2 = ax.twinx()
ax2.plot(market_price.index, market_price.values, color='black', linewidth=0.8)
from matplotlib.patches import Patch
legend_elements = [Patch(facecolor=c, alpha=0.5, label=r) for r, c in regime_colors.items()]
ax.legend(handles=legend_elements, loc='upper left')
ax.set_title('Market Regime Timeline (FIXED: Market Index)', fontsize=13, fontweight='bold')
plt.tight_layout()
fig.savefig(CHART_DIR / "fixed_regime.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> fixed_regime.png")

# Chart 4: Health scores
fig, ax = plt.subplots(figsize=(12, 10))
h_sorted = sorted(health_scores.items(), key=lambda x: x[1], reverse=True)
h_names = [x[0] for x in h_sorted]
h_values = [x[1] for x in h_sorted]
colors = ['#2ecc71' if v > 60 else '#f39c12' if v > 40 else '#e74c3c' for v in h_values]
ax.barh(h_names, h_values, color=colors, height=0.7)
ax.axvline(x=60, color='green', linestyle='--', linewidth=1)
ax.set_title('Factor Health Scores (Fixed Pipeline)', fontsize=13, fontweight='bold')
ax.invert_yaxis()
plt.tight_layout()
fig.savefig(CHART_DIR / "fixed_health.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> fixed_health.png")

# ============================================================
# 8. Summary
# ============================================================
print(f"\n{SEP}")
print("  FIXED PIPELINE SUMMARY")
print(SEP)
print(f"\n  Data: {df['ts_code'].nunique()} stocks, {df['trade_date'].nunique()} days")
print(f"  Factors: {len(factor_names)} total, {len(sig_factors)} significant (p<0.05)")
print(f"  Regime: {current_regime}")
print(f"\n  Significant Factors:")
for name in sig_factors:
    s = ic_results[name]
    print(f"    {name:<30} IC={s['mean_ic']:>7.4f}  IC_IR={s['ic_ir']:>6.3f}  p={s['p_value']:.4f}")

print(f"\n  Strategy Results:")
for name, s in bt_summaries.items():
    print(f"    {name:<25} Sharpe={s.get('sharpe',0):>7.3f}  Annual={s.get('annual_return',0):>7.1%}  MaxDD={s.get('max_drawdown',0):>7.1%}")
