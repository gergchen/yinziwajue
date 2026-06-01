"""
test_short_term_v2.py - 短线因子回测 (numpy加速版)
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
SEP = "=" * 80
P = lambda *a, **kw: print(*a, **kw, flush=True)

BUY_COST = 0.00025 + 0.00001 + 0.001
SELL_COST = 0.00025 + 0.001 + 0.00001 + 0.001
RT_COST = BUY_COST + SELL_COST

# ============================================================
P(SEP); P("  SHORT-TERM FACTOR ENGINE v2 (numpy)"); P(SEP)

P("\n[1] Loading ...")
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns:
    df['returns'] = df.groupby('ts_code')['close'].pct_change()
if 'next_return' not in df.columns:
    df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
n_raw = df['ts_code'].nunique()
P(f"  {n_raw} stocks, {df['trade_date'].nunique()} days")

P("[2] Liquidity filter ...")
avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()
n_stocks = df['ts_code'].nunique()
P(f"  {n_raw} -> {n_stocks}")

P("[3] Regime ...")
df = RegimeDetector().classify(df)

P("[4] Computing factors ...")
t0 = time.time()
g = df.groupby('ts_code')
df['rev_1'] = g['close'].transform(lambda s: -s.pct_change(1))
df['rev_3'] = g['close'].transform(lambda s: -s.pct_change(3))
df['rev_5'] = g['close'].transform(lambda s: -s.pct_change(5))
df['overnight_ret'] = g.apply(lambda x: (x['open'] - x['close'].shift(1)) / x['close'].shift(1), include_groups=False).reset_index(level=0, drop=True)
df['intraday_mom'] = (df['close'] - df['open']) / df['open']
df['volume_shock'] = g['vol'].transform(lambda s: s / s.rolling(5, min_periods=3).mean())
hl = (df['high'] - df['low']).replace(0, np.nan)
df['close_position'] = (df['close'] - df['low']) / hl
df['amihud_5'] = g.apply(lambda x: (x['returns'].abs() / x['amount'].replace(0, np.nan) * 1e8).rolling(5, min_periods=3).mean(), include_groups=False).reset_index(level=0, drop=True)
df['low_vol_60'] = g['returns'].transform(lambda s: s.rolling(60, min_periods=40).std())
P(f"  Done ({time.time()-t0:.1f}s)")

# ============================================================
# Build pivot tables for fast lookup
# ============================================================
P("[5] Building pivot tables ...")
t0 = time.time()

dates = sorted(df['trade_date'].unique())
codes = sorted(df['ts_code'].unique())
n_dates = len(dates)
n_codes = len(codes)
date_idx = {d: i for i, d in enumerate(dates)}
code_idx = {c: i for i, c in enumerate(codes)}

# next_return pivot (n_dates x n_codes)
ret_pivot = np.full((n_dates, n_codes), np.nan)
for _, row in df[['trade_date', 'ts_code', 'next_return']].dropna().iterrows():
    di = date_idx.get(row['trade_date'])
    ci = code_idx.get(row['ts_code'])
    if di is not None and ci is not None:
        ret_pivot[di, ci] = row['next_return']

# Regime vector
regime_vec = np.empty(n_dates, dtype='U10')
for d in dates:
    regime_vec[date_idx[d]] = df.loc[df['trade_date'] == d, 'regime'].iloc[0] if len(df[df['trade_date'] == d]) > 0 else 'sideways'

P(f"  {n_dates} dates x {n_codes} codes ({time.time()-t0:.1f}s)")

# ============================================================
# Pre-compute factor sorted indices per date
# ============================================================
P("[6] Pre-computing factor rankings ...")
t0 = time.time()

all_factors = ['overnight_ret', 'rev_1', 'rev_3', 'rev_5', 'intraday_mom',
               'volume_shock', 'close_position', 'amihud_5', 'low_vol_60']

factor_sorted = {}  # fname -> list of (date_idx, sorted_code_indices_desc)
for fname in all_factors:
    sorted_per_date = []
    for di, d in enumerate(dates):
        cross = df.loc[df['trade_date'] == d, ['ts_code', fname]].dropna()
        if len(cross) < 30:
            sorted_per_date.append(None)
            continue
        # Map ts_code to code_idx
        cross['ci'] = cross['ts_code'].map(code_idx)
        cross = cross.dropna(subset=['ci'])
        cross['ci'] = cross['ci'].astype(int)
        sorted_cross = cross.sort_values(fname, ascending=False)
        sorted_per_date.append(sorted_cross['ci'].values)
    factor_sorted[fname] = sorted_per_date
    P(f"  {fname}: {sum(1 for x in sorted_per_date if x is not None)} dates ({time.time()-t0:.1f}s)")
    t0 = time.time()

# ============================================================
# Fast backtest
# ============================================================
def run_bt(fname, top_n, hold_days, direction='long'):
    sorted_idx = factor_sorted[fname]
    equity = 1.0
    eq_arr = np.ones(n_dates)
    holdings_mask = np.zeros(n_codes, dtype=bool)
    days_since = hold_days

    for di in range(n_dates):
        if regime_vec[di] == 'high_vol':
            eq_arr[di] = equity
            days_since = hold_days
            holdings_mask[:] = False
            continue

        if days_since >= hold_days:
            si = sorted_idx[di]
            if si is None or len(si) < top_n:
                eq_arr[di] = equity
                days_since += 1
                continue

            new_mask = np.zeros(n_codes, dtype=bool)
            if direction == 'long':
                new_mask[si[:top_n]] = True
            else:
                new_mask[si[-top_n:]] = True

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
            valid = rets[~np.isnan(rets)]
            if len(valid) > 0:
                equity *= (1 + valid.mean())

        eq_arr[di] = equity
        days_since += 1

    return pd.Series(eq_arr, index=dates)

def calc_stats(eq):
    r = eq.pct_change().dropna()
    total = eq.iloc[-1] / eq.iloc[0] - 1
    yrs = len(eq) / 252
    ann = (1 + total) ** (1/yrs) - 1 if yrs > 0 and total > -1 else -1
    vol = r.std() * np.sqrt(252)
    sh = r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else 0
    mdd = ((eq / eq.expanding().max()) - 1).min()
    return {'sharpe': sh, 'annual_return': ann, 'annual_vol': vol, 'max_drawdown': mdd, 'win_rate': (r > 0).mean()}

# ============================================================
# Run all
# ============================================================
P(f"\n[7] Running backtests ...")
directions = {
    'overnight_ret': 'long', 'rev_1': 'short', 'rev_3': 'short', 'rev_5': 'short',
    'intraday_mom': 'long', 'volume_shock': 'short', 'close_position': 'long',
    'amihud_5': 'long', 'low_vol_60': 'short',
}
desc = {
    'overnight_ret': 'Overnight Ret', 'rev_1': '1d Reversal', 'rev_3': '3d Reversal',
    'rev_5': '5d Reversal', 'intraday_mom': 'Intraday Mom', 'volume_shock': 'Volume Shock',
    'close_position': 'Close Position', 'amihud_5': 'Amihud-5', 'low_vol_60': 'LowVol60',
}
hold_cfg = [1, 3, 5]
top_cfg = [30, 50, 100]

mkt_daily = df.groupby('trade_date')['next_return'].mean()
mkt_eq = (1 + mkt_daily.dropna()).cumprod()
mkt_s = calc_stats(mkt_eq)

results = {}
equities = {}
total = len(all_factors) * len(hold_cfg) * len(top_cfg)
cnt = 0
t0 = time.time()

for fname in all_factors:
    d = directions.get(fname, 'long')
    for hold in hold_cfg:
        for top_n in top_cfg:
            key = f"{fname}_h{hold}_t{top_n}"
            eq = run_bt(fname, top_n, hold, d)
            s = calc_stats(eq)
            s['direction'] = d
            results[key] = s
            equities[key] = eq
            cnt += 1
    P(f"  {desc.get(fname, fname)}: {cnt}/{total} ({time.time()-t0:.0f}s)")

# ============================================================
# Results
# ============================================================
P(f"\n[8] Top 20 by Sharpe ...")
P(f"\n  {'#':<4} {'Factor':<18} {'Dir':<6} {'H':>3} {'N':>4} {'Sharpe':>8} {'Ann%':>8} {'MDD%':>8} {'Win%':>8}")
P(f"  {'-'*70}")

ranked = sorted(results.items(), key=lambda x: x[1]['sharpe'], reverse=True)
for i, (key, s) in enumerate(ranked[:20]):
    fn, rest = key.split('_h', 1)
    hp = rest.split('_t')
    P(f"  {i+1:<4} {desc.get(fn,fn):<18} {s['direction']:<6} {hp[0]:>3} {hp[1]:>4} "
      f"{s['sharpe']:>8.3f} {s['annual_return']*100:>7.1f}% {s['max_drawdown']*100:>7.1f}% {s['win_rate']*100:>7.1f}%")

P(f"\n  {'Market':<18} {'':6} {'':>3} {'':>4} "
  f"{mkt_s['sharpe']:>8.3f} {mkt_s['annual_return']*100:>7.1f}% {mkt_s['max_drawdown']*100:>7.1f}% {mkt_s['win_rate']*100:>7.1f}%")

P(f"\n[9] Best per factor ...")
P(f"\n  {'Factor':<18} {'Dir':<6} {'H':>3} {'N':>4} {'Sharpe':>8} {'Ann%':>8} {'Excess':>8}")
P(f"  {'-'*65}")

best = {}
for key, s in results.items():
    fn = key.split('_h')[0]
    if fn not in best or s['sharpe'] > best[fn][1]['sharpe']:
        best[fn] = (key, s)

for fn, (key, s) in sorted(best.items(), key=lambda x: x[1][1]['sharpe'], reverse=True):
    rest = key.split('_h', 1)[1]
    hp = rest.split('_t')
    excess = s['annual_return'] - mkt_s['annual_return']
    P(f"  {desc.get(fn,fn):<18} {s['direction']:<6} {hp[0]:>3} {hp[1]:>4} "
      f"{s['sharpe']:>8.3f} {s['annual_return']*100:>7.1f}% {excess*100:>+7.1f}%")

# ============================================================
# Charts
# ============================================================
P(f"\n[10] Charts ...")

fig, ax = plt.subplots(figsize=(14, 7))
cmap = plt.cm.tab10(np.linspace(0, 1, 10))
for i, (key, s) in enumerate(ranked[:8]):
    eq = equities.get(key)
    if eq is not None and len(eq) > 10:
        fn = key.split('_h')[0]
        rest = key.split('_h', 1)[1]
        hp = rest.split('_t')
        lbl = f"{desc.get(fn,fn)} h{hp[0]} t{hp[1]} S={s['sharpe']:.2f}"
        ax.plot(eq.index, eq.values, label=lbl, color=cmap[i], lw=1.3, alpha=0.85)
ax.plot(mkt_eq.index, mkt_eq.values, label='Market', color='black', lw=2, alpha=0.5)
ax.axhline(1.0, color='gray', ls='--', lw=0.5)
ax.set_title(f'Short-Term Factor v2 ({n_stocks} stocks, high_vol=cash)', fontsize=14, fontweight='bold')
ax.set_ylabel('Equity'); ax.legend(fontsize=8, loc='upper left', ncol=2)
plt.tight_layout(); fig.savefig(CHART_DIR / "st_v2_equity.png", dpi=150, bbox_inches="tight"); plt.close(fig)

# Heatmap
fig, axes = plt.subplots(1, 3, figsize=(20, 8), sharey=True)
for hi, hold in enumerate(hold_cfg):
    hdata = [[results.get(f"{fn}_h{hold}_t{tn}", {}).get('sharpe', 0) for tn in top_cfg] for fn in all_factors]
    harr = np.array(hdata)
    im = axes[hi].imshow(harr, cmap='RdYlGn', aspect='auto', vmin=-1, vmax=0.8)
    axes[hi].set_xticks(range(len(top_cfg))); axes[hi].set_xticklabels([f'Top{t}' for t in top_cfg])
    if hi == 0:
        axes[hi].set_yticks(range(len(all_factors))); axes[hi].set_yticklabels([desc.get(f,f) for f in all_factors], fontsize=9)
    axes[hi].set_title(f'Hold {hold}d', fontweight='bold')
    for i in range(len(all_factors)):
        for j in range(len(top_cfg)):
            v = harr[i, j]
            axes[hi].text(j, i, f'{v:.2f}', ha='center', va='center', color='white' if abs(v) > 0.5 else 'black', fontsize=9)
plt.colorbar(im, ax=axes.tolist(), label='Sharpe', shrink=0.7)
fig.suptitle('Short-Term Factor Sharpe Heatmap', fontsize=14, fontweight='bold')
plt.tight_layout(); fig.savefig(CHART_DIR / "st_v2_heatmap.png", dpi=150, bbox_inches="tight"); plt.close(fig)

P(f"  Saved: st_v2_equity.png, st_v2_heatmap.png")
P(f"\n{SEP}")
if ranked:
    bk, bs = ranked[0]
    fn = bk.split('_h')[0]; rest = bk.split('_h',1)[1]; hp = rest.split('_t')
    P(f"  BEST: {desc.get(fn,fn)} hold={hp[0]}d top{hp[1]} Sharpe={bs['sharpe']:.3f} Ann={bs['annual_return']*100:.1f}% MDD={bs['max_drawdown']*100:.1f}%")
P(f"  MKT:  Sharpe={mkt_s['sharpe']:.3f} Ann={mkt_s['annual_return']*100:.1f}% MDD={mkt_s['max_drawdown']*100:.1f}%")
P(SEP)
