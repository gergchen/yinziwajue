"""
test_final_correct.py - 正确的优化流程
============================================================
关键修正: Regime 在全量数据(792只)上计算, 再过滤股票
============================================================
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from config import REPORT_DIR
from data.loader import load_data
from factors.factory import list_factors, get_factor
from evaluation.ic import calc_daily_ic_series, calc_ic_stats
from regime.regime_detector import RegimeDetector
from backtest.realistic_backtest import RealisticBacktester

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white", "axes.grid": True, "grid.alpha": 0.3})

SEP = "=" * 80
neg_factors = ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change']

def build_comp(df, extra_factors=None, extra_directions=None):
    comp = pd.Series(0.0, index=df.index)
    cnt = 0
    factors = list(neg_factors)
    directions = [-1] * len(neg_factors)
    if extra_factors:
        factors.extend(extra_factors)
        directions.extend(extra_directions or [1] * len(extra_factors))
    for f, d in zip(factors, directions):
        if f not in df.columns: continue
        val = d * df[f]
        z = val.groupby(df['trade_date']).transform(lambda x: (x - x.mean()) / (x.std() + 1e-10))
        comp += z.fillna(0)
        cnt += 1
    return comp / max(cnt, 1)

print(SEP)
print("  FINAL OPTIMIZED PIPELINE (Correct Order)")
print(SEP)

# 1. Load FULL data
print("\n[1] Loading full data ...")
df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)
print(f"  {df['ts_code'].nunique()} stocks, {df['trade_date'].nunique()} days")

# 2. Regime on FULL data (critical!)
print("[2] Regime detection on FULL data ...")
df = RegimeDetector().classify(df)
regime_dist = df.groupby('trade_date')['regime'].first().value_counts()
print(f"  {regime_dist.to_dict()}")

# 3. Compute factors on FULL data
print("[3] Computing factors on FULL data ...")
for name in list_factors():
    try: df[name] = get_factor(name).compute(df)
    except: pass

# 4. Liquidity filter (AFTER regime + factor computation)
print("[4] Liquidity filter ...")
avg_amt = df.groupby('ts_code')['amount'].mean()
q20 = avg_amt.quantile(0.20)
df_liq = df[df['ts_code'].isin(avg_amt[avg_amt > q20].index)].copy()
print(f"  {df['ts_code'].nunique()} -> {df_liq['ts_code'].nunique()} stocks")

# Market benchmark (from full data)
market_daily = df.groupby('trade_date')['next_return'].mean()
market_eq = (1 + market_daily.dropna()).cumprod()
mkt_ann = (market_eq.iloc[-1] ** (252/len(market_eq)) - 1)
mkt_vol = market_daily.std() * np.sqrt(252)
mkt_sharpe = mkt_ann / mkt_vol if mkt_vol > 0 else 0
mkt_mdd = ((market_eq / market_eq.expanding().max()) - 1).min()

# ============================================================
# Run strategies
# ============================================================
print(f"\n[5] Running strategies ...")
results = {}
equity_curves = {}

configs = [
    ("S1_NegIC",           neg_factors, [-1]*4, 100),
    ("S2_NegIC+Quality",   neg_factors + ['rolling_sharpe_60', 'return_consistency'], [-1]*4 + [1, 1], 100),
    ("S3_NegIC+Trend",     neg_factors + ['momentum_120', 'trend_strength'], [-1]*4 + [1, 1], 100),
    ("S4_Full6Cat",        neg_factors + ['rolling_sharpe_60', 'rsi_14', 'momentum_120', 'smart_money_flow', 'dist_52w_high'], [-1]*4 + [1, 1, 1, 1, -1], 100),
    ("S5_Wide_Top150",     neg_factors, [-1]*4, 150),
    ("S6_Wide_Top200",     neg_factors, [-1]*4, 200),
]

for name, factors, directions, top_n in configs:
    try:
        comp = build_comp(df_liq, extra_factors=factors[4:] if len(factors) > 4 else None,
                         extra_directions=directions[4:] if len(directions) > 4 else None)
        df_liq[f'comp_{name}'] = comp

        bt = RealisticBacktester(
            initial_cash=1_000_000, top_n=top_n, rebalance_freq='W',
            regime_filter=True, cash_regimes=['high_vol'],
        )
        r = bt.run(df_liq, f'comp_{name}')
        results[name] = r['summary']
        equity_curves[name] = r['equity']

        s = r['summary']
        if s:
            print(f"  {name:<25} Top{top_n:<4} Sharpe={s.get('sharpe',0):>7.3f}  Annual={s.get('annual_return',0)*100:>6.1f}%  MaxDD={s.get('max_drawdown',0)*100:>6.1f}%  WinRate={s.get('win_rate',0)*100:>5.1f}%")
    except Exception as e:
        print(f"  {name:<25} ERR: {e}")

# ============================================================
# Final table
# ============================================================
print(f"\n{SEP}")
print("  FINAL RESULTS")
print(SEP)
print(f"\n  {'Strategy':<25} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'WinRate':>8}")
print(f"  {'-'*60}")
for name, s in sorted(results.items(), key=lambda x: x[1].get('sharpe', -999), reverse=True):
    if s:
        print(f"  {name:<25} {s.get('sharpe',0):>8.3f} {s.get('annual_return',0)*100:>7.1f}% {s.get('max_drawdown',0)*100:>7.1f}% {s.get('win_rate',0)*100:>7.1f}%")
print(f"  {'Market Benchmark':<25} {mkt_sharpe:>8.3f} {mkt_ann*100:>7.1f}% {mkt_mdd*100:>7.1f}%")

# Chart
fig, ax = plt.subplots(figsize=(14, 6))
colors = plt.cm.Set1(np.linspace(0, 1, len(equity_curves)))
for i, (name, eq) in enumerate(equity_curves.items()):
    if eq is not None and not eq.empty:
        ax.plot(eq.index, eq.values, label=name, color=colors[i], linewidth=1.5, alpha=0.8)
ax.plot(market_eq.index, market_eq.values, label='Market', color='black', linewidth=1.5, alpha=0.5)
ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=0.5)
ax.set_title('Final Optimized Strategies (Correct Pipeline)', fontsize=14, fontweight='bold')
ax.set_ylabel('Portfolio Value')
ax.legend(fontsize=9)
plt.tight_layout()
fig.savefig(CHART_DIR / "final_optimized.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"\n  Chart: reports/charts/final_optimized.png")
