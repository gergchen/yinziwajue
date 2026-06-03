"""
run_alpha_v2.py — Alpha V2 因子回测
============================================================
使用基于学术验证的A股有效因子, 过滤涨跌停后回测。
============================================================
"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
from data.loader import load_data
from regime.regime_detector import RegimeDetector
from factors.alpha_v2 import compute_all_factors, FACTOR_CONFIG

P = lambda *a, **kw: print(*a, **kw, flush=True)

# 交易成本
BUY_COST = 0.00025 + 0.00001 + 0.001   # 佣金 + 过户费 + 印花税(买)
SELL_COST = 0.00025 + 0.001 + 0.00001 + 0.001  # 佣金 + 印花税 + 过户费 + 滑点
RT_COST = BUY_COST + SELL_COST

TOP_N_LIST = [30, 50, 100]
HOLD_LIST = [1, 5, 20]

P("=" * 70)
P("  Alpha V2 Factor Backtest")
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

# 流动性过滤
avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()
n_stocks = df['ts_code'].nunique()
P(f"  {n_raw} -> {n_stocks} stocks ({time.time()-t0:.1f}s)")

# ============================================================
# 计算因子
# ============================================================
P("\n[2] Computing factors ...")
t0 = time.time()
df = compute_all_factors(df)
P(f"  Done ({time.time()-t0:.1f}s)")

# ============================================================
# Regime
# ============================================================
P("\n[3] Regime detection ...")
df = RegimeDetector().classify(df)

# ============================================================
# 构建 pivot 表
# ============================================================
P("\n[4] Building pivots ...")
t0 = time.time()
dates = sorted(df['trade_date'].unique())
codes = sorted(df['ts_code'].unique())
n_dates, n_codes = len(dates), len(codes)
date_idx = {d: i for i, d in enumerate(dates)}
code_idx = {c: i for i, c in enumerate(codes)}

# 向量化 pivot 创建
date_indices = df['trade_date'].map(date_idx).values
code_indices = df['ts_code'].map(code_idx).values
valid_mask = (~pd.isna(date_indices)) & (~pd.isna(code_indices))
di = date_indices[valid_mask].astype(int)
ci = code_indices[valid_mask].astype(int)

ret_pivot = np.full((n_dates, n_codes), np.nan)
ret_pivot[di, ci] = df.loc[valid_mask, 'next_return'].values

# 因子 pivot
fp = {}
for fname in FACTOR_CONFIG:
    fp[fname] = np.full((n_dates, n_codes), np.nan)
    if fname in df.columns:
        fp[fname][di, ci] = df.loc[valid_mask, fname].values

# 构建涨跌停过滤 mask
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

# Regime 向量
regime_vec = np.empty(n_dates, dtype='U10')
for d in dates:
    regime_vec[date_idx[d]] = df.loc[df['trade_date'] == d, 'regime'].iloc[0]

P(f"  {n_dates}x{n_codes} ({time.time()-t0:.1f}s)")

# 市场基准
mkt_ret = np.nanmean(ret_pivot, axis=1)
mkt_sharpe = np.nanmean(mkt_ret) / np.nanstd(mkt_ret) * np.sqrt(252) if np.nanstd(mkt_ret) > 0 else 0

# ============================================================
# 单因子 IC 计算
# ============================================================
P("\n[5] Single factor IC analysis ...")
P(f"\n  {'Factor':<20} {'IC_mean':>10} {'IC_std':>10} {'ICIR':>10} {'Category':>12}")
P(f"  {'-'*65}")

factor_ic = {}
for fname, cfg in FACTOR_CONFIG.items():
    if fname not in fp:
        continue
    
    # 逐日截面 IC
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
        factor_ic[fname] = {'ic_mean': ic_mean, 'ic_std': ic_std, 'icir': icir}
        P(f"  {fname:<20} {ic_mean:>10.4f} {ic_std:>10.4f} {icir:>10.4f} {cfg['category']:>12}")

# ============================================================
# 组合回测
# ============================================================
P("\n[6] Combination backtest ...")

def make_composite(factor_list):
    """构建因子组合评分"""
    composite = np.full((n_dates, n_codes), np.nan)
    total_w = sum(FACTOR_CONFIG[f]['weight'] for f in factor_list if f in FACTOR_CONFIG)
    
    for fn in factor_list:
        if fn not in fp or fn not in FACTOR_CONFIG:
            continue
        cfg = FACTOR_CONFIG[fn]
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
    """回测函数"""
    equity = 1.0
    holdings = np.zeros(n_codes, dtype=bool)
    days = hold
    daily_rets = []
    
    for di_idx in range(n_dates):
        if regime_vec[di_idx] == 'high_vol':
            days = hold
            holdings[:] = False
            daily_rets.append(0)
            continue
        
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
                ret = v.mean()
                equity *= (1 + ret)
        daily_rets.append(ret)
        days += 1
    
    return np.array(daily_rets), equity


def calc_stats(daily_rets, name=""):
    """计算回测统计"""
    dr = np.array(daily_rets)
    mu = np.nanmean(dr)
    sigma = np.nanstd(dr)
    sharpe = mu / sigma * np.sqrt(252) if sigma > 0 else 0
    total_ret = np.prod(1 + dr) - 1
    yrs = len(dr) / 252
    ann = (1 + total_ret) ** (1/yrs) - 1 if yrs > 0 and total_ret > -1 else -1
    # 最大回撤
    eq = np.cumprod(1 + dr)
    peak = np.maximum.accumulate(eq)
    dd = (eq - peak) / peak
    mdd = dd.min()
    # 胜率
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
# 测试不同因子组合
# ============================================================
P(f"\n  {'Config':<25} {'TopN':>5} {'Hold':>5} {'Sharpe':>8} {'Annual':>8} {'MDD':>8} {'WinRate':>8}")
P(f"  {'-'*70}")

all_results = []

# 1. 低波动单因子 (已验证有效)
low_vol_factors = ['realized_vol_60']
for top_n in TOP_N_LIST:
    for hold in HOLD_LIST:
        comp = make_composite(low_vol_factors)
        dr, eq = backtest(comp, top_n=top_n, hold=hold)
        stats = calc_stats(dr, f"LowVol60")
        all_results.append({**stats, 'top_n': top_n, 'hold': hold, 'factors': low_vol_factors})
        P(f"  {'LowVol60':<25} {top_n:>5} {hold:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# 2. Amihud + 低波动
combo1 = ['amihud_20', 'realized_vol_60']
for top_n in TOP_N_LIST:
    for hold in HOLD_LIST:
        comp = make_composite(combo1)
        dr, eq = backtest(comp, top_n=top_n, hold=hold)
        stats = calc_stats(dr, f"Amihud+LowVol")
        all_results.append({**stats, 'top_n': top_n, 'hold': hold, 'factors': combo1})
        P(f"  {'Amihud+LowVol':<25} {top_n:>5} {hold:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# 3. 动量 + 低波动
combo2 = ['mom_20', 'realized_vol_60']
for top_n in TOP_N_LIST:
    for hold in HOLD_LIST:
        comp = make_composite(combo2)
        dr, eq = backtest(comp, top_n=top_n, hold=hold)
        stats = calc_stats(dr, f"Mom20+LowVol")
        all_results.append({**stats, 'top_n': top_n, 'hold': hold, 'factors': combo2})
        P(f"  {'Mom20+LowVol':<25} {top_n:>5} {hold:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# 4. 质量因子 (低波动 + 低换手)
combo3 = ['quality_score', 'turnover_ma_20']
for top_n in TOP_N_LIST:
    for hold in HOLD_LIST:
        comp = make_composite(combo3)
        dr, eq = backtest(comp, top_n=top_n, hold=hold)
        stats = calc_stats(dr, f"Quality")
        all_results.append({**stats, 'top_n': top_n, 'hold': hold, 'factors': combo3})
        P(f"  {'Quality':<25} {top_n:>5} {hold:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# 5. 多因子组合 (动量 + 波动 + 流动性)
combo4 = ['mom_20', 'realized_vol_60', 'amihud_20', 'turnover_ma_20']
for top_n in TOP_N_LIST:
    for hold in HOLD_LIST:
        comp = make_composite(combo4)
        dr, eq = backtest(comp, top_n=top_n, hold=hold)
        stats = calc_stats(dr, f"MultiFactor")
        all_results.append({**stats, 'top_n': top_n, 'hold': hold, 'factors': combo4})
        P(f"  {'MultiFactor':<25} {top_n:>5} {hold:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# 6. 全因子
all_factor_names = list(FACTOR_CONFIG.keys())
for top_n in TOP_N_LIST:
    for hold in [5, 20]:
        comp = make_composite(all_factor_names)
        dr, eq = backtest(comp, top_n=top_n, hold=hold)
        stats = calc_stats(dr, f"AllFactors")
        all_results.append({**stats, 'top_n': top_n, 'hold': hold, 'factors': all_factor_names})
        P(f"  {'AllFactors':<25} {top_n:>5} {hold:>5} {stats['sharpe']:>8.3f} {stats['annual']*100:>7.1f}% {stats['mdd']*100:>7.1f}% {stats['win_rate']:>7.1f}%")

# ============================================================
# 排名
# ============================================================
P(f"\n{'='*80}")
P(f"  RANKING (by Sharpe)")
P(f"{'='*80}")

ranked = sorted(all_results, key=lambda x: x['sharpe'], reverse=True)
P(f"\n  {'#':<4} {'Config':<25} {'TopN':>5} {'Hold':>5} {'Sharpe':>8} {'Annual':>8} {'MDD':>8} {'WinRate':>8}")
P(f"  {'-'*75}")
for i, r in enumerate(ranked[:20]):
    P(f"  {i+1:<4} {r['name']:<25} {r['top_n']:>5} {r['hold']:>5} {r['sharpe']:>8.3f} {r['annual']*100:>7.1f}% {r['mdd']*100:>7.1f}% {r['win_rate']:>7.1f}%")

P(f"\n  Market benchmark: Sharpe={mkt_sharpe:.3f}")

# 保存结果
pd.DataFrame(ranked).to_csv('d:/claude/yinziwajue/reports/alpha_v2_ranking.csv', index=False)
P(f"\n  Saved: reports/alpha_v2_ranking.csv")
