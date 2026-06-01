"""
test_full_market.py - 全市场回测 (优化版, 只算需要的因子)
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from config import REPORT_DIR
from data.loader import load_data
from regime.regime_detector import RegimeDetector
from backtest.realistic_backtest import RealisticBacktester

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white", "axes.grid": True, "grid.alpha": 0.3})

SEP = "=" * 80

print(SEP)
print("  FULL MARKET BACKTEST")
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
n_stocks_raw = df['ts_code'].nunique()
print(f"  {n_stocks_raw} stocks, {df['trade_date'].nunique()} days")

# Regime
print("[2] Regime ...")
df = RegimeDetector().classify(df)

# Only compute the 4 factors we need
print("[3] Computing 4 factors ...")
df['turnover_rate'] = df.groupby('ts_code')['vol'].transform(lambda s: s / s.rolling(20).mean())
df['volume_ratio'] = df.groupby('ts_code')['vol'].transform(lambda s: s / s.rolling(5).mean())
df['volume_trend'] = df.groupby('ts_code')['vol'].transform(lambda s: s.rolling(5).mean() / s.rolling(20).mean())
df['amount_change'] = df.groupby('ts_code')['amount'].transform(lambda s: s.pct_change(5))

# Liquidity filter
print("[4] Liquidity filter ...")
avg_amt = df.groupby('ts_code')['amount'].mean()
q20 = avg_amt.quantile(0.20)
df = df[df['ts_code'].isin(avg_amt[avg_amt > q20].index)].copy()
n_stocks = df['ts_code'].nunique()
print(f"  {n_stocks_raw} -> {n_stocks} stocks")

# Composite
neg_factors = ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change']
comp = pd.Series(0.0, index=df.index)
cnt = 0
for f in neg_factors:
    z = df.groupby('trade_date')[f].transform(lambda x: -(x - x.mean()) / (x.std() + 1e-10))
    comp += z.fillna(0)
    cnt += 1
df['comp'] = comp / cnt

# Market benchmark
market_daily = df.groupby('trade_date')['next_return'].mean()
market_eq = (1 + market_daily.dropna()).cumprod()
mkt_ann = (market_eq.iloc[-1] ** (252/len(market_eq)) - 1)
mkt_vol = market_daily.std() * np.sqrt(252)
mkt_sharpe = mkt_ann / mkt_vol if mkt_vol > 0 else 0
mkt_mdd = ((market_eq / market_eq.expanding().max()) - 1).min()

# Test matrix
print(f"\n[5] Running backtests on {n_stocks} stocks ...")
print(f"\n  {'Config':<35} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'WinRate':>8}")
print(f"  {'-'*75}")

results = {}
equity_curves = {}

configs = [
    (500, 'Q', False, "Top500 Quarterly"),
    (500, 'Q', True,  "Top500 Q+HV"),
    (1000, 'Q', False, "Top1000 Quarterly"),
    (1500, 'Q', False, "Top1500 Quarterly"),
    (500, 'M', False, "Top500 Monthly"),
    (1000, 'M', False, "Top1000 Monthly"),
    (300, 'Q', False, "Top300 Quarterly"),
    (800, 'Q', False, "Top800 Quarterly"),
]

for top_n, freq, reg, name in configs:
    if top_n > n_stocks:
        continue
    try:
        bt = RealisticBacktester(
            initial_cash=1_000_000, top_n=top_n, rebalance_freq=freq,
            regime_filter=reg, cash_regimes=['high_vol'],
        )
        r = bt.run(df, 'comp')
        s = r['summary']
        results[name] = s
        equity_curves[name] = r['equity']
        print(f"  {name:<35} {s.get('sharpe',0):>8.3f} {s.get('annual_return',0)*100:>7.1f}% {s.get('max_drawdown',0)*100:>7.1f}% {s.get('win_rate',0)*100:>7.1f}%")
    except Exception as e:
        print(f"  {name:<35} ERR: {e}")

print(f"  {'Market Benchmark':<35} {mkt_sharpe:>8.3f} {mkt_ann*100:>7.1f}% {mkt_mdd*100:>7.1f}%")

# Chart
fig, ax = plt.subplots(figsize=(14, 6))
colors = plt.cm.Set1(np.linspace(0, 1, len(equity_curves)))
for i, (name, eq) in enumerate(equity_curves.items()):
    if eq is not None and not eq.empty:
        ax.plot(eq.index, eq.values, label=name, color=colors[i], linewidth=1.2, alpha=0.8)
ax.plot(market_eq.index, market_eq.values, label='Market', color='black', linewidth=2, alpha=0.5)
ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=0.5)
ax.set_title(f'Full Market ({n_stocks} stocks)', fontsize=14, fontweight='bold')
ax.set_ylabel('Portfolio Value')
ax.legend(fontsize=9, loc='upper left')
plt.tight_layout()
fig.savefig(CHART_DIR / "full_market_backtest.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"\n  Chart: reports/charts/full_market_backtest.png")
