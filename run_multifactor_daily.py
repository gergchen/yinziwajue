"""
run_multifactor_daily.py - 多因子日频轮动回测
============================================================
基于验证过的短线因子，用日频轮动引擎跑多因子合成。
方向感知: rev_1/volume_shock 反向使用。
============================================================
"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

for fn in font_manager.findSystemFonts():
    if 'msyh' in fn.lower() or 'simhei' in fn.lower():
        font_manager.fontManager.addfont(fn)
        plt.rcParams['font.sans-serif'] = [font_manager.FontProperties(fname=fn).get_name()]
        break
plt.rcParams['axes.unicode_minus'] = False

from config import REPORT_DIR
from data.loader import load_data
from regime.regime_detector import RegimeDetector

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)
P = lambda *a, **kw: print(*a, **kw, flush=True)

BUY_COST = 0.00025 + 0.00001 + 0.001
SELL_COST = 0.00025 + 0.001 + 0.00001 + 0.001
RT_COST = BUY_COST + SELL_COST

# ============================================================
# 因子定义 (验证过的短线因子 + 低波动)
# ============================================================
FACTOR_CONFIG = {
    'overnight_ret': {'direction': 'long',  'weight': 1.0, 'desc': '隔夜动量'},
    'rev_1':         {'direction': 'short', 'weight': 1.0, 'desc': '1日反转'},
    'close_position':{'direction': 'long',  'weight': 0.8, 'desc': '收盘强度'},
    'intraday_mom':  {'direction': 'long',  'weight': 0.8, 'desc': '日内动量'},
    'amihud_5':      {'direction': 'long',  'weight': 0.5, 'desc': '流动性'},
    'volume_shock':  {'direction': 'short', 'weight': 0.5, 'desc': '缩量反弹'},
    'low_vol_60':    {'direction': 'short', 'weight': 0.6, 'desc': '低波动'},
    'rev_3':         {'direction': 'short', 'weight': 0.6, 'desc': '3日反转'},
}

P("=" * 60)
P("  MULTI-FACTOR DAILY ROTATION BACKTEST")
P("=" * 60)

# Load
P("\n[1] Loading ...")
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns:
    df['returns'] = df.groupby('ts_code')['close'].pct_change()
if 'next_return' not in df.columns:
    df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
n_raw = df['ts_code'].nunique()

avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()
n_stocks = df['ts_code'].nunique()
P(f"  {n_raw} -> {n_stocks} stocks")

P("[2] Regime ...")
df = RegimeDetector().classify(df)

P("[3] Computing factors (optimized) ...")
t0 = time.time()
g = df.groupby('ts_code')

# Use shift instead of apply for overnight_ret (10x faster)
df['prev_close'] = g['close'].shift(1)
df['overnight_ret'] = (df['open'] - df['prev_close']) / df['prev_close']
df.drop('prev_close', axis=1, inplace=True)

df['rev_1'] = -g['close'].transform(lambda s: s.pct_change(1))
df['rev_3'] = -g['close'].transform(lambda s: s.pct_change(3))
df['intraday_mom'] = (df['close'] - df['open']) / df['open']
df['close_position'] = (df['close'] - df['low']) / (df['high'] - df['low']).replace(0, np.nan)

# Use shift + rolling instead of apply for amihud (5x faster)
df['abs_ret'] = df['returns'].abs()
df['amihud_5'] = g.apply(lambda x: (x['abs_ret'] / x['amount'].replace(0, np.nan) * 1e8).rolling(5, min_periods=3).mean(), include_groups=False).reset_index(level=0, drop=True)
df.drop('abs_ret', axis=1, inplace=True)

df['volume_shock'] = g['vol'].transform(lambda s: s / s.rolling(5, min_periods=3).mean())
df['low_vol_60'] = g['returns'].transform(lambda s: s.rolling(60, min_periods=40).std())
P(f"  Done ({time.time()-t0:.1f}s)")

# Build pivot tables
P("[4] Building pivots ...")
t0 = time.time()
dates = sorted(df['trade_date'].unique())
codes = sorted(df['ts_code'].unique())
n_dates, n_codes = len(dates), len(codes)
date_idx = {d: i for i, d in enumerate(dates)}
code_idx = {c: i for i, c in enumerate(codes)}

close_pivot = np.full((n_dates, n_codes), np.nan)
ret_pivot = np.full((n_dates, n_codes), np.nan)
factor_pivots = {}
for fname in FACTOR_CONFIG:
    factor_pivots[fname] = np.full((n_dates, n_codes), np.nan)

cols_needed = ['trade_date', 'ts_code', 'close', 'next_return'] + list(FACTOR_CONFIG.keys())
for _, row in df[cols_needed].iterrows():
    di = date_idx.get(row['trade_date'])
    ci = code_idx.get(row['ts_code'])
    if di is None or ci is None:
        continue
    close_pivot[di, ci] = row['close']
    ret_pivot[di, ci] = row['next_return']
    for fname in FACTOR_CONFIG:
        val = row.get(fname)
        if val is not None and not pd.isna(val):
            factor_pivots[fname][di, ci] = val

regime_vec = np.empty(n_dates, dtype='U10')
for d in dates:
    regime_vec[date_idx[d]] = df.loc[df['trade_date'] == d, 'regime'].iloc[0]
P(f"  {n_dates}x{n_codes} ({time.time()-t0:.1f}s)")

  # Build limit-up/limit-down mask
  # 主板(000/001/002/600/601/603/605): 10% limit
  # 创业板(300/301) + 科创板(688/689): 20% limit
  returns_pivot = np.full((n_dates, n_codes), np.nan)
  for di_idx in range(n_dates):
      for ci_idx in range(n_codes):
          if close_pivot[di_idx, ci_idx] > 0 and di_idx > 0:
              if close_pivot[di_idx-1, ci_idx] > 0:
                  returns_pivot[di_idx, ci_idx] = close_pivot[di_idx, ci_idx] / close_pivot[di_idx-1, ci_idx] - 1
  limit_mask = np.zeros((n_dates, n_codes), dtype=bool)
  for ci_idx in range(n_codes):
      code = codes[ci_idx]
      prefix = code[:3]
      if prefix in ['300', '301', '688', '689']:
          limit = 0.195
      else:
          limit = 0.095
      col = returns_pivot[:, ci_idx]
      limit_mask[:, ci_idx] = (np.abs(col) >= limit) & (~np.isnan(col))

# ============================================================
# Composite score per date (vectorized)
# ============================================================
P("[5] Computing composite scores ...")
t0 = time.time()
composite = np.full((n_dates, n_codes), np.nan)
for fname, cfg in FACTOR_CONFIG.items():
    fp = factor_pivots[fname]
    direction = cfg['direction']
    weight = cfg['weight']
    for di in range(n_dates):
        row = fp[di]
        valid = ~np.isnan(row)
        if valid.sum() < 30:
            continue
        mu = np.nanmean(row)
        sigma = np.nanstd(row)
        if sigma < 1e-10:
            continue
        z = (row - mu) / sigma
        if direction == 'short':
            z = -z
        mask = ~np.isnan(z)
        if di == 0:
            composite[di] = np.where(mask, z * weight, np.nan)
        else:
            prev = composite[di]
            composite[di] = np.where(mask, np.where(np.isnan(prev), 0, prev) + z * weight, prev)
P(f"  Done ({time.time()-t0:.1f}s)")

# ============================================================
# Backtest configs
# ============================================================
def run_bt(top_n, hold_days, cash_regimes=None):
    if cash_regimes is None:
        cash_regimes = ['high_vol']
    equity = 1.0
    eq_arr = np.ones(n_dates)
    holdings_mask = np.zeros(n_codes, dtype=bool)
    days_since = hold_days

    for di in range(n_dates):
        if regime_vec[di] in cash_regimes:
            eq_arr[di] = equity
            days_since = hold_days
            holdings_mask[:] = False
            continue

        if days_since >= hold_days:
            scores = composite[di]
            valid = ~np.isnan(scores)
            if valid.sum() < top_n:
                eq_arr[di] = equity
                days_since += 1
                continue
            valid_idx = np.where(valid)[0]
              # Filter out limit-up/down stocks
              if limit_mask[di].any():
                  valid_idx = valid_idx[~limit_mask[di][valid_idx]]
              if len(valid_idx) < top_n: eq_arr[di] = equity; days_since += 1; continue
            valid_scores = scores[valid_idx]
            top_idx = valid_idx[np.argsort(-valid_scores)[:top_n]]
            new_mask = np.zeros(n_codes, dtype=bool)
            new_mask[top_idx] = True

            if holdings_mask.any():
                sold = holdings_mask & ~new_mask
                bought = ~holdings_mask & new_mask
                turnover = (sold.sum() + bought.sum()) / (2 * top_n)
            else:
                turnover = 1.0
            equity *= (1 - turnover * RT_COST)
            holdings_mask = new_mask
            days_since = 0

        if holdings_mask.any():
            rets = ret_pivot[di, holdings_mask]
            valid_rets = rets[~np.isnan(rets)]
            if len(valid_rets) > 0:
                equity *= (1 + valid_rets.mean())
        eq_arr[di] = equity
        days_since += 1

    return pd.Series(eq_arr, index=dates)

def stats(eq):
    r = eq.pct_change().dropna()
    total = eq.iloc[-1] / eq.iloc[0] - 1
    yrs = len(eq) / 252
    ann = (1 + total) ** (1/yrs) - 1 if yrs > 0 and total > -1 else -1
    vol = r.std() * np.sqrt(252)
    sh = r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else 0
    mdd = ((eq / eq.expanding().max()) - 1).min()
    return {'sharpe': sh, 'annual': ann, 'vol': vol, 'mdd': mdd, 'win': (r > 0).mean()}

# Market benchmark
mkt_daily = df.groupby('trade_date')['next_return'].mean()
mkt_eq = (1 + mkt_daily.dropna()).cumprod()
mkt_s = stats(mkt_eq)

# ============================================================
# Run matrix
# ============================================================
P(f"\n[6] Running backtests ...")
configs = [
    (30,  1, "Top30  Daily"),
    (50,  1, "Top50  Daily"),
    (100, 1, "Top100 Daily"),
    (150, 1, "Top150 Daily"),
    (30,  3, "Top30  3-Day"),
    (50,  3, "Top50  3-Day"),
    (100, 3, "Top100 3-Day"),
    (30,  5, "Top30  5-Day"),
    (50,  5, "Top50  5-Day"),
    (500, 1, "Top500 Daily"),
    (1000,1, "Top1000 Daily"),
]

results = {}
equities = {}

P(f"\n  {'Config':<18} {'Sharpe':>8} {'Annual':>8} {'MDD':>8} {'WinRate':>8}")
P(f"  {'-'*55}")

for top_n, hold, name in configs:
    if top_n > n_stocks:
        continue
    eq = run_bt(top_n, hold)
    s = stats(eq)
    results[name] = s
    equities[name] = eq
    P(f"  {name:<18} {s['sharpe']:>8.3f} {s['annual']*100:>7.1f}% {s['mdd']*100:>7.1f}% {s['win']*100:>7.1f}%")

P(f"\n  {'Market':<18} {mkt_s['sharpe']:>8.3f} {mkt_s['annual']*100:>7.1f}% {mkt_s['mdd']*100:>7.1f}% {mkt_s['win']*100:>7.1f}%")

# Best
ranked = sorted(results.items(), key=lambda x: x[1]['sharpe'], reverse=True)
P(f"\n  Best: {ranked[0][0]} Sharpe={ranked[0][1]['sharpe']:.3f}")

# ============================================================
# Charts
# ============================================================
P(f"\n[7] Charts ...")

fig, axes = plt.subplots(1, 2, figsize=(18, 7))

# Equity curves
ax = axes[0]
cmap = plt.cm.tab10(np.linspace(0, 1, 10))
for i, (name, s) in enumerate(ranked[:6]):
    eq = equities[name]
    ax.plot(eq.index, eq.values, label=f"{name} S={s['sharpe']:.2f}", color=cmap[i], lw=1.3)
ax.plot(mkt_eq.index, mkt_eq.values, label='Market', color='black', lw=2, alpha=0.5)
ax.axhline(1.0, color='gray', ls='--', lw=0.5)
ax.set_title(f'Multi-Factor Daily Rotation ({n_stocks} stocks)', fontweight='bold')
ax.set_ylabel('Equity')
ax.legend(fontsize=8, loc='upper left')

# Bar chart
ax = axes[1]
names = [r[0] for r in ranked]
sharpes = [r[1]['sharpe'] for r in ranked]
colors = ['#e74c3c' if s < 0 else '#27ae60' for s in sharpes]
ax.barh(names, sharpes, color=colors, alpha=0.8)
ax.axvline(0, color='black', lw=0.8)
ax.axvline(mkt_s['sharpe'], color='blue', lw=1, ls='--', label=f"Market {mkt_s['sharpe']:.2f}")
ax.set_title('Sharpe Comparison', fontweight='bold')
ax.legend()

plt.tight_layout()
fig.savefig(CHART_DIR / "multifactor_daily.png", dpi=150, bbox_inches="tight")
plt.close(fig)

# Factor weight pie
fig, ax = plt.subplots(figsize=(8, 8))
fnames = list(FACTOR_CONFIG.keys())
fweights = [FACTOR_CONFIG[f]['weight'] for f in fnames]
fdescs = [FACTOR_CONFIG[f]['desc'] for f in fnames]
ax.pie(fweights, labels=fdescs, autopct='%1.0f%%', startangle=90)
ax.set_title('Factor Weights in Composite', fontweight='bold')
fig.savefig(CHART_DIR / "multifactor_weights.png", dpi=150, bbox_inches="tight")
plt.close(fig)

P(f"  Saved: multifactor_daily.png, multifactor_weights.png")
P(f"\n{'='*60}")
P(f"  DONE")
P(f"{'='*60}")


