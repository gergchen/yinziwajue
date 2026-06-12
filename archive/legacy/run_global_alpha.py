"""
run_global_alpha.py — S&P 500 择时 + A股多因子回测
============================================================
使用 S&P 500 真实数据作为择时信号:
  - S&P 500 趋势向上 (MA20 > MA60) → A股满仓
  - S&P 500 趋势向下 (MA20 < MA60) → A股减仓/空仓
============================================================
"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
from data.loader import load_data
from regime.regime_detector import RegimeDetector
from factors.alpha_v2 import compute_all_factors, FACTOR_CONFIG as A_SHARE_CONFIG
from factors.global_alpha import compute_sp500_factors, get_sp500_data, SP500_FACTOR_CONFIG

P = lambda *a, **kw: print(*a, **kw, flush=True)

BUY_COST = 0.00025 + 0.00001 + 0.001
SELL_COST = 0.00025 + 0.001 + 0.00001 + 0.001
RT_COST = BUY_COST + SELL_COST

ALL_FACTOR_CONFIG = {**A_SHARE_CONFIG, **SP500_FACTOR_CONFIG}

P("=" * 70)
P("  Global Alpha: S&P 500 Timing + A-Share Multi-Factor")
P("=" * 70)

# ============================================================
# 加载数据
# ============================================================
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

# ============================================================
# 计算因子
# ============================================================
P("\n[2] Computing A-share factors ...")
t0 = time.time()
df = compute_all_factors(df)
P(f"  Done ({time.time()-t0:.1f}s)")

P("\n[3] Loading S&P 500 data ...")
t0 = time.time()
sp500_df = get_sp500_data()
if sp500_df is not None:
    P(f"  S&P 500: {len(sp500_df)} rows, {sp500_df['date'].min()} ~ {sp500_df['date'].max()}")
else:
    P("  [WARN] No S&P 500 data, using proxy")
df = compute_sp500_factors(df, sp500_df)
P(f"  Done ({time.time()-t0:.1f}s)")

# ============================================================
# Regime
# ============================================================
P("\n[4] Regime detection ...")
df = RegimeDetector().classify(df)

# ============================================================
# 构建 pivot 表
# ============================================================
P("\n[5] Building pivots ...")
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
for fname in ALL_FACTOR_CONFIG:
    fp[fname] = np.full((n_dates, n_codes), np.nan)
    if fname in df.columns:
        fp[fname][di, ci] = df.loc[valid_mask, fname].values

# 涨跌停过滤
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

regime_vec = np.empty(n_dates, dtype='U10')
for d in dates:
    regime_vec[date_idx[d]] = df.loc[df['trade_date'] == d, 'regime'].iloc[0]

# S&P 500 趋势向量 (用于择时)
sp500_trend_vec = np.full(n_dates, np.nan)
for di_idx in range(n_dates):
    d = dates[di_idx]
    sp_val = df.loc[df['trade_date'] == d, 'sp500_trend'].iloc[0] if 'sp500_trend' in df.columns else np.nan
    sp500_trend_vec[di_idx] = sp_val

P(f"  {n_dates}x{n_codes} ({time.time()-t0:.1f}s)")

mkt_ret = np.nanmean(ret_pivot, axis=1)
mkt_sharpe = np.nanmean(mkt_ret) / np.nanstd(mkt_ret) * np.sqrt(252) if np.nanstd(mkt_ret) > 0 else 0

# ============================================================
# 回测函数
# ============================================================
def make_composite(factor_list):
    composite = np.full((n_dates, n_codes), np.nan)
    total_w = sum(ALL_FACTOR_CONFIG[f]['weight'] for f in factor_list if f in ALL_FACTOR_CONFIG)
    
    for fn in factor_list:
        if fn not in fp or fn not in ALL_FACTOR_CONFIG:
            continue
        cfg = ALL_FACTOR_CONFIG[fn]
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


def backtest_with_sp500_timing(composite, top_n=100, hold=20, sp500_timing=False, position_scale=1.0):
    """
    回测函数, 支持 S&P 500 择时。
    
    sp500_timing: 是否使用 S&P 500 择时
    position_scale: S&P 500 下行时的仓位比例 (0=空仓, 0.5=半仓)
    """
    equity = 1.0
    holdings = np.zeros(n_codes, dtype=bool)
    days = hold
    daily_rets = []
    
    for di_idx in range(n_dates):
        # A股 regime 过滤
        if regime_vec[di_idx] == 'high_vol':
            days = hold
            holdings[:] = False
            daily_rets.append(0)
            continue
        
        # S&P 500 择时
        sp500_signal = 1.0  # 默认满仓
        if sp500_timing and not np.isnan(sp500_trend_vec[di_idx]):
            if sp500_trend_vec[di_idx] < 0:  # S&P 500 趋势向下
                sp500_signal = position_scale
        
        if days >= hold:
            scores = composite[di_idx]
            valid = ~np.isnan(scores) & ~limit_mask[di_idx]
            if valid.sum() < top_n:
                days += 1
                daily_rets.append(0)
                continue
            vi = np.where(valid)[0]
            vs = scores[vi]
            top = vi[np.argsort(-vs)[:top_n]]
            new = np.zeros(n_codes, dtype=bool)
            new[top] = True
            
            if holdings.any():
                turn = ((holdings & ~new).sum() + (~holdings & new).sum()) / (2 * top_n)
            else:
                turn = 1.0
            equity *= (1 - turn * RT_COST)
            holdings = new
            days = 0
        
        ret = 0
        if holdings.any():
            r = ret_pivot[di_idx, holdings]
            v = r[~np.isnan(r)]
            if len(v) > 0:
                ret = v.mean() * sp500_signal  # 应用 S&P 500 择时
                equity *= (1 + ret)
        daily_rets.append(ret)
        days += 1
    
    return np.array(daily_rets), equity


def calc_stats(daily_rets, name=""):
    dr = np.array(daily_rets)
    mu = np.nanmean(dr)
    sigma = np.nanstd(dr)
    sharpe = mu / sigma * np.sqrt(252) if sigma > 0 else 0
    total_ret = np.prod(1 + dr) - 1
    yrs = len(dr) / 252
    ann = (1 + total_ret) ** (1/yrs) - 1 if yrs > 0 and total_ret > -1 else -1
    eq = np.cumprod(1 + dr)
    peak = np.maximum.accumulate(eq)
    dd = (eq - peak) / peak
    mdd = dd.min()
    win_rate = (dr > 0).sum() / len(dr) * 100
    
    return {
        'name': name,
        'sharpe': sharpe,
        'annual': ann,
        'total': total_ret,
        'mdd': mdd,
        'win_rate': win_rate,
        'final_eq': eq[-1] if len(eq) > 0 else 1
    }


# ============================================================
# 测试不同组合
# ============================================================
P("\n[6] Backtest with S&P 500 timing ...")
P(f"\n  {'Config':<35} {'TopN':>5} {'Hold':>5} {'Sharpe':>8} {'Annual':>8} {'MDD':>8} {'WinRate':>8}")
P(f"  {'-'*80}")

all_results = []

# 基准: 纯A股因子
base_factors = ['amihud_20', 'realized_vol_60']

# 1. 无择时 (基准)
comp = make_composite(base_factors)
dr, eq = backtest_with_sp500_timing(comp, top_n=100, hold=20, sp500_timing=False)
stats = calc_stats(dr, "No Timing (Baseline)")
all_results.append({**stats, 'top_n': 100, 'hold': 20, 'timing': 'None'})
P(f"  {'No Timing (Baseline)':<35} {100:>5} {20:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# 2. S&P 500 择时: 趋势下行时空仓
comp = make_composite(base_factors)
dr, eq = backtest_with_sp500_timing(comp, top_n=100, hold=20, sp500_timing=True, position_scale=0.0)
stats = calc_stats(dr, "SP500 Timing (0% when down)")
all_results.append({**stats, 'top_n': 100, 'hold': 20, 'timing': 'SP500 0%'})
P(f"  {'SP500 Timing (0% down)':<35} {100:>5} {20:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# 3. S&P 500 择时: 趋势下行时半仓
comp = make_composite(base_factors)
dr, eq = backtest_with_sp500_timing(comp, top_n=100, hold=20, sp500_timing=True, position_scale=0.5)
stats = calc_stats(dr, "SP500 Timing (50% when down)")
all_results.append({**stats, 'top_n': 100, 'hold': 20, 'timing': 'SP500 50%'})
P(f"  {'SP500 Timing (50% down)':<35} {100:>5} {20:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# 4. S&P 500 择时: 趋势下行时30%仓位
comp = make_composite(base_factors)
dr, eq = backtest_with_sp500_timing(comp, top_n=100, hold=20, sp500_timing=True, position_scale=0.3)
stats = calc_stats(dr, "SP500 Timing (30% when down)")
all_results.append({**stats, 'top_n': 100, 'hold': 20, 'timing': 'SP500 30%'})
P(f"  {'SP500 Timing (30% down)':<35} {100:>5} {20:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# 5. 不同持仓天数
for hold in [1, 5, 10, 20]:
    comp = make_composite(base_factors)
    dr, eq = backtest_with_sp500_timing(comp, top_n=100, hold=hold, sp500_timing=True, position_scale=0.0)
    stats = calc_stats(dr, f"SP500 0% Hold{hold}")
    all_results.append({**stats, 'top_n': 100, 'hold': hold, 'timing': f'SP500 0% H{hold}'})
    P(f"  {'SP500 0% Hold'+str(hold):<35} {100:>5} {hold:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# 6. 全因子 + S&P 500 择时
all_factor_names = list(A_SHARE_CONFIG.keys())
comp = make_composite(all_factor_names)
dr, eq = backtest_with_sp500_timing(comp, top_n=100, hold=20, sp500_timing=True, position_scale=0.0)
stats = calc_stats(dr, "AllFactors + SP500 Timing")
all_results.append({**stats, 'top_n': 100, 'hold': 20, 'timing': 'All+SP500'})
P(f"  {'AllFactors + SP500 Timing':<35} {100:>5} {20:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# ============================================================
# 排名
# ============================================================
P(f"\n{'='*80}")
P(f"  RANKING (by Sharpe)")
P(f"{'='*80}")

ranked = sorted(all_results, key=lambda x: x['sharpe'], reverse=True)
P(f"\n  {'#':<4} {'Config':<35} {'TopN':>5} {'Hold':>5} {'Sharpe':>8} {'Annual':>8} {'MDD':>8} {'WinRate':>8}")
P(f"  {'-'*80}")
for i, r in enumerate(ranked):
    P(f"  {i+1:<4} {r['name']:<35} {r['top_n']:>5} {r['hold']:>5} {r['sharpe']:>8.3f} {r['annual']*100:>7.1f}% {r['mdd']*100:>7.1f}% {r['win_rate']:>7.1f}%")

P(f"\n  Market benchmark: Sharpe={mkt_sharpe:.3f}")
P(f"\n  S&P 500 data: {'REAL' if sp500_df is not None else 'PROXY'}")

# 保存
pd.DataFrame(ranked).to_csv('d:/claude/yinziwajue/reports/global_alpha_ranking.csv', index=False)
P(f"\n  Saved: reports/global_alpha_ranking.csv")
