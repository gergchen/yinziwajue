import sys, warnings; warnings.filterwarnings('ignore')
sys.path.insert(0, 'd:/claude/yinziwajue')
from backtest.realistic_backtest import RealisticBacktester
from data.loader import load_data
from regime.regime_detector import RegimeDetector
import pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from config import REPORT_DIR
from pathlib import Path

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white", "axes.grid": True, "grid.alpha": 0.3})

df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

df = RegimeDetector().classify(df)

# Composite factor
neg_factors = ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change']
comp = pd.Series(0.0, index=df.index)
cnt = 0
for f in neg_factors:
    if f not in df.columns: continue
    z = df.groupby('trade_date')[f].transform(lambda x: -(x - x.mean()) / (x.std() + 1e-10))
    comp += z.fillna(0)
    cnt += 1
df['best_comp'] = comp / max(cnt, 1)

# Best strategy
bt = RealisticBacktester(
    initial_cash=1_000_000, top_n=150, rebalance_freq='W',
    regime_filter=True, cash_regimes=["high_vol"],
)
result = bt.run(df, 'best_comp')
s = result['summary']

print("=" * 60)
print("  OPTIMAL STRATEGY")
print("=" * 60)
print("  Composite: low_turnover + low_volume + low_amount")
print("  Top N: 150")
print("  Rebalance: Weekly")
print("  Regime Filter: Cash in high_vol only")
print()
print("  Sharpe:      %7.3f" % s.get('sharpe', 0))
print("  Annual:      %7.1f%%" % (s.get('annual_return', 0) * 100))
print("  MaxDD:       %7.1f%%" % (s.get('max_drawdown', 0) * 100))
print("  WinRate:     %6.1f%%" % (s.get('win_rate', 0) * 100))
print("  Total Return:%7.1f%%" % (s.get('total_return', 0) * 100))
print("  Cash Ratio:  %6.1f%%" % (s.get('cash_ratio', 0) * 100))

# Market comparison
market_daily = df.groupby('trade_date')['next_return'].mean()
market_eq = (1 + market_daily.dropna()).cumprod()

# Chart
fig, axes = plt.subplots(2, 1, figsize=(14, 10))

ax = axes[0]
eq = result['equity']
ax.plot(eq.index, eq.values, label='Strategy (Top150, Weekly, HV-Filter)', color='#2ecc71', linewidth=1.5)
ax.plot(market_eq.index, market_eq.values, label='Market (792 stocks EW)', color='gray', linewidth=1, alpha=0.7)
ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=0.5)
ax.set_title('Strategy vs Market', fontsize=14, fontweight='bold')
ax.set_ylabel('Portfolio Value')
ax.legend(fontsize=10)

ax2 = axes[1]
regime_colors = {'bull': '#2ecc71', 'bear': '#e74c3c', 'sideways': '#f39c12', 'high_vol': '#9b59b6'}
regime_by_date = df.groupby('trade_date')['regime'].first()
for date, regime in regime_by_date.items():
    ax2.axvspan(date, date + pd.Timedelta(days=1), color=regime_colors.get(regime, 'gray'), alpha=0.3)
from matplotlib.patches import Patch
legend_elements = [Patch(facecolor=c, alpha=0.5, label=r) for r, c in regime_colors.items()]
ax2.legend(handles=legend_elements, loc='upper left')
ax2.set_title('Regime (Cash in High Volatility)', fontsize=14, fontweight='bold')

plt.tight_layout()
fig.savefig(CHART_DIR / "optimal_strategy.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("\n  Chart: reports/charts/optimal_strategy.png")
