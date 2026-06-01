"""
空仓机制回测验证
============================================================
对比:
  A) 无空仓: 全程满仓做多
  B) 有空仓: bear/high_vol 时空仓
============================================================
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
from evaluation.ic import calc_daily_ic_series, calc_ic_stats
from regime.regime_detector import RegimeDetector
from backtest.realistic_backtest import RealisticBacktester

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white", "axes.grid": True, "grid.alpha": 0.3, "axes.unicode_minus": False})

SEP = "=" * 80

print(SEP)
print("  REGIME FILTER BACKTEST: Cash in Bear/HighVol")
print(SEP)

# Load
print("\n[1] Loading data ...")
df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)
print(f"  {df['ts_code'].nunique()} stocks, {df['trade_date'].nunique()} days")

# Regime
print("[2] Regime detection ...")
df = RegimeDetector().classify(df)
regime_dist = df.groupby('trade_date')['regime'].first().value_counts()
print(f"  {regime_dist.to_dict()}")

# Factors
print("[3] Computing factors ...")
for name in list_factors():
    try:
        df[name] = get_factor(name).compute(df)
    except:
        pass

# IC analysis
print("[4] IC analysis (to find best composite) ...")
ic_results = {}
for name in list_factors():
    if name not in df.columns:
        continue
    try:
        daily_ic = calc_daily_ic_series(df, name, 'next_return')
        if len(daily_ic) >= 30:
            stats = calc_ic_stats(daily_ic)
            ic_results[name] = stats
    except:
        pass

# Build composite factors to test
composites = {
    "NegIC_Volume": ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change'],
    "Defensive5": ['momentum_120', 'volatility_60', 'dist_52w_high', 'return_consistency', 'rolling_sharpe_60'],
    "Top5_IC": sorted(ic_results.items(), key=lambda x: abs(x[1]['mean_ic']), reverse=True)[:5],
}

# ============================================================
# Run backtests: with and without regime filter
# ============================================================
print(f"\n[5] Running backtests ...")
print(f"\n  {'Strategy':<25} {'Mode':<12} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'WinRate':>8} {'Cash%':>6}")
print(f"  {'-'*80}")

results = {}

for strat_name, factors in composites.items():
    if isinstance(factors, list) and len(factors) > 0 and isinstance(factors[0], tuple):
        factor_list = [x[0] for x in factors]
    else:
        factor_list = [f for f in factors if f in df.columns]

    if not factor_list:
        continue

    # Build composite
    df_copy = df.copy()
    composite = pd.Series(0.0, index=df_copy.index)
    valid = 0
    for col in factor_list:
        if col not in df_copy.columns:
            continue
        z = df_copy.groupby('trade_date')[col].transform(lambda x: (x - x.mean()) / (x.std() + 1e-10))
        composite += z.fillna(0)
        valid += 1
    if valid == 0:
        continue
    df_copy['composite'] = composite / valid

    for mode, regime_flag in [("No Filter", False), ("With Filter", True)]:
        bt = RealisticBacktester(
            initial_cash=1_000_000, top_n=30, rebalance_freq='M',
            regime_filter=regime_flag, cash_regimes=["bear", "high_vol"],
        )
        result = bt.run(df_copy, 'composite')
        s = result['summary']
        if s:
            cash_pct = s.get('cash_ratio', 0) * 100
            key = f"{strat_name}_{mode}"
            results[key] = result
            print(f"  {strat_name:<25} {mode:<12} {s.get('sharpe',0):>8.3f} {s.get('annual_return',0):>8.1%} {s.get('max_drawdown',0):>8.1%} {s.get('win_rate',0):>8.1%} {cash_pct:>5.1f}%")

# ============================================================
# Chart: Equity comparison
# ============================================================
print(f"\n[6] Generating charts ...")

fig, axes = plt.subplots(2, 1, figsize=(14, 10))

# Chart 1: Equity curves
ax = axes[0]
for key, result in results.items():
    eq = result['equity']
    ax.plot(eq.index, eq.values, label=key, linewidth=1.2)
ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=0.5)
ax.set_title('Equity Curves: With vs Without Regime Filter', fontsize=13, fontweight='bold')
ax.set_ylabel('Portfolio Value')
ax.legend(fontsize=9)

# Chart 2: Regime timeline
ax2 = axes[1]
regime_colors = {'bull': '#2ecc71', 'bear': '#e74c3c', 'sideways': '#f39c12', 'high_vol': '#9b59b6'}
regime_by_date = df.groupby('trade_date')['regime'].first()
for date, regime in regime_by_date.items():
    ax2.axvspan(date, date + pd.Timedelta(days=1), color=regime_colors.get(regime, 'gray'), alpha=0.3)
from matplotlib.patches import Patch
legend_elements = [Patch(facecolor=c, alpha=0.5, label=r) for r, c in regime_colors.items()]
ax2.legend(handles=legend_elements, loc='upper left', fontsize=9)
ax2.set_title('Market Regime (Cash in Bear + High Vol)', fontsize=13, fontweight='bold')
ax2.set_xlabel('Date')

plt.tight_layout()
fig.savefig(CHART_DIR / "regime_filter_comparison.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> regime_filter_comparison.png")

# ============================================================
# Summary
# ============================================================
print(f"\n{SEP}")
print("  IMPROVEMENT SUMMARY")
print(SEP)

for strat_name in composites:
    no_filter = results.get(f"{strat_name}_No Filter", {}).get('summary', {})
    with_filter = results.get(f"{strat_name}_With Filter", {}).get('summary', {})
    if no_filter and with_filter:
        s_before = no_filter.get('sharpe', 0)
        s_after = with_filter.get('sharpe', 0)
        r_before = no_filter.get('annual_return', 0)
        r_after = with_filter.get('annual_return', 0)
        dd_before = no_filter.get('max_drawdown', 0)
        dd_after = with_filter.get('max_drawdown', 0)
        print(f"\n  {strat_name}:")
        print(f"    Sharpe:  {s_before:>7.3f} -> {s_after:>7.3f}  (improvement: {s_after - s_before:+.3f})")
        print(f"    Annual:  {r_before:>7.1%} -> {r_after:>7.1%}  (improvement: {r_after - r_before:+.1%})")
        print(f"    MaxDD:   {dd_before:>7.1%} -> {dd_after:>7.1%}  (improvement: {dd_after - dd_before:+.1%})")
