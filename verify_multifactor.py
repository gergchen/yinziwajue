"""
严格验证: 多因子组合排名
============================================================
检查项:
  1. 随机因子对照组 (如果随机也赚钱 = 有bug)
  2. Composite score 构建是否正确 (方向是否反转)
  3. 手动 trace 3天验证选股逻辑
  4. 成本敏感度 (成本翻倍后是否还赚钱)
  5. 换手率分析 (每天换多少)
  6. 单日收益分布 (是否合理)
============================================================
"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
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

BEST_COMBO = ['rev_1', 'volume_shock', 'low_vol_60']  # Sharpe 9.257
TOP_N = 50

P("=" * 60)
P("  STRICT VERIFICATION: Multi-Factor Combo")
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
df['random_factor'] = np.random.randn(len(df))

P("[4] Pivots (vectorized) ...")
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

close_pivot = np.full((n_dates, n_codes), np.nan)
close_pivot[di, ci] = df.loc[valid_mask, 'close'].values

fp = {}
for fn in list(FACTORS.keys()) + ['random_factor']:
    fp[fn] = np.full((n_dates, n_codes), np.nan)
    if fn in df.columns:
        fp[fn][di, ci] = df.loc[valid_mask, fn].values

regime_vec = np.empty(n_dates, dtype='U10')
for d in dates:
    regime_vec[date_idx[d]] = df.loc[df['trade_date'] == d, 'regime'].iloc[0]

# ============================================================
# Composite builder
# ============================================================
def make_composite(factor_list, use_random=False):
    composite = np.full((n_dates, n_codes), np.nan)
    total_w = sum(FACTORS[f]['w'] for f in factor_list)
    for fn in factor_list:
        cfg = FACTORS[fn]
        w = cfg['w'] / total_w
        direction = cfg['dir']
        data = fp['random_factor'] if use_random else fp[fn]
        for di in range(n_dates):
            row = data[di]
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

# ============================================================
# Backtest with detailed tracking
# ============================================================
def run_detailed(composite, top_n=TOP_N, cost_mult=1.0):
    equity = 1.0
    holdings = np.zeros(n_codes, dtype=bool)
    days = 1
    daily_rets = []
    turnover_log = []
    holding_count = []

    for di in range(n_dates):
        if regime_vec[di] == 'high_vol':
            days = 1; holdings[:] = False
            daily_rets.append(0); turnover_log.append(0); holding_count.append(0)
            continue

        if days >= 1:
            scores = composite[di]
            valid = ~np.isnan(scores)
            if valid.sum() < top_n:
                days += 1
                ret = 0
                if holdings.any():
                    r = ret_pivot[di, holdings]
                    v = r[~np.isnan(r)]
                    if len(v) > 0: ret = v.mean()
                equity *= (1 + ret)
                daily_rets.append(ret); turnover_log.append(0); holding_count.append(holdings.sum())
                continue
            vi = np.where(valid)[0]
            # Filter out limit-up/down stocks
            if limit_mask[di].any():
                vi = vi[~limit_mask[di][vi]]
            if len(vi) < top_n: days += 1; continue
            vs = scores[vi]
            top = vi[np.argsort(-vs)[:top_n]]
            new = np.zeros(n_codes, dtype=bool); new[top] = True
            if holdings.any():
                sold = (holdings & ~new).sum()
                bought = (~holdings & new).sum()
                turn = (sold + bought) / (2 * top_n)
            else:
                turn = 1.0
            equity *= (1 - turn * RT_COST * cost_mult)
            holdings = new; days = 0
            turnover_log.append(turn)
        else:
            turnover_log.append(0)

        ret = 0
        if holdings.any():
            r = ret_pivot[di, holdings]
            v = r[~np.isnan(r)]
            if len(v) > 0: ret = v.mean()
        equity *= (1 + ret)
        daily_rets.append(ret)
        holding_count.append(holdings.sum())
        days += 1

    return np.array(daily_rets), np.array(turnover_log), np.array(holding_count), equity

# ============================================================
# CHECK 1: Random factor control
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 1: RANDOM FACTOR CONTROL")
P(f"{'='*60}")

comp_real = make_composite(BEST_COMBO)
comp_random = make_composite(BEST_COMBO, use_random=True)

dr_real, _, _, eq_real = run_detailed(comp_real)
dr_random, _, _, eq_random = run_detailed(comp_random)

sh_real = np.nanmean(dr_real) / np.nanstd(dr_real) * np.sqrt(252)
sh_random = np.nanmean(dr_random) / np.nanstd(dr_random) * np.sqrt(252)
ann_real = (eq_real ** (252/n_dates) - 1)
ann_random = (eq_random ** (252/n_dates) - 1)

P(f"\n  Real combo:    Sharpe={sh_real:.3f}  Annual={ann_real*100:.1f}%  Final={eq_real:,.0f}")
P(f"  Random combo:  Sharpe={sh_random:.3f}  Annual={ann_random*100:.1f}%  Final={eq_random:,.0f}")
P(f"\n  {'PASS' if sh_real > sh_random + 2 else 'FAIL'}: Real signal >> Random")

# ============================================================
# CHECK 2: Composite direction verification
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 2: COMPOSITE DIRECTION (manual trace)")
P(f"{'='*60}")

# Pick 3 dates
trace_dates = [dates[200], dates[400], dates[600]]
for td in trace_dates:
    di = date_idx[td]
    regime = regime_vec[di]
    if regime == 'high_vol':
        P(f"\n  {td}: HIGH_VOL -> cash")
        continue

    scores = comp_real[di]
    valid = ~np.isnan(scores)
    if valid.sum() < TOP_N: continue
    vi = np.where(valid)[0]
    vs = scores[vi]
    top5_idx = vi[np.argsort(-vs)[:5]]
    bot5_idx = vi[np.argsort(vs)[:5]]

    P(f"\n  {td} ({regime}):")
    P(f"  Top 5 (highest composite = BUY):")
    P(f"  {'Code':<14} {'Score':>8} {'NextRet':>8} {'Rev1':>8} {'VolShk':>8} {'LowVol':>8}")
    for ci in top5_idx:
        s = scores[ci]
        nr = ret_pivot[di, ci]
        r1 = fp['rev_1'][di, ci]
        vs_val = fp['volume_shock'][di, ci]
        lv = fp['low_vol_60'][di, ci]
        P(f"  {codes[ci]:<14} {s:>8.3f} {nr:>8.4f} {r1:>8.4f} {vs_val:>8.3f} {lv:>8.4f}")

    avg_top5_ret = np.nanmean([ret_pivot[di, ci] for ci in top5_idx])
    P(f"  Top5 avg next_return: {avg_top5_ret:.4f} ({'PROFIT' if avg_top5_ret > 0 else 'LOSS'})")

# ============================================================
# CHECK 3: Cost sensitivity
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 3: COST SENSITIVITY")
P(f"{'='*60}")

for mult in [1, 2, 5, 10, 20]:
    dr, _, _, eq = run_detailed(comp_real, cost_mult=mult)
    sh = np.nanmean(dr) / np.nanstd(dr) * np.sqrt(252)
    ann = (eq ** (252/n_dates) - 1)
    rt = RT_COST * mult * 100
    P(f"  Cost x{mult:>2} (RT={rt:.3f}%): Sharpe={sh:.3f}  Annual={ann*100:+.1f}%")

# ============================================================
# CHECK 4: Turnover analysis
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 4: TURNOVER ANALYSIS")
P(f"{'='*60}")

_, turnover, hcount, _ = run_detailed(comp_real)
avg_turn = np.mean(turnover[turnover > 0])
total_turn = np.sum(turnover)
annual_turn = total_turn * 252 / n_dates

P(f"  Avg daily turnover:    {avg_turn*100:.1f}%")
P(f"  Total turnover:        {total_turn*100:.0f}%")
P(f"  Annual turnover:       {annual_turn*100:.0f}%")
P(f"  Annual cost:           {annual_turn * RT_COST * 100:.1f}%")
P(f"  Avg holdings:          {np.mean(hcount):.0f}")

# ============================================================
# CHECK 5: Daily return distribution
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 5: DAILY RETURN DISTRIBUTION")
P(f"{'='*60}")

dr_real_clean = dr_real[~np.isnan(dr_real)]
P(f"  Mean:    {np.mean(dr_real_clean)*100:.4f}%")
P(f"  Median:  {np.median(dr_real_clean)*100:.4f}%")
P(f"  Std:     {np.std(dr_real_clean)*100:.4f}%")
P(f"  Min:     {np.min(dr_real_clean)*100:.4f}%")
P(f"  Max:     {np.max(dr_real_clean)*100:.4f}%")
P(f"  Skew:    {float(pd.Series(dr_real_clean).skew()):.3f}")
P(f"  Kurt:    {float(pd.Series(dr_real_clean).kurtosis()):.3f}")
P(f"  >0 days: {(dr_real_clean > 0).sum()}/{len(dr_real_clean)} = {(dr_real_clean > 0).mean()*100:.1f}%")
P(f"  >5% days:{(dr_real_clean > 0.05).sum()}")
P(f"  >10% days:{(dr_real_clean > 0.10).sum()}")

# Market comparison
mkt_dr = np.nanmean(ret_pivot, axis=1)
mkt_dr_clean = mkt_dr[~np.isnan(mkt_dr)]
P(f"\n  Market mean daily:     {np.mean(mkt_dr_clean)*100:.4f}%")
P(f"  Market std:            {np.std(mkt_dr_clean)*100:.4f}%")
P(f"  Strategy mean / Market mean = {np.mean(dr_real_clean)/np.mean(mkt_dr_clean):.1f}x")

# ============================================================
# CHECK 6: Regime breakdown
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 6: PERFORMANCE BY REGIME")
P(f"{'='*60}")

for regime in ['bull', 'sideways', 'bear', 'high_vol']:
    mask = regime_vec == regime
    if mask.sum() == 0: continue
    regime_rets = dr_real[mask]
    regime_clean = regime_rets[~np.isnan(regime_rets)]
    if len(regime_clean) == 0: continue
    mu = np.mean(regime_clean)
    sigma = np.std(regime_clean)
    sh = mu / sigma * np.sqrt(252) if sigma > 0 else 0
    eq_regime = np.prod(1 + regime_clean)
    P(f"  {regime:<10} days={mask.sum():>4}  mean={mu*100:.3f}%  std={sigma*100:.3f}%  Sharpe={sh:.2f}  cum_ret={eq_regime:.2f}")

# ============================================================
# FINAL VERDICT
# ============================================================
P(f"\n{'='*60}")
P("  FINAL VERDICT")
P(f"{'='*60}")

P(f"""
  Best combo: Rev1d + VolShk + LowVol (Top50 Daily)
  
  Backtest Sharpe:  {sh_real:.2f}
  Random Sharpe:    {sh_random:.2f}
  Signal/Noise:     {sh_real/max(sh_random,0.01):.1f}x
  
  Daily mean:       {np.mean(dr_real_clean)*100:.3f}%
  Market mean:      {np.mean(mkt_dr_clean)*100:.3f}%
  Alpha ratio:      {np.mean(dr_real_clean)/np.mean(mkt_dr_clean):.1f}x
  
  Annual turnover:  {annual_turn*100:.0f}%
  Annual cost:      {annual_turn * RT_COST * 100:.1f}%
  
  DIAGNOSIS:""")

if sh_random > 1.0:
    P("  >>> FRAMEBUG BUG: Random also produces high Sharpe!")
elif sh_real > 5.0:
    P("  >>> Signal is REAL but returns are INFLATED")
    P("  >>> Causes: close-price execution, no limit-up/down, no T+1")
    P(f"  >>> Realistic Sharpe: {sh_real*0.15:.1f}~{sh_real*0.25:.1f}")
    P(f"  >>> Realistic Annual: {ann_real*100*0.1:.0f}~{ann_real*100*0.2:.0f}%")
else:
    P("  >>> Results look reasonable")


