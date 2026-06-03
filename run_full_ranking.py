# -*- coding: utf-8 -*-
"""
全面因子排名系统 - 40个单因子 + 多因子组合排名
"""
import sys, os, warnings, time, json
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')

import pandas as pd, numpy as np
from data.loader import load_data
from factors.alpha_v2 import compute_all_factors, FACTOR_CONFIG
from factors.wq_alphas import compute_wq_alphas, WQ_ALPHA_CONFIG

P = lambda *a, **kw: print(*a, **kw, flush=True)

BUY_COST = 0.00025 + 0.00001 + 0.001
SELL_COST = 0.00025 + 0.001 + 0.00001 + 0.001
RT_COST = BUY_COST + SELL_COST

P("=" * 90)
P("  全面因子排名系统 v1.0")
P("=" * 90)

P("\n[1/6] 加载数据 ...")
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

P("\n[2/6] 计算 Alpha V2 因子 ...")
t0 = time.time()
df = compute_all_factors(df)
P(f"  Alpha V2 done ({time.time()-t0:.1f}s)")

P("\n[3/6] 计算 WQ Alphas ...")
t0 = time.time()
df = compute_wq_alphas(df)
P(f"  WQ done ({time.time()-t0:.1f}s)")

P("\n[4/6] 构建数据矩阵 ...")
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

returns_pivot = np.full((n_dates, n_codes), np.nan)
returns_pivot[di, ci] = df.loc[valid_mask, 'returns'].values

limit_mask = np.zeros((n_dates, n_codes), dtype=bool)
for ci_idx in range(n_codes):
    code = codes[ci_idx]
    prefix = code[:3]
    limit = 0.195 if prefix in ['300', '301', '688', '689'] else 0.095
    col = returns_pivot[:, ci_idx]
    limit_mask[:, ci_idx] = (np.abs(col) >= limit) & (~np.isnan(col))

ALL_CONFIG = {}
ALL_CONFIG.update(FACTOR_CONFIG)
ALL_CONFIG.update(WQ_ALPHA_CONFIG)

fp = {}
for fname in ALL_CONFIG:
    if fname in df.columns:
        fp[fname] = np.full((n_dates, n_codes), np.nan)
        fp[fname][di, ci] = df.loc[valid_mask, fname].values

P(f"  {n_dates} dates x {n_codes} codes ({time.time()-t0:.1f}s)")

P("\n[5/6] 计算因子IC ...")
factor_ics = {}
for fname, cfg in ALL_CONFIG.items():
    if fname not in fp:
        continue
    daily_ics = []
    direction = 1 if cfg['direction'] == 'long' else -1
    for di_idx in range(n_dates):
        f_vals = fp[fname][di_idx]
        r_vals = ret_pivot[di_idx]
        valid = ~np.isnan(f_vals) & ~np.isnan(r_vals) & ~limit_mask[di_idx]
        if valid.sum() < 50:
            continue
        ic = np.corrcoef(f_vals[valid] * direction, r_vals[valid])[0, 1]
        if not np.isnan(ic):
            daily_ics.append(ic)
    if len(daily_ics) > 50:
        ic_mean = np.mean(daily_ics)
        ic_std = np.std(daily_ics)
        icir = ic_mean / ic_std if ic_std > 0 else 0
        factor_ics[fname] = {'ic_mean': ic_mean, 'ic_std': ic_std, 'icir': icir}

def make_composite(factor_list, weight_mode='equal'):
    composite = np.full((n_dates, n_codes), np.nan)
    valid_factors = [f for f in factor_list if f in fp]
    if not valid_factors:
        return composite
    for di_idx in range(n_dates):
        scores = np.zeros(n_codes)
        count = np.zeros(n_codes)
        for fn in valid_factors:
            cfg = ALL_CONFIG[fn]
            direction = 1 if cfg['direction'] == 'long' else -1
            row = fp[fn][di_idx].copy()
            valid = ~np.isnan(row) & ~limit_mask[di_idx]
            if valid.sum() < 30:
                continue
            mu = np.nanmean(row[valid])
            sd = np.nanstd(row[valid])
            if sd < 1e-10:
                continue
            z = np.full(n_codes, np.nan)
            z[valid] = (row[valid] - mu) / sd * direction
            if weight_mode == 'ic' and fn in factor_ics:
                w = abs(factor_ics[fn]['icir'])
            else:
                w = cfg.get('weight', 1.0)
            for j in range(n_codes):
                if not np.isnan(z[j]):
                    scores[j] += z[j] * w
                    count[j] += w
        for j in range(n_codes):
            if count[j] > 0:
                composite[di_idx, j] = scores[j] / count[j]
    return composite

def backtest(composite, top_n=50, hold=20):
    equity = 1.0
    daily_rets = []
    holdings = None
    days = hold
    start_idx = max(120, 0)
    for di_idx in range(start_idx, n_dates):
        days += 1
        if days >= hold:
            row = composite[di_idx]
            valid = ~np.isnan(row) & ~limit_mask[di_idx]
            if valid.sum() < top_n:
                new = np.where(valid)[0]
            else:
                ranks = np.argsort(-row[valid])
                valid_indices = np.where(valid)[0]
                new = valid_indices[ranks[:top_n]]
            if holdings is not None and len(holdings) > 0 and len(new) > 0:
                old_set = set(holdings.tolist())
                new_set = set(new.tolist())
                overlap = len(old_set & new_set)
                max_size = max(len(old_set), len(new_set))
                turn = 1 - overlap / max_size if max_size > 0 else 0
                equity *= (1 - turn * RT_COST)
            holdings = new
            days = 0
        ret = 0
        if holdings is not None and len(holdings) > 0:
            r = ret_pivot[di_idx, holdings]
            v = r[~np.isnan(r)]
            if len(v) > 0:
                ret = v.mean()
                equity *= (1 + ret)
        daily_rets.append(ret)
    return np.array(daily_rets), equity

def calc_stats(dr, name=""):
    if len(dr) == 0:
        return {'name': name, 'sharpe': 0, 'annual': 0, 'mdd': -1, 'win': 0}
    mu = np.nanmean(dr)
    sigma = np.nanstd(dr)
    sharpe = mu / sigma * np.sqrt(252) if sigma > 0 else 0
    total_ret = np.prod(1 + dr) - 1
    yrs = len(dr) / 252
    ann = (1 + total_ret) ** (1/yrs) - 1 if yrs > 0 and total_ret > -1 else -1
    eq = np.cumprod(1 + dr)
    peak = np.maximum.accumulate(eq)
    mdd = ((eq - peak) / peak).min()
    win = (dr > 0).sum() / len(dr) * 100
    return {'name': name, 'sharpe': sharpe, 'annual': ann, 'mdd': mdd, 'win': win}

# ============================================================
# 6. 全面排名测试
# ============================================================
P("\n[6/6] 运行全面排名回测 ...")
P("=" * 90)
all_results = []

# A. 单因子
P("\n  [A] 单因子回测 (40个) ...")
for fname, cfg in sorted(ALL_CONFIG.items()):
    if fname not in fp:
        continue
    comp = make_composite([fname])
    dr, eq = backtest(comp, top_n=50, hold=20)
    stats = calc_stats(dr, fname)
    ic_info = factor_ics.get(fname, {})
    all_results.append({
        **stats, 'top_n': 50, 'hold': 20,
        'factors': [fname], 'type': 'single',
        'category': cfg['category'],
        'ic_mean': ic_info.get('ic_mean', 0),
        'icir': ic_info.get('icir', 0),
    })
    P(f"    {fname:<22} Sharpe={stats['sharpe']:.3f}  Ann={stats['annual']*100:.1f}%  IC={ic_info.get('ic_mean',0):.4f}")

# B. 今日9因子
P("\n  [B] 今日建仓9因子组合 ...")
today_factors = ['turnover_ma_20', 'vol_shock_20', 'atr_ratio', 'amihud_20',
                 'ma_gap_20', 'rev_5', 'wq_alpha24', 'wq_alpha44', 'wq_alpha54']
for top_n in [50, 100]:
    for hold in [5, 20]:
        comp = make_composite(today_factors)
        dr, eq = backtest(comp, top_n=top_n, hold=hold)
        stats = calc_stats(dr, 'TODAY_9F')
        all_results.append({
            **stats, 'top_n': top_n, 'hold': hold,
            'factors': today_factors, 'type': 'today',
            'category': 'today_combo', 'ic_mean': 0, 'icir': 0,
        })
        P(f"    Top{top_n} Hold{hold}: Sharpe={stats['sharpe']:.3f}  Ann={stats['annual']*100:.1f}%  MDD={stats['mdd']*100:.1f}%")

# C. 类别组合
P("\n  [C] 类别组合回测 ...")
categories = {}
for fname, cfg in ALL_CONFIG.items():
    cat = cfg['category']
    if cat not in categories:
        categories[cat] = []
    categories[cat].append(fname)

for cat, flist in sorted(categories.items()):
    comp = make_composite(flist)
    dr, eq = backtest(comp, top_n=50, hold=20)
    stats = calc_stats(dr, cat)
    all_results.append({
        **stats, 'top_n': 50, 'hold': 20,
        'factors': flist, 'type': 'category',
        'category': cat, 'ic_mean': 0, 'icir': 0,
    })
    P(f"    {cat:<25} ({len(flist)}F) Sharpe={stats['sharpe']:.3f}  Ann={stats['annual']*100:.1f}%")

# D. 全量
P("\n  [D] 全量组合回测 ...")
for label, flist in [
    ('ALL_V2', list(FACTOR_CONFIG.keys())),
    ('ALL_WQ', list(WQ_ALPHA_CONFIG.keys())),
    ('ALL_40', list(ALL_CONFIG.keys())),
]:
    for top_n in [50, 100]:
        for hold in [5, 20]:
            comp = make_composite(flist)
            dr, eq = backtest(comp, top_n=top_n, hold=hold)
            stats = calc_stats(dr, label)
            all_results.append({
                **stats, 'top_n': top_n, 'hold': hold,
                'factors': flist, 'type': 'full',
                'category': label, 'ic_mean': 0, 'icir': 0,
            })
            P(f"    {label:<10} Top{top_n} Hold{hold}: Sharpe={stats['sharpe']:.3f}")

# E. Top IC
P("\n  [E] Top IC因子组合 ...")
top_ic = sorted(
    [(f, factor_ics.get(f, {}).get('icir', 0)) for f in ALL_CONFIG if f in factor_ics],
    key=lambda x: abs(x[1]), reverse=True
)

for n_top in [5, 10, 15]:
    top_names = [f for f, _ in top_ic[:n_top]]
    comp = make_composite(top_names)
    dr, eq = backtest(comp, top_n=50, hold=20)
    stats = calc_stats(dr, f'TOP_IC_{n_top}')
    all_results.append({
        **stats, 'top_n': 50, 'hold': 20,
        'factors': top_names, 'type': 'top_ic',
        'category': f'TOP_IC_{n_top}', 'ic_mean': 0, 'icir': 0,
    })
    P(f"    TOP_IC_{n_top}: Sharpe={stats['sharpe']:.3f}  Ann={stats['annual']*100:.1f}%")

# F. ICIR加权
P("\n  [F] ICIR加权组合 ...")
for n_top in [5, 10, 15]:
    top_names = [f for f, _ in top_ic[:n_top]]
    comp = make_composite(top_names, weight_mode='ic')
    dr, eq = backtest(comp, top_n=50, hold=20)
    stats = calc_stats(dr, f'ICIR_W_{n_top}')
    all_results.append({
        **stats, 'top_n': 50, 'hold': 20,
        'factors': top_names, 'type': 'icir_w',
        'category': f'ICIR_W_{n_top}', 'ic_mean': 0, 'icir': 0,
    })
    P(f"    ICIR_W_{n_top}: Sharpe={stats['sharpe']:.3f}  Ann={stats['annual']*100:.1f}%")

# G. 随机对照
P("\n  [G] 随机对照组 ...")
np.random.seed(42)
random_factors = [f for f in ALL_CONFIG if f in fp]
for trial in range(3):
    random_combo = list(np.random.choice(random_factors, 5, replace=False))
    comp = make_composite(random_combo)
    dr, eq = backtest(comp, top_n=50, hold=20)
    stats = calc_stats(dr, f'RANDOM_{trial+1}')
    all_results.append({
        **stats, 'top_n': 50, 'hold': 20,
        'factors': random_combo, 'type': 'random',
        'category': f'random_{trial+1}', 'ic_mean': 0, 'icir': 0,
    })
    P(f"    RANDOM_{trial+1}: Sharpe={stats['sharpe']:.3f}  Ann={stats['annual']*100:.1f}%")

# ============================================================
# 排名
# ============================================================
P("\n" + "=" * 100)
P("  最终排名 (Sharpe 降序)")
P("=" * 100)

ranked = sorted(all_results, key=lambda x: x['sharpe'], reverse=True)

P(f"\n  {'#':<4} {'Type':<10} {'Name':<25} {'TopN':>5} {'Hold':>5} {'Sharpe':>8} {'Annual':>8} {'MDD':>8} {'Win%':>6} {'IC':>8} {'ICIR':>8}")
P(f"  {'-' * 100}")

for i, r in enumerate(ranked):
    mark = ''
    if r['type'] == 'today':
        mark = ' <<< TODAY'
    elif r['type'] == 'random':
        mark = ' [RANDOM]'
    P(f"  {i+1:<4} {r['type']:<10} {r['name']:<25} {r['top_n']:>5} {r['hold']:>5} "
      f"{r['sharpe']:>8.3f} {r['annual']*100:>7.1f}% {r['mdd']*100:>7.1f}% "
      f"{r['win']:>6.1f}% {r.get('ic_mean',0):>8.4f} {r.get('icir',0):>8.4f}{mark}")

mkt_ret = np.nanmean(ret_pivot, axis=1)
start_idx = 120
mkt_bench = mkt_ret[start_idx:]
mkt_sharpe = np.nanmean(mkt_bench) / np.nanstd(mkt_bench) * np.sqrt(252) if np.nanstd(mkt_bench) > 0 else 0
P(f"\n  市场基准 Sharpe: {mkt_sharpe:.3f}")

# 单因子排名
P("\n" + "=" * 100)
P("  单因子详细排名")
P("=" * 100)

singles = [r for r in ranked if r['type'] == 'single']
P(f"\n  {'#':<4} {'Factor':<22} {'Category':<15} {'Sharpe':>8} {'Annual':>8} {'MDD':>8} {'Win%':>6} {'IC':>8} {'ICIR':>8}")
P(f"  {'-' * 95}")
for i, r in enumerate(singles):
    P(f"  {i+1:<4} {r['name']:<22} {r['category']:<15} {r['sharpe']:>8.3f} {r['annual']*100:>7.1f}% "
      f"{r['mdd']*100:>7.1f}% {r['win']:>6.1f}% {r.get('ic_mean',0):>8.4f} {r.get('icir',0):>8.4f}")

# 保存
os.makedirs('reports', exist_ok=True)
pd.DataFrame(ranked).to_csv('reports/full_factor_ranking.csv', index=False)
pd.DataFrame(singles).to_csv('reports/single_factor_ranking.csv', index=False)
pd.DataFrame(factor_ics).T.sort_values('icir', ascending=False).to_csv('reports/all_factor_ic_ranking.csv')

today_config = {
    'date': str(dates[-1].date() if hasattr(dates[-1], 'date') else dates[-1]),
    'factors_used': today_factors,
    'holdings_codes': ['000967','002361','002865','300351','300571','300632',
                       '300849','301236','301329','301439','600343','603220'],
}
with open('data/today_factor_tracking.json', 'w', encoding='utf-8') as f:
    json.dump(today_config, f, ensure_ascii=False, indent=2)

P(f"\n  保存: reports/full_factor_ranking.csv ({len(ranked)} 条)")
P(f"  保存: reports/single_factor_ranking.csv ({len(singles)} 个)")
P(f"  保存: reports/all_factor_ic_ranking.csv ({len(factor_ics)} 个)")

# 总结
P("\n" + "=" * 100)
P("  验证总结")
P("=" * 100)

if singles:
    avg_single = np.mean([r['sharpe'] for r in singles])
    best = singles[0]
    P(f"\n  单因子平均 Sharpe: {avg_single:.3f}")
    P(f"  最佳单因子: {best['name']} (Sharpe={best['sharpe']:.3f})")

randoms = [r for r in ranked if r['type'] == 'random']
if randoms and singles:
    avg_rnd = np.mean([r['sharpe'] for r in randoms])
    P(f"  随机对照平均 Sharpe: {avg_rnd:.3f}")
    P(f"  因子 vs 随机超额: {(avg_single - avg_rnd):.3f}")

today_res = [r for r in ranked if r['type'] == 'today']
if today_res:
    best_t = max(today_res, key=lambda x: x['sharpe'])
    P(f"\n  今日9因子最佳: Top{best_t['top_n']} Hold{best_t['hold']} Sharpe={best_t['sharpe']:.3f}")

P(f"\n  市场基准 Sharpe: {mkt_sharpe:.3f}")
beat = [r for r in ranked if r['sharpe'] > mkt_sharpe]
P(f"  跑赢市场: {len(beat)}/{len(ranked)}")
P("\n  完成!")
