"""
test_multifactor_v2.py - 多因子合成优化
============================================================
思路: 不只用负IC因子(低换手), 加入正IC的趋势/质量因子互补。
目标: Sharpe > 0.6, 年化 > 10%, MaxDD < -20%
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

print(SEP)
print("  MULTI-FACTOR V2 OPTIMIZATION")
print(SEP)

# Load
print("\n[1] Loading ...")
df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

df = RegimeDetector().classify(df)

# Liquidity filter
avg_amt = df.groupby('ts_code')['amount'].mean()
q20 = avg_amt.quantile(0.20)
df = df[df['ts_code'].isin(avg_amt[avg_amt > q20].index)].copy()
print(f"  {df['ts_code'].nunique()} stocks (after liquidity filter)")

# Compute all factors
print("[2] Computing factors ...")
for name in list_factors():
    try:
        df[name] = get_factor(name).compute(df)
    except:
        pass

# IC analysis
print("[3] IC analysis ...")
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

# ============================================================
# Strategy definitions
# ============================================================
strategies = {}

# S1: Pure negative IC (current best)
strategies['S1_NegIC'] = {
    'factors': ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change'],
    'direction': [-1, -1, -1, -1],  # -1 = buy low values
}

# S2: NegIC + Momentum quality
strategies['S2_NegIC+Quality'] = {
    'factors': ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change',
                'rolling_sharpe_60', 'return_consistency'],
    'direction': [-1, -1, -1, -1, 1, 1],
}

# S3: NegIC + Mean Reversion
strategies['S3_NegIC+MR'] = {
    'factors': ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change',
                'rsi_14', 'bollinger_pos', 'price_reversal_5'],
    'direction': [-1, -1, -1, -1, 1, 1, 1],
}

# S4: NegIC + Trend
strategies['S4_NegIC+Trend'] = {
    'factors': ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change',
                'momentum_120', 'trend_strength'],
    'direction': [-1, -1, -1, -1, 1, 1],
}

# S5: Full multi-factor (6 categories)
strategies['S5_Full6Cat'] = {
    'factors': ['turnover_rate', 'volume_ratio',  # 流动性(负IC)
                'rolling_sharpe_60', 'return_consistency',  # 质量
                'rsi_14', 'bollinger_pos',  # 均值回归
                'momentum_120',  # 动量
                'smart_money_flow',  # 量价
                'dist_52w_high'],  # 距离
    'direction': [-1, -1, 1, 1, 1, 1, 1, 1, -1],
}

# S6: IC-weighted (use actual IC as weight)
top_factors = sorted(ic_results.items(), key=lambda x: abs(x[1]['mean_ic']), reverse=True)[:10]
strategies['S6_IC_Weighted'] = {
    'factors': [x[0] for x in top_factors],
    'direction': [1 if x[1]['mean_ic'] > 0 else -1 for x in top_factors],
}

# Market benchmark
market_daily = df.groupby('trade_date')['next_return'].mean()
market_eq = (1 + market_daily.dropna()).cumprod()
mkt_ann = (market_eq.iloc[-1] ** (252/len(market_eq)) - 1)
mkt_vol = market_daily.std() * np.sqrt(252)
mkt_sharpe = mkt_ann / mkt_vol if mkt_vol > 0 else 0
mkt_mdd = ((market_eq / market_eq.expanding().max()) - 1).min()

# ============================================================
# Run all strategies
# ============================================================
print(f"\n[4] Running {len(strategies)} strategies ...")
results = {}
equity_curves = {}

for name, cfg in strategies.items():
    try:
        factors = cfg['factors']
        directions = cfg['direction']

        comp = pd.Series(0.0, index=df.index)
        cnt = 0
        for f, d in zip(factors, directions):
            if f not in df.columns: continue
            val = d * df[f]
            z = val.groupby(df['trade_date']).transform(lambda x: (x - x.mean()) / (x.std() + 1e-10))
            comp += z.fillna(0)
            cnt += 1

        if cnt == 0: continue

        df[f'comp_{name}'] = comp / cnt
        n = min(100, df['ts_code'].nunique())
        bt = RealisticBacktester(
            initial_cash=1_000_000, top_n=n, rebalance_freq='W',
            regime_filter=True, cash_regimes=['high_vol'],
        )
        r = bt.run(df, f'comp_{name}')
        results[name] = r['summary']
        equity_curves[name] = r['equity']

        s = r['summary']
        if s:
            print(f"  {name:<25} Sharpe={s.get('sharpe',0):>7.3f}  Annual={s.get('annual_return',0)*100:>6.1f}%  MaxDD={s.get('max_drawdown',0)*100:>6.1f}%  WinRate={s.get('win_rate',0)*100:>5.1f}%")
    except Exception as e:
        print(f"  {name:<25} ERR: {e}")

# ============================================================
# Results table
# ============================================================
print(f"\n{SEP}")
print("  FINAL COMPARISON")
print(SEP)
print(f"\n  {'Strategy':<25} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'WinRate':>8} {'Excess':>8}")
print(f"  {'-'*70}")
for name, s in sorted(results.items(), key=lambda x: x[1].get('sharpe', -999), reverse=True):
    if s:
        excess = s.get('annual_return', 0) - mkt_ann
        print(f"  {name:<25} {s.get('sharpe',0):>8.3f} {s.get('annual_return',0)*100:>7.1f}% {s.get('max_drawdown',0)*100:>7.1f}% {s.get('win_rate',0)*100:>7.1f}% {excess*100:>+7.1f}%")
print(f"  {'Market Benchmark':<25} {mkt_sharpe:>8.3f} {mkt_ann*100:>7.1f}% {mkt_mdd*100:>7.1f}%")

# ============================================================
# Chart: Equity comparison
# ============================================================
fig, axes = plt.subplots(2, 1, figsize=(14, 10))

ax = axes[0]
colors = plt.cm.Set1(np.linspace(0, 1, len(equity_curves)))
for i, (name, eq) in enumerate(equity_curves.items()):
    if eq is not None and not eq.empty:
        lw = 2 if 'S5' in name or 'S6' in name else 1
        ax.plot(eq.index, eq.values, label=name, color=colors[i], linewidth=lw, alpha=0.8)
ax.plot(market_eq.index, market_eq.values, label='Market', color='black', linewidth=1.5, alpha=0.5)
ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=0.5)
ax.set_title('Multi-Factor Strategy Comparison (Liquidity Filtered)', fontsize=13, fontweight='bold')
ax.set_ylabel('Portfolio Value')
ax.legend(fontsize=8, loc='upper left')

# Chart 2: Sharpe comparison bar
ax2 = axes[1]
names_sorted = sorted(results.keys(), key=lambda x: results[x].get('sharpe', -999), reverse=True)
sharpes = [results[n].get('sharpe', 0) for n in names_sorted]
colors_bar = ['#2ecc71' if s > 0 else '#e74c3c' for s in sharpes]
ax2.barh(names_sorted, sharpes, color=colors_bar, height=0.6)
ax2.axvline(x=0, color='gray', linewidth=0.8)
ax2.axvline(x=mkt_sharpe, color='black', linestyle='--', linewidth=1, label=f'Market Sharpe ({mkt_sharpe:.3f})')
ax2.set_title('Sharpe Ratio Comparison', fontsize=13, fontweight='bold')
ax2.set_xlabel('Sharpe Ratio')
ax2.legend()

plt.tight_layout()
fig.savefig(CHART_DIR / "multifactor_v2.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"\n  Chart: reports/charts/multifactor_v2.png")
