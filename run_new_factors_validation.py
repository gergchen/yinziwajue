# -*- coding: utf-8 -*-
"""验证新增3类因子: 大盘情绪 + 板块动量 + 新闻"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from data.loader import load_data
from factors.alpha_v2 import compute_all_factors, FACTOR_CONFIG
from factors.wq_alphas import compute_wq_alphas, WQ_ALPHA_CONFIG
from factors.market_sentiment import compute_market_factors, MARKET_FACTOR_CONFIG
from factors.sector_flow import compute_sector_factors, SECTOR_FACTOR_CONFIG
from factors.news_integration import compute_news_factors, NEWS_FACTOR_CONFIG

P = lambda *a, **kw: print(*a, **kw, flush=True)
P("=" * 80)
P("  新因子验证: 大盘情绪 + 板块动量 + 新闻")
P("=" * 80)

P("\n[1] 加载数据 ...")
t0 = time.time()
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns: df['returns'] = df.groupby('ts_code')['close'].pct_change()
if 'next_return' not in df.columns: df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
n_raw = df['ts_code'].nunique()
avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()
n_stocks = df['ts_code'].nunique()
P(f"  {n_raw} -> {n_stocks} stocks ({time.time()-t0:.1f}s)")

P("\n[2] 计算因子 ...")
t0 = time.time()
df = compute_all_factors(df); P(f"  Alpha V2 ({time.time()-t0:.1f}s)")
t0 = time.time()
df = compute_wq_alphas(df); P(f"  WQ ({time.time()-t0:.1f}s)")
t0 = time.time()
df = compute_market_factors(df); P(f"  Market Sentiment ({time.time()-t0:.1f}s)")
t0 = time.time()
df = compute_sector_factors(df); P(f"  Sector Flow ({time.time()-t0:.1f}s)")
t0 = time.time()
df = compute_news_factors(df); P(f"  News ({time.time()-t0:.1f}s)")

NEW_CONFIG = {}
NEW_CONFIG.update(MARKET_FACTOR_CONFIG)
NEW_CONFIG.update(SECTOR_FACTOR_CONFIG)
NEW_CONFIG.update(NEWS_FACTOR_CONFIG)

OLD_CONFIG = {}
OLD_CONFIG.update(FACTOR_CONFIG)
OLD_CONFIG.update(WQ_ALPHA_CONFIG)

ALL_CONFIG = {}
ALL_CONFIG.update(OLD_CONFIG)
ALL_CONFIG.update(NEW_CONFIG)

P("\n[3] 构建矩阵 ...")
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
    limit_mask[:, ci_idx] = (np.abs(returns_pivot[:, ci_idx]) >= limit) & (~np.isnan(returns_pivot[:, ci_idx]))

fp = {}
for fname in ALL_CONFIG:
    if fname in df.columns:
        fp[fname] = np.full((n_dates, n_codes), np.nan)
        fp[fname][di, ci] = df.loc[valid_mask, fname].values
P(f"  {n_dates}x{n_codes}, {len(fp)} factors")

# IC
P("\n[4] 新因子IC:")
P(f"  {'Factor':<22} {'IC':>8} {'ICIR':>8} {'Dir':>6} {'Cat':>10} {'Sig'}")
P(f"  {'-'*65}")
factor_ics = {}
for fname, cfg in NEW_CONFIG.items():
    if fname not in fp: P(f"  {fname:<22} NO DATA"); continue
    daily_ics = []
    direction = 1 if cfg['direction'] == 'long' else -1
    for di_idx in range(n_dates):
        f_vals = fp[fname][di_idx]; r_vals = ret_pivot[di_idx]
        valid = ~np.isnan(f_vals) & ~np.isnan(r_vals) & ~limit_mask[di_idx]
        if valid.sum() < 50: continue
        ic = np.corrcoef(f_vals[valid] * direction, r_vals[valid])[0, 1]
        if not np.isnan(ic): daily_ics.append(ic)
    if len(daily_ics) > 50:
        ic_mean = np.mean(daily_ics); ic_std = np.std(daily_ics)
        icir = ic_mean / ic_std if ic_std > 0 else 0
        factor_ics[fname] = {'ic_mean': ic_mean, 'ic_std': ic_std, 'icir': icir}
        sig = "***" if abs(icir) > 0.3 else "**" if abs(icir) > 0.15 else "*" if abs(icir) > 0.05 else ""
        P(f"  {fname:<22} {ic_mean:>8.4f} {icir:>8.4f} {cfg['direction']:>6} {cfg['category']:>10} {sig}")

# Backtest engine
def make_composite(factor_list, config=None):
    if config is None: config = ALL_CONFIG
    composite = np.full((n_dates, n_codes), np.nan)
    vf = [f for f in factor_list if f in fp]
    if not vf: return composite
    for di_idx in range(n_dates):
        scores = np.zeros(n_codes); count = np.zeros(n_codes)
        for fn in vf:
            cfg = config[fn]; d = 1 if cfg['direction'] == 'long' else -1
            row = fp[fn][di_idx].copy()
            valid = ~np.isnan(row) & ~limit_mask[di_idx]
            if valid.sum() < 30: continue
            mu = np.nanmean(row[valid]); sd = np.nanstd(row[valid])
            if sd < 1e-10: continue
            z = np.full(n_codes, np.nan)
            z[valid] = (row[valid] - mu) / sd * d
            w = cfg.get('weight', 1.0)
            for j in range(n_codes):
                if not np.isnan(z[j]): scores[j] += z[j] * w; count[j] += w
        for j in range(n_codes):
            if count[j] > 0: composite[di_idx, j] = scores[j] / count[j]
    return composite

def backtest(composite, top_n=50, hold=20):
    equity = 1.0; daily_rets = []; holdings = None; days = hold
    for di_idx in range(120, n_dates):
        days += 1
        if days >= hold:
            row = composite[di_idx]; valid = ~np.isnan(row) & ~limit_mask[di_idx]
            if valid.sum() < top_n: new = np.where(valid)[0]
            else: ranks = np.argsort(-row[valid]); new = np.where(valid)[0][ranks[:top_n]]
            if holdings is not None and len(holdings) > 0 and len(new) > 0:
                old_s = set(holdings.tolist()); new_s = set(new.tolist())
                overlap = len(old_s & new_s); ms = max(len(old_s), len(new_s))
                turn = 1 - overlap / ms if ms > 0 else 0
                equity *= (1 - turn * 0.002)
            holdings = new; days = 0
        ret = 0
        if holdings is not None and len(holdings) > 0:
            r = ret_pivot[di_idx, holdings]; v = r[~np.isnan(r)]
            if len(v) > 0: ret = v.mean(); equity *= (1 + ret)
        daily_rets.append(ret)
    return np.array(daily_rets)

def stats(dr):
    if len(dr) == 0: return 0,0,-1,0
    mu = np.nanmean(dr); sg = np.nanstd(dr)
    sh = mu/sg*np.sqrt(252) if sg > 0 else 0
    tr = np.prod(1+dr)-1; yrs = len(dr)/252
    ann = (1+tr)**(1/yrs)-1 if yrs > 0 and tr > -1 else -1
    eq = np.cumprod(1+dr); mdd = ((eq-np.maximum.accumulate(eq))/np.maximum.accumulate(eq)).min()
    win = (dr > 0).sum()/len(dr)*100
    return sh, ann, mdd, win

# Single factor backtest
P("\n[5] 新因子单因子回测 (Top50, Hold20):")
P(f"  {'Factor':<22} {'Sharpe':>8} {'Annual':>8} {'MDD':>8} {'Win%':>6}")
P(f"  {'-'*55}")
for fname, cfg in NEW_CONFIG.items():
    if fname not in fp: continue
    comp = make_composite([fname])
    dr = backtest(comp); sh, ann, mdd, win = stats(dr)
    P(f"  {fname:<22} {sh:>8.3f} {ann*100:>7.1f}% {mdd*100:>7.1f}% {win:>6.1f}%")

# Category combo
P("\n[6] 类别组合:")
cats = {}
for f, c in NEW_CONFIG.items():
    cat = c['category']
    if cat not in cats: cats[cat] = []
    cats[cat].append(f)
for cat, fl in cats.items():
    comp = make_composite(fl); dr = backtest(comp); sh, ann, mdd, win = stats(dr)
    P(f"  {cat:<15} ({len(fl)}F) Sharpe={sh:.3f}  Ann={ann*100:.1f}%  MDD={mdd*100:.1f}%")

# Combined comparison
P("\n[7] 组合对比:")
comp_old = make_composite(list(OLD_CONFIG.keys()), OLD_CONFIG); dr = backtest(comp_old)
sh, ann, mdd, win = stats(dr)
P(f"  旧因子 (40F):        Sharpe={sh:.3f}  Ann={ann*100:.1f}%  MDD={mdd*100:.1f}%")

comp_all = make_composite(list(ALL_CONFIG.keys())); dr = backtest(comp_all)
sh, ann, mdd, win = stats(dr)
P(f"  全部 (51F):          Sharpe={sh:.3f}  Ann={ann*100:.1f}%  MDD={mdd*100:.1f}%")

for label, extra in [
    ("旧+市场", list(MARKET_FACTOR_CONFIG.keys())),
    ("旧+板块", list(SECTOR_FACTOR_CONFIG.keys())),
    ("旧+新闻", list(NEWS_FACTOR_CONFIG.keys())),
]:
    fl = list(OLD_CONFIG.keys()) + extra
    comp = make_composite(fl); dr = backtest(comp); sh, ann, mdd, win = stats(dr)
    P(f"  {label:<15} ({len(fl)}F) Sharpe={sh:.3f}  Ann={ann*100:.1f}%  MDD={mdd*100:.1f}%")

np.random.seed(42)
rnd = list(np.random.choice(list(OLD_CONFIG.keys()), 5, replace=False))
comp = make_composite(rnd, OLD_CONFIG); dr = backtest(comp); sh, ann, mdd, win = stats(dr)
P(f"  随机对照 (5F):        Sharpe={sh:.3f}  Ann={ann*100:.1f}%")

mkt_ret = np.nanmean(ret_pivot[120:], axis=1)
mkt_sh = np.nanmean(mkt_ret)/np.nanstd(mkt_ret)*np.sqrt(252)
P(f"  市场基准:            Sharpe={mkt_sh:.3f}")

os.makedirs('reports', exist_ok=True)
pd.DataFrame([{'factor': f, **v} for f, v in factor_ics.items()]).to_csv('reports/new_factor_validation.csv', index=False)
P(f"\n  保存: reports/new_factor_validation.csv")
P(f"  完成!")
