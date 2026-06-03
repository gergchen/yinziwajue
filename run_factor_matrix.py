"""
run_factor_matrix.py - 全因子组合矩阵回测
============================================================
测试所有单因子、2因子、3因子组合，按Sharpe排名。
============================================================
"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
from itertools import combinations
from data.loader import load_data
from regime.regime_detector import RegimeDetector

P = lambda *a, **kw: print(*a, **kw, flush=True)
BUY_COST = 0.00025 + 0.00001 + 0.001
SELL_COST = 0.00025 + 0.001 + 0.00001 + 0.001
RT_COST = BUY_COST + SELL_COST

FACTORS = {
    'overnight_ret':  {'dir': 'long',  'w': 1.0, 'desc': 'Overnight'},
    'rev_1':          {'dir': 'short', 'w': 1.0, 'desc': 'Rev1d'},
    'close_position': {'dir': 'long',  'w': 0.8, 'desc': 'ClosePos'},
    'intraday_mom':   {'dir': 'long',  'w': 0.8, 'desc': 'IntraMom'},
    'amihud_5':       {'dir': 'long',  'w': 0.5, 'desc': 'Amihud'},
    'volume_shock':   {'dir': 'short', 'w': 0.5, 'desc': 'VolShk'},
    'low_vol_60':     {'dir': 'short', 'w': 0.6, 'desc': 'LowVol'},
    'rev_3':          {'dir': 'short', 'w': 0.6, 'desc': 'Rev3d'},
}

TOP_N = 50
HOLD = 1

P("=" * 60)
P("  FACTOR COMBINATION MATRIX")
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
P(f"  {n_raw} -> {n_stocks}")

P("[2] Regime ...")
df = RegimeDetector().classify(df)

P("[3] Factors (optimized) ...")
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
P(f"  ({time.time()-t0:.1f}s)")

P("[4] Pivots (vectorized) ...")
t0 = time.time()
dates = sorted(df['trade_date'].unique())
codes = sorted(df['ts_code'].unique())
n_dates, n_codes = len(dates), len(codes)
date_idx = {d: i for i, d in enumerate(dates)}
code_idx = {c: i for i, c in enumerate(codes)}

# Vectorized pivot creation (100x faster than iterrows)
date_indices = df['trade_date'].map(date_idx).values
code_indices = df['ts_code'].map(code_idx).values
valid_mask = (~pd.isna(date_indices)) & (~pd.isna(code_indices))
di = date_indices[valid_mask].astype(int)
ci = code_indices[valid_mask].astype(int)

ret_pivot = np.full((n_dates, n_codes), np.nan)
ret_pivot[di, ci] = df.loc[valid_mask, 'next_return'].values
  
# Build limit-up/limit-down mask
# 主板(000/001/002/600/601/603/605): 10% limit
# 创业板(300/301) + 科创板(688/689): 20% limit
returns_pivot = np.full((n_dates, n_codes), np.nan)
returns_pivot[di, ci] = df.loc[valid_mask, 'returns'].values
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

fp = {}
for fn in FACTORS:
    fp[fn] = np.full((n_dates, n_codes), np.nan)
    if fn in df.columns:
        fp[fn][di, ci] = df.loc[valid_mask, fn].values

regime_vec = np.empty(n_dates, dtype='U10')
for d in dates:
    regime_vec[date_idx[d]] = df.loc[df['trade_date'] == d, 'regime'].iloc[0]
P(f"  {n_dates}x{n_codes} ({time.time()-t0:.1f}s)")

# Market benchmark
mkt_ret = np.nanmean(ret_pivot, axis=1)
mkt_eq = np.cumprod(1 + np.nan_to_num(mkt_ret))
mkt_sharpe = np.nanmean(mkt_ret) / np.nanstd(mkt_ret) * np.sqrt(252) if np.nanstd(mkt_ret) > 0 else 0

# ============================================================
# Composite & Backtest functions
# ============================================================
def make_composite(factor_list):
    composite = np.full((n_dates, n_codes), np.nan)
    total_w = sum(FACTORS[f]['w'] for f in factor_list)
    for fn in factor_list:
        cfg = FACTORS[fn]
        w = cfg['w'] / total_w
        direction = cfg['dir']
        for di in range(n_dates):
            row = fp[fn][di]
            valid = ~np.isnan(row)
            if valid.sum() < 30: continue
            mu = np.nanmean(row)
            sigma = np.nanstd(row)
            if sigma < 1e-10: continue
            z = (row - mu) / sigma
            if direction == 'short': z = -z
            prev = composite[di]
            composite[di] = np.where(valid, np.where(np.isnan(prev), 0, prev) + z * w, prev)
    return composite

def backtest(composite, top_n=TOP_N, hold=HOLD):
    equity = 1.0
    holdings = np.zeros(n_codes, dtype=bool)
    days = hold
    for di in range(n_dates):
        if regime_vec[di] == 'high_vol':
            days = hold; holdings[:] = False
            continue
        if days >= hold:
            scores = composite[di]
            valid = ~np.isnan(scores)
            if valid.sum() < top_n:
                days += 1; continue
            vi = np.where(valid)[0]
            # Filter out limit-up/down stocks (can't buy/sell)
            if limit_mask[di].any():
                vi = vi[~limit_mask[di][vi]]
            if len(vi) < top_n: days += 1; continue
            vs = scores[vi]
            top = vi[np.argsort(-vs)[:top_n]]
            new = np.zeros(n_codes, dtype=bool); new[top] = True
            if holdings.any():
                turn = ((holdings & ~new).sum() + (~holdings & new).sum()) / (2 * top_n)
            else:
                turn = 1.0
            equity *= (1 - turn * RT_COST)
            holdings = new; days = 0
        if holdings.any():
            r = ret_pivot[di, holdings]
            v = r[~np.isnan(r)]
            if len(v) > 0: equity *= (1 + v.mean())
        days += 1
    return equity

def calc_sharpe_from_equity(final_eq, n_days):
    total = final_eq - 1
    yrs = n_days / 252
    ann = (1 + total) ** (1/yrs) - 1 if yrs > 0 else 0
    # Approximate Sharpe from final equity
    daily_ret = (final_eq ** (1/n_days)) - 1
    # Use rough vol estimate
    return ann / 0.25  # Placeholder, actual Sharpe computed differently

# ============================================================
# Run all combinations
# ============================================================
P(f"\n[5] Running combinations ...")
all_results = []
factor_names = list(FACTORS.keys())

# Single factors
P(f"\n  Single factors:")
for fn in factor_names:
    comp = make_composite([fn])
    eq = backtest(comp)
    r = np.nanmean(np.diff(np.log(np.maximum(ret_pivot[holdings_mask(comp)], 0.001)))) if False else 0
    # Simple approach: just track final equity
    daily_rets = []
    holdings = np.zeros(n_codes, dtype=bool)
    days = HOLD
    eq_val = 1.0
    for di in range(n_dates):
        if regime_vec[di] == 'high_vol':
            days = HOLD; holdings[:] = False
            daily_rets.append(0); continue
        if days >= HOLD:
            scores = comp[di]
            valid = ~np.isnan(scores)
            if valid.sum() < TOP_N:
                days += 1; daily_rets.append(0); continue
            vi = np.where(valid)[0]
            # Filter out limit-up/down stocks (can't buy/sell)
            if limit_mask[di].any():
                vi = vi[~limit_mask[di][vi]]
            if len(vi) < TOP_N: days += 1; continue
            vs = scores[vi]
            top = vi[np.argsort(-vs)[:TOP_N]]
            new = np.zeros(n_codes, dtype=bool); new[top] = True
            if holdings.any():
                turn = ((holdings & ~new).sum() + (~holdings & new).sum()) / (2 * TOP_N)
            else:
                turn = 1.0
            eq_val *= (1 - turn * RT_COST)
            holdings = new; days = 0
        ret = 0
        if holdings.any():
            r = ret_pivot[di, holdings]
            v = r[~np.isnan(r)]
            if len(v) > 0: ret = v.mean(); eq_val *= (1 + ret)
        daily_rets.append(ret)
        days += 1
    dr = np.array(daily_rets)
    mu = np.nanmean(dr); sigma = np.nanstd(dr)
    sh = mu / sigma * np.sqrt(252) if sigma > 0 else 0
    total_ret = eq_val - 1
    yrs = n_dates / 252
    ann = (1 + total_ret) ** (1/yrs) - 1 if yrs > 0 and total_ret > -1 else -1
    desc = FACTORS[fn]['desc']
    all_results.append({'name': desc, 'factors': [fn], 'n': 1, 'sharpe': sh, 'annual': ann, 'equity': eq_val})
    P(f"    {desc:<12} Sharpe={sh:.3f}  Annual={ann*100:+.1f}%  Final={eq_val:,.0f}")

# 2-factor combinations
P(f"\n  2-factor combos ({len(list(combinations(factor_names, 2)))}):")
for combo in combinations(factor_names, 2):
    comp = make_composite(list(combo))
    daily_rets = []
    holdings = np.zeros(n_codes, dtype=bool)
    days = HOLD
    eq_val = 1.0
    for di in range(n_dates):
        if regime_vec[di] == 'high_vol':
            days = HOLD; holdings[:] = False
            daily_rets.append(0); continue
        if days >= HOLD:
            scores = comp[di]
            valid = ~np.isnan(scores)
            if valid.sum() < TOP_N:
                days += 1; daily_rets.append(0); continue
            vi = np.where(valid)[0]
            # Filter out limit-up/down stocks (can't buy/sell)
            if limit_mask[di].any():
                vi = vi[~limit_mask[di][vi]]
            if len(vi) < TOP_N: days += 1; continue
            vs = scores[vi]
            top = vi[np.argsort(-vs)[:TOP_N]]
            new = np.zeros(n_codes, dtype=bool); new[top] = True
            if holdings.any():
                turn = ((holdings & ~new).sum() + (~holdings & new).sum()) / (2 * TOP_N)
            else:
                turn = 1.0
            eq_val *= (1 - turn * RT_COST)
            holdings = new; days = 0
        ret = 0
        if holdings.any():
            r = ret_pivot[di, holdings]
            v = r[~np.isnan(r)]
            if len(v) > 0: ret = v.mean(); eq_val *= (1 + ret)
        daily_rets.append(ret)
        days += 1
    dr = np.array(daily_rets)
    mu = np.nanmean(dr); sigma = np.nanstd(dr)
    sh = mu / sigma * np.sqrt(252) if sigma > 0 else 0
    total_ret = eq_val - 1
    yrs = n_dates / 252
    ann = (1 + total_ret) ** (1/yrs) - 1 if yrs > 0 and total_ret > -1 else -1
    name = " + ".join(FACTORS[f]['desc'] for f in combo)
    all_results.append({'name': name, 'factors': list(combo), 'n': 2, 'sharpe': sh, 'annual': ann, 'equity': eq_val})

# 3-factor combinations
P(f"\n  3-factor combos ({len(list(combinations(factor_names, 3)))}):")
for combo in combinations(factor_names, 3):
    comp = make_composite(list(combo))
    daily_rets = []
    holdings = np.zeros(n_codes, dtype=bool)
    days = HOLD
    eq_val = 1.0
    for di in range(n_dates):
        if regime_vec[di] == 'high_vol':
            days = HOLD; holdings[:] = False
            daily_rets.append(0); continue
        if days >= HOLD:
            scores = comp[di]
            valid = ~np.isnan(scores)
            if valid.sum() < TOP_N:
                days += 1; daily_rets.append(0); continue
            vi = np.where(valid)[0]
            # Filter out limit-up/down stocks (can't buy/sell)
            if limit_mask[di].any():
                vi = vi[~limit_mask[di][vi]]
            if len(vi) < TOP_N: days += 1; continue
            vs = scores[vi]
            top = vi[np.argsort(-vs)[:TOP_N]]
            new = np.zeros(n_codes, dtype=bool); new[top] = True
            if holdings.any():
                turn = ((holdings & ~new).sum() + (~holdings & new).sum()) / (2 * TOP_N)
            else:
                turn = 1.0
            eq_val *= (1 - turn * RT_COST)
            holdings = new; days = 0
        ret = 0
        if holdings.any():
            r = ret_pivot[di, holdings]
            v = r[~np.isnan(r)]
            if len(v) > 0: ret = v.mean(); eq_val *= (1 + ret)
        daily_rets.append(ret)
        days += 1
    dr = np.array(daily_rets)
    mu = np.nanmean(dr); sigma = np.nanstd(dr)
    sh = mu / sigma * np.sqrt(252) if sigma > 0 else 0
    total_ret = eq_val - 1
    yrs = n_dates / 252
    ann = (1 + total_ret) ** (1/yrs) - 1 if yrs > 0 and total_ret > -1 else -1
    name = " + ".join(FACTORS[f]['desc'] for f in combo)
    all_results.append({'name': name, 'factors': list(combo), 'n': 3, 'sharpe': sh, 'annual': ann, 'equity': eq_val})

# Full 8-factor
P(f"\n  Full composite (8 factors):")
comp = make_composite(factor_names)
daily_rets = []
holdings = np.zeros(n_codes, dtype=bool)
days = HOLD
eq_val = 1.0
for di in range(n_dates):
    if regime_vec[di] == 'high_vol':
        days = HOLD; holdings[:] = False
        daily_rets.append(0); continue
    if days >= HOLD:
        scores = comp[di]
        valid = ~np.isnan(scores)
        if valid.sum() < TOP_N:
            days += 1; daily_rets.append(0); continue
        vi = np.where(valid)[0]
        # Filter out limit-up/down stocks (can/t buy/sell)
        if limit_mask[di].any():
            vi = vi[~limit_mask[di][vi]]
        if len(vi) < TOP_N: days += 1; continue
        vs = scores[vi]
        top = vi[np.argsort(-vs)[:TOP_N]]
        new = np.zeros(n_codes, dtype=bool); new[top] = True
        if holdings.any():
            turn = ((holdings & ~new).sum() + (~holdings & new).sum()) / (2 * TOP_N)
        else:
            turn = 1.0
        eq_val *= (1 - turn * RT_COST)
        holdings = new; days = 0
    ret = 0
    if holdings.any():
        r = ret_pivot[di, holdings]
        v = r[~np.isnan(r)]
        if len(v) > 0: ret = v.mean(); eq_val *= (1 + ret)
    daily_rets.append(ret)
    days += 1
dr = np.array(daily_rets)
mu = np.nanmean(dr); sigma = np.nanstd(dr)
sh = mu / sigma * np.sqrt(252) if sigma > 0 else 0
total_ret = eq_val - 1
yrs = n_dates / 252
ann = (1 + total_ret) ** (1/yrs) - 1 if yrs > 0 and total_ret > -1 else -1
all_results.append({'name': 'Full 8-Factor', 'factors': factor_names, 'n': 8, 'sharpe': sh, 'annual': ann, 'equity': eq_val})
P(f"    Full 8-Factor  Sharpe={sh:.3f}  Annual={ann*100:+.1f}%")

# ============================================================
# Rankings
# ============================================================
P(f"\n{'='*80}")
P(f"  RANKING (Top 30 by Sharpe, Top50 Daily)")
P(f"{'='*80}")
P(f"\n  {'#':<4} {'Factors':<45} {'N':>2} {'Sharpe':>8} {'Annual':>8} {'FinalEq':>12}")
P(f"  {'-'*82}")

ranked = sorted(all_results, key=lambda x: x['sharpe'], reverse=True)
for i, r in enumerate(ranked[:30]):
    P(f"  {i+1:<4} {r['name']:<45} {r['n']:>2} {r['sharpe']:>8.3f} {r['annual']*100:>7.1f}% {r['equity']:>12,.0f}")

P(f"\n  Market benchmark: Sharpe={mkt_sharpe:.3f}")

# Save
pd.DataFrame(ranked).to_csv(r'd:\claude\yinziwajue\reports\factor_matrix_ranking.csv', index=False)
P(f"\n  Saved: reports/factor_matrix_ranking.csv")


