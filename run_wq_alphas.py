"""
run_wq_alphas.py — WorldQuant 101 Alphas 回测
============================================================
测试从论文中选取的9个适合A股的因子。
============================================================
"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
from data.loader import load_data
from regime.regime_detector import RegimeDetector
from factors.wq_alphas import compute_wq_alphas, WQ_ALPHA_CONFIG

P = lambda *a, **kw: print(*a, **kw, flush=True)

BUY_COST = 0.00025 + 0.00001 + 0.001
SELL_COST = 0.00025 + 0.001 + 0.00001 + 0.001
RT_COST = BUY_COST + SELL_COST

P("=" * 70)
P("  WorldQuant 101 Alphas Backtest")
P("=" * 70)

P("\n[1] Loading data ...")
t0 = time.time()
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
P(f"  {n_raw} -> {n_stocks} stocks ({time.time()-t0:.1f}s)")

P("\n[2] Computing WQ Alphas ...")
t0 = time.time()
df = compute_wq_alphas(df)
P(f"  Done ({time.time()-t0:.1f}s)")

P("\n[3] Regime detection ...")
df = RegimeDetector().classify(df)

P("\n[4] Building pivots ...")
t0 = time.time()
dates = sorted(df['trade_date'].unique())
codes = sorted(df['ts_code'].unique())
n_dates, n_codes = len(dates), len(codes)
date_idx = {d: i for i, d in enumerate(dates)}
code_idx = {c: i for i, c in enumerate(codes)}

date_indices = df['trade_date'].map(date_idx).values
code_indices = df['ts_code'].map(code_idx).values
valid_mask = (~pd.isna(date_indices)) & (~pd.isna(code_indices))
di = date_indices[valid_mask].astype(int)
ci = code_indices[valid_mask].astype(int)

ret_pivot = np.full((n_dates, n_codes), np.nan)
ret_pivot[di, ci] = df.loc[valid_mask, 'next_return'].values

fp = {}
for fname in WQ_ALPHA_CONFIG:
    fp[fname] = np.full((n_dates, n_codes), np.nan)
    if fname in df.columns:
        fp[fname][di, ci] = df.loc[valid_mask, fname].values

returns_pivot = np.full((n_dates, n_codes), np.nan)
returns_pivot[di, ci] = df.loc[valid_mask, 'returns'].values

limit_mask = np.zeros((n_dates, n_codes), dtype=bool)
for ci_idx in range(n_codes):
    code = codes[ci_idx]
    prefix = code[:3]
    limit = 0.195 if prefix in ['300', '301', '688', '689'] else 0.095
    col = returns_pivot[:, ci_idx]
    limit_mask[:, ci_idx] = (np.abs(col) >= limit) & (~np.isnan(col))

regime_vec = np.empty(n_dates, dtype='U10')
for d in dates:
    regime_vec[date_idx[d]] = df.loc[df['trade_date'] == d, 'regime'].iloc[0]

P(f"  {n_dates}x{n_codes} ({time.time()-t0:.1f}s)")

mkt_ret = np.nanmean(ret_pivot, axis=1)
mkt_sharpe = np.nanmean(mkt_ret) / np.nanstd(mkt_ret) * np.sqrt(252) if np.nanstd(mkt_ret) > 0 else 0

P("\n[5] Single factor IC analysis ...")
P(f"\n  {'Factor':<15} {'IC_mean':>10} {'IC_std':>10} {'ICIR':>10} {'Category':>12}")
P(f"  {'-'*60}")

for fname, cfg in WQ_ALPHA_CONFIG.items():
    if fname not in fp:
        continue
    daily_ics = []
    for di_idx in range(n_dates):
        f_vals = fp[fname][di_idx]
        r_vals = ret_pivot[di_idx]
        valid = ~np.isnan(f_vals) & ~np.isnan(r_vals) & ~limit_mask[di_idx]
        if valid.sum() < 50:
            continue
        direction = 1 if cfg['direction'] == 'long' else -1
        ic = np.corrcoef(f_vals[valid] * direction, r_vals[valid])[0, 1]
        if not np.isnan(ic):
            daily_ics.append(ic)
    if len(daily_ics) > 50:
        ic_mean = np.mean(daily_ics)
        ic_std = np.std(daily_ics)
        icir = ic_mean / ic_std if ic_std > 0 else 0
        P(f"  {fname:<15} {ic_mean:>10.4f} {ic_std:>10.4f} {icir:>10.4f} {cfg['category']:>12}")

P("\n[6] Combination backtest ...")

def make_composite(factor_list):
    composite = np.full((n_dates, n_codes), np.nan)
    total_w = sum(WQ_ALPHA_CONFIG[f]['weight'] for f in factor_list if f in WQ_ALPHA_CONFIG)
    for fn in factor_list:
        if fn not in fp or fn not in WQ_ALPHA_CONFIG:
            continue
        cfg = WQ_ALPHA_CONFIG[fn]
        w = cfg['weight'] / total_w
        direction = cfg['direction']
        for di_idx in range(n_dates):
            row = fp[fn][di_idx]
            valid = ~np.isnan(row) & ~limit_mask[di_idx]
            if valid.sum() < 30:
                continue
            mu = np.nanmean(row[valid])
            sigma = np.nanstd(row[valid])
            if sigma < 1e-10:
                continue
            z = (row - mu) / sigma
            if direction == 'short':
                z = -z
            prev = composite[di_idx]
            composite[di_idx] = np.where(valid, np.where(np.isnan(prev), 0, prev) + z * w, prev)
    return composite

def backtest(composite, top_n=50, hold=1):
    equity = 1.0
    holdings = np.zeros(n_codes, dtype=bool)
    days = hold
    daily_rets = []
    for di_idx in range(n_dates):
        if regime_vec[di_idx] == 'high_vol':
            days = hold; holdings[:] = False; daily_rets.append(0); continue
        if days >= hold:
            scores = composite[di_idx]
            valid = ~np.isnan(scores) & ~limit_mask[di_idx]
            if valid.sum() < top_n:
                days += 1; daily_rets.append(0); continue
            vi = np.where(valid)[0]
            vs = scores[vi]
            top = vi[np.argsort(-vs)[:top_n]]
            new = np.zeros(n_codes, dtype=bool); new[top] = True
            if holdings.any():
                turn = ((holdings & ~new).sum() + (~holdings & new).sum()) / (2 * top_n)
            else:
                turn = 1.0
            equity *= (1 - turn * RT_COST)
            holdings = new; days = 0
        ret = 0
        if holdings.any():
            r = ret_pivot[di_idx, holdings]
            v = r[~np.isnan(r)]
            if len(v) > 0:
                ret = v.mean(); equity *= (1 + ret)
        daily_rets.append(ret); days += 1
    return np.array(daily_rets), equity

def calc_stats(dr, name=""):
    mu = np.nanmean(dr); sigma = np.nanstd(dr)
    sharpe = mu / sigma * np.sqrt(252) if sigma > 0 else 0
    total_ret = np.prod(1 + dr) - 1
    yrs = len(dr) / 252
    ann = (1 + total_ret) ** (1/yrs) - 1 if yrs > 0 and total_ret > -1 else -1
    eq = np.cumprod(1 + dr)
    peak = np.maximum.accumulate(eq)
    mdd = ((eq - peak) / peak).min()
    win = (dr > 0).sum() / len(dr) * 100
    return {'name': name, 'sharpe': sharpe, 'annual': ann, 'mdd': mdd, 'win': win}

P(f"\n  {'Config':<25} {'TopN':>5} {'Hold':>5} {'Sharpe':>8} {'Annual':>8} {'MDD':>8} {'WinRate':>8}")
P(f"  {'-'*70}")

all_results = []
all_wq = list(WQ_ALPHA_CONFIG.keys())

for top_n in [30, 50, 100]:
    for hold in [1, 5, 20]:
        comp = make_composite(all_wq)
        dr, eq = backtest(comp, top_n=top_n, hold=hold)
        stats = calc_stats(dr, f"AllWQ")
        all_results.append({**stats, 'top_n': top_n, 'hold': hold})
        P(f"  {'AllWQ':<25} {top_n:>5} {hold:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win']:>7.1f}%")

P(f"\n{'='*70}")
P(f"  RANKING")
P(f"{'='*70}")
ranked = sorted(all_results, key=lambda x: x['sharpe'], reverse=True)
P(f"\n  {'#':<4} {'Config':<25} {'TopN':>5} {'Hold':>5} {'Sharpe':>8} {'Annual':>8} {'MDD':>8}")
P(f"  {'-'*60}")
for i, r in enumerate(ranked):
    P(f"  {i+1:<4} {r['name']:<25} {r['top_n']:>5} {r['hold']:>5} {r['sharpe']:>8.3f} {r['annual']*100:>7.1f}% {r['mdd']*100:>7.1f}%")

P(f"\n  Market benchmark: Sharpe={mkt_sharpe:.3f}")
P(f"\n  Comparison to Alpha V2 best (Amihud+LowVol): Sharpe=1.91, Annual=43.0%")
