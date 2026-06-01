"""
test_short_term.py - 短线因子全市场回测 + IC分析 (优化版)
"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

for fname in font_manager.findSystemFonts():
    if 'msyh' in fname.lower() or 'simhei' in fname.lower():
        font_manager.fontManager.addfont(fname)
        plt.rcParams['font.sans-serif'] = [font_manager.FontProperties(fname=fname).get_name()]
        break
plt.rcParams['axes.unicode_minus'] = False

from config import REPORT_DIR
from data.loader import load_data
from regime.regime_detector import RegimeDetector
from backtest.realistic_backtest import RealisticBacktester

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white", "axes.grid": True, "grid.alpha": 0.3})

SEP = "=" * 80
P = lambda *a, **kw: print(*a, **kw, flush=True)

# ============================================================
# 1. Load Data
# ============================================================
P(SEP)
P("  SHORT-TERM FACTOR FULL MARKET TEST (OPTIMIZED)")
P(SEP)

P("\n[1] Loading ...")
t0 = time.time()
df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
if 'returns' not in df.columns:
    df['returns'] = df.groupby('ts_code')['close'].pct_change()
if 'next_return' not in df.columns:
    df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
n_raw = df['ts_code'].nunique()
P(f"  {n_raw} stocks, {df['trade_date'].nunique()} days ({time.time()-t0:.1f}s)")

# ============================================================
# 2. Liquidity Filter FIRST (reduce data size)
# ============================================================
P("\n[2] Liquidity filter ...")
avg_amt = df.groupby('ts_code')['amount'].mean()
q20 = avg_amt.quantile(0.20)
df = df[df['ts_code'].isin(avg_amt[avg_amt > q20].index)].copy()
n_stocks = df['ts_code'].nunique()
P(f"  {n_raw} -> {n_stocks} stocks")

# ============================================================
# 3. Regime
# ============================================================
P("\n[3] Regime ...")
df = RegimeDetector().classify(df)

# ============================================================
# 4. Compute Factors
# ============================================================
P("\n[4] Computing 10 short-term factors ...")
t0 = time.time()

factor_defs = {
    'rev_1':          ('1d Reversal',     lambda g: -g['close'].pct_change(1)),
    'rev_3':          ('3d Reversal',     lambda g: -g['close'].pct_change(3)),
    'rev_5':          ('5d Reversal',     lambda g: -g['close'].pct_change(5)),
    'overnight_ret':  ('Overnight Ret',   lambda g: (g['open'] - g['close'].shift(1)) / g['close'].shift(1)),
    'intraday_mom':   ('Intraday Mom',    None),  # special
    'rsi_6':          ('RSI-6',           None),  # special
    'volume_shock':   ('Volume Shock',    lambda g: g['vol'] / g['vol'].rolling(5, min_periods=3).mean()),
    'close_position': ('Close Position',  None),  # special
    'range_compress': ('Range Compress',  None),  # special
    'amihud_5':       ('Amihud-5',        None),  # special
}

# Simple factors via groupby transform
for fname, (desc, func) in factor_defs.items():
    if func is not None:
        df[fname] = df.groupby('ts_code', group_keys=False).apply(func)
    P(f"  {fname} ...", end=" ")

# Intraday momentum (no groupby needed)
df['intraday_mom'] = (df['close'] - df['open']) / df['open']
P("intraday_mom", end=" ")

# RSI-6
def _rsi6(close):
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.rolling(6, min_periods=6).mean()
    avg_loss = loss.rolling(6, min_periods=6).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)
    return (50 - rsi) / 50
df['rsi_6'] = df.groupby('ts_code')['close'].transform(_rsi6)
P("rsi_6", end=" ")

# Close position
hl = (df['high'] - df['low']).replace(0, np.nan)
df['close_position'] = (df['close'] - df['low']) / hl
P("close_position", end=" ")

# Range compress
def _compress(g):
    h, l, c = g['high'], g['low'], g['close']
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(5, min_periods=3).mean() / tr.rolling(20, min_periods=10).mean().replace(0, np.nan)
df['range_compress'] = df.groupby('ts_code', group_keys=False).apply(_compress)
P("range_compress", end=" ")

# Amihud-5
def _amihud(g):
    return (g['returns'].abs() / g['amount'].replace(0, np.nan) * 1e8).rolling(5, min_periods=3).mean()
df['amihud_5'] = df.groupby('ts_code', group_keys=False).apply(_amihud)
P("amihud_5")

P(f"  Done ({time.time()-t0:.1f}s)")

# ============================================================
# 5. IC Analysis
# ============================================================
P(f"\n[5] IC Analysis (daily cross-sectional) ...")
P(f"\n  {'Factor':<18} {'Mean IC':>10} {'IC Std':>10} {'ICIR':>10} {'IC>0%':>10} {'|IC|>2%':>10}")
P(f"  {'-'*72}")

ic_results = {}
for fname, (desc, _) in factor_defs.items():
    daily_ic = df.groupby('trade_date').apply(
        lambda g: g[fname].corr(g['next_return']), include_groups=False
    ).dropna()
    mic = daily_ic.mean()
    sic = daily_ic.std()
    icir = mic / sic if sic > 0 else 0
    ic_results[fname] = {'mean_ic': mic, 'std_ic': sic, 'icir': icir,
                          'pct_pos': (daily_ic > 0).mean(), 'pct_sig': (daily_ic.abs() > 0.02).mean(),
                          'daily_ic': daily_ic, 'desc': desc}
    P(f"  {desc:<18} {mic:>10.4f} {sic:>10.4f} {icir:>10.3f} {(daily_ic>0).mean()*100:>9.1f}% {(daily_ic.abs()>0.02).mean()*100:>9.1f}%")

# ============================================================
# 6. Backtest (3 configs only, high_vol regime filter)
# ============================================================
P(f"\n[6] Backtest (3 configs, high_vol=cash) ...")

market_daily = df.groupby('trade_date')['next_return'].mean()
market_eq = (1 + market_daily.dropna()).cumprod()
mkt_ann = market_eq.iloc[-1] ** (252/len(market_eq)) - 1
mkt_vol = market_daily.std() * np.sqrt(252)
mkt_sharpe = mkt_ann / mkt_vol if mkt_vol > 0 else 0
mkt_mdd = ((market_eq / market_eq.expanding().max()) - 1).min()

configs = [
    (500, 'M', "Top500M"),
    (1000, 'M', "Top1000M"),
    (500, 'W', "Top500W"),
]

bt_results = {}
eq_curves = {}

P(f"\n  {'Factor':<18}", end="")
for _, _, cn in configs:
    P(f" {cn:>14}", end="")
P(f" {'Market':>14}")
P(f"  {'-'*18}", end="")
for _, _, _ in configs:
    P(f" {'-'*14}", end="")
P(f" {'-'*14}")

for fname, (desc, _) in factor_defs.items():
    P(f"  {desc:<18}", end="")
    for top_n, freq, cn in configs:
        try:
            bt = RealisticBacktester(initial_cash=1_000_000, top_n=top_n,
                                     rebalance_freq=freq, regime_filter=True,
                                     cash_regimes=['high_vol'])
            r = bt.run(df, fname)
            s = r['summary']
            key = f"{fname}_{cn}"
            bt_results[key] = s
            eq_curves[key] = r['equity']
            P(f" {s.get('sharpe',0):>6.3f}/{s.get('annual_return',0)*100:>5.1f}%", end="")
        except Exception as e:
            P(f" {'ERR':>14}", end="")
    P(f" {mkt_sharpe:>6.3f}/{mkt_ann*100:>5.1f}%")

# ============================================================
# 7. Ranking
# ============================================================
P(f"\n[7] Top 10 combos (by Sharpe) ...")
P(f"\n  {'#':<4} {'Factor':<18} {'Config':<10} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'WinRate':>8}")
P(f"  {'-'*65}")

ranked = sorted(bt_results.items(), key=lambda x: x[1].get('sharpe', 0), reverse=True)
for i, (key, s) in enumerate(ranked[:10]):
    parts = key.rsplit('_', 1)
    fn = parts[0]
    cn = parts[1] if len(parts) > 1 else ''
    desc = factor_defs.get(fn, (fn,))[0]
    P(f"  {i+1:<4} {desc:<18} {cn:<10} "
      f"{s.get('sharpe',0):>8.3f} {s.get('annual_return',0)*100:>7.1f}% "
      f"{s.get('max_drawdown',0)*100:>7.1f}% {s.get('win_rate',0)*100:>7.1f}%")

# ============================================================
# 8. Charts
# ============================================================
P(f"\n[8] Charts ...")

# IC bar
fig, axes = plt.subplots(1, 2, figsize=(16, 6))
names = [ic_results[k]['desc'] for k in ic_results]
means = [ic_results[k]['mean_ic'] for k in ic_results]
colors = ['#e74c3c' if v < 0 else '#27ae60' for v in means]
axes[0].barh(names, means, color=colors, alpha=0.8, edgecolor='white')
axes[0].axvline(0, color='black', lw=0.8)
axes[0].axvline(0.02, color='blue', lw=0.8, ls='--', alpha=0.5, label='|IC|=0.02')
axes[0].axvline(-0.02, color='blue', lw=0.8, ls='--', alpha=0.5)
axes[0].set_title('Short-Term Factor Mean IC', fontweight='bold')
axes[0].legend()

icirs = [ic_results[k]['icir'] for k in ic_results]
colors2 = ['#e74c3c' if v < 0 else '#27ae60' for v in icirs]
axes[1].barh(names, icirs, color=colors2, alpha=0.8, edgecolor='white')
axes[1].axvline(0, color='black', lw=0.8)
axes[1].axvline(0.5, color='blue', lw=0.8, ls='--', alpha=0.5, label='ICIR=0.5')
axes[1].set_title('Short-Term Factor ICIR', fontweight='bold')
axes[1].legend()
plt.tight_layout()
fig.savefig(CHART_DIR / "short_term_ic.png", dpi=150, bbox_inches="tight")
plt.close(fig)

# Top 6 equity
top6 = ranked[:6]
fig, ax = plt.subplots(figsize=(14, 7))
cmap = plt.cm.Set1(np.linspace(0, 1, 6))
for i, (key, s) in enumerate(top6):
    eq = eq_curves.get(key)
    if eq is not None and not eq.empty:
        ax.plot(eq.index, eq.values, label=f"{key} (S={s.get('sharpe',0):.2f})",
                color=cmap[i], lw=1.5, alpha=0.85)
ax.plot(market_eq.index, market_eq.values, label='Market', color='black', lw=2, alpha=0.5)
ax.axhline(1.0, color='gray', ls='--', lw=0.5)
ax.set_title(f'Short-Term Factor Equity ({n_stocks} stocks)', fontsize=14, fontweight='bold')
ax.legend(fontsize=9, loc='upper left')
plt.tight_layout()
fig.savefig(CHART_DIR / "short_term_equity.png", dpi=150, bbox_inches="tight")
plt.close(fig)

# Sharpe heatmap
fig, ax = plt.subplots(figsize=(12, 8))
hdata = []
for fname in factor_defs:
    row = []
    for _, _, cn in configs:
        row.append(bt_results.get(f"{fname}_{cn}", {}).get('sharpe', 0))
    hdata.append(row)
harr = np.array(hdata)
im = ax.imshow(harr, cmap='RdYlGn', aspect='auto', vmin=-0.5, vmax=1.0)
ax.set_xticks(range(len(configs)))
ax.set_xticklabels([c[2] for c in configs], rotation=30)
ax.set_yticks(range(len(factor_defs)))
ax.set_yticklabels([v[0] for v in factor_defs.values()])
for i in range(len(factor_defs)):
    for j in range(len(configs)):
        v = harr[i, j]
        ax.text(j, i, f'{v:.2f}', ha='center', va='center',
                color='white' if abs(v) > 0.6 else 'black', fontsize=10)
plt.colorbar(im, label='Sharpe')
ax.set_title('Sharpe Heatmap: Factor x Config', fontsize=14, fontweight='bold')
plt.tight_layout()
fig.savefig(CHART_DIR / "short_term_heatmap.png", dpi=150, bbox_inches="tight")
plt.close(fig)

P(f"  Saved: short_term_ic.png, short_term_equity.png, short_term_heatmap.png")
P(f"\n{SEP}")
P(f"  BEST: {ranked[0][0].replace('_', ' ')} Sharpe={ranked[0][1].get('sharpe',0):.3f}")
P(f"  Market: Sharpe={mkt_sharpe:.3f} Annual={mkt_ann*100:.1f}% MaxDD={mkt_mdd*100:.1f}%")
P(SEP)
