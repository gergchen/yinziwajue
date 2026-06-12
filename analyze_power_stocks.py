# -*- coding: utf-8 -*-
import sys, os, warnings
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from data.loader import load_data
from factors.alpha_v2 import compute_all_factors
from factors.wq_alphas import compute_wq_alphas

targets = {
    '000767': 'JinKong',   # 晋控电力
    '600863': 'HuaNengMD', # 华能蒙电
    '000722': 'HuNanFZ',   # 湖南发展
    '000037': 'ShenNanD',  # 深南电A
    '600979': 'GuangAn',   # 广安爱众
    '600011': 'HuaNengGJ', # 华能国际
    '002608': 'JiangSuGX', # 江苏国信
}

names_cn = {
    '000767': '\u664b\u63a7\u7535\u529b',
    '600863': '\u534e\u80fd\u8499\u7535',
    '000722': '\u6e56\u5357\u53d1\u5c55',
    '000037': '\u6df1\u5357\u7535A',
    '600979': '\u5e7f\u5b89\u7231\u4f17',
    '600011': '\u534e\u80fd\u56fd\u9645',
    '002608': '\u6c5f\u82cf\u56fd\u4fe1',
}

P = lambda *a, **kw: print(*a, **kw, flush=True)
P('='*70)
P('  Electric Power Stocks Analysis')
P('='*70)

P('\n[1] Load data ...')
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns:
    df['returns'] = df.groupby('ts_code')['close'].pct_change()
if 'next_return' not in df.columns:
    df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
ld = df['trade_date'].max()
n_stocks = df['ts_code'].nunique()
P(f'  {n_stocks} stocks, date: {ld}')

avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()

P('\n[2] Compute factors ...')
df = compute_all_factors(df)
df = compute_wq_alphas(df)

# Find targets
ts_codes = []
for code in targets:
    for suffix in ['.SZ', '.SH']:
        ts = code + suffix
        if ts in df['ts_code'].values:
            ts_codes.append((ts, code, names_cn[code]))
            break

P(f'  Found {len(ts_codes)}/{len(targets)}')

top_factors = {
    'amihud_20':      {'w': 1.0, 'd': 'long',  'sharpe': 1.826},
    'wq_alpha42':     {'w': 0.9, 'd': 'long',  'sharpe': 1.375},
    'wq_alpha44':     {'w': 0.8, 'd': 'long',  'sharpe': 1.155},
    'wq_alpha46':     {'w': 0.7, 'd': 'short', 'sharpe': 1.064},
    'wq_alpha2':      {'w': 0.7, 'd': 'short', 'sharpe': 1.015},
    'vol_ratio':      {'w': 0.6, 'd': 'short', 'sharpe': 0.904},
    'wq_alpha99':     {'w': 0.6, 'd': 'long',  'sharpe': 0.855},
    'quality_score':  {'w': 0.5, 'd': 'long',  'sharpe': 0.846},
    'turnover_ma_20': {'w': 0.5, 'd': 'short', 'sharpe': 0.722},
    'wq_alpha22':     {'w': 0.4, 'd': 'short', 'sharpe': 0.720},
}

all_latest = df[df['trade_date'] == ld].copy()
parts = []
for fn, cfg in top_factors.items():
    if fn not in all_latest.columns: continue
    v = all_latest[fn].astype(float)
    mu, sg = v.mean(), v.std()
    if sg < 1e-10: continue
    z = ((v - mu) / sg).clip(-3, 3)
    if cfg['d'] == 'short': z = -z
    parts.append(z.rename(fn) * cfg['w'] * cfg['sharpe'])

stacked = pd.concat(parts, axis=1)
all_latest['score'] = stacked.sum(axis=1)
all_valid = all_latest.dropna(subset=['score'])
all_valid = all_valid[np.isfinite(all_valid['score'])]
all_ranked = all_valid.sort_values('score', ascending=False).reset_index(drop=True)

code_rank = {}
for i, (_, r) in enumerate(all_ranked.iterrows()):
    c = str(r['ts_code']).split('.')[0].zfill(6)
    code_rank[c] = i + 1

n_total = len(all_ranked)

# Analysis
P(f'\n[3] Individual Analysis (rank in {n_total} stocks):')
P(f'\n  {"Code":<8} {"Name":<10} {"Price":>8} {"Ret5d":>7} {"Ret20d":>8} {"Score":>8} {"Rank":>7} {"Top%":>6}')
P(f'  {"-"*68}')

results = []
for ts, code, name in ts_codes:
    stock = all_latest[all_latest['ts_code'] == ts]
    if stock.empty:
        P(f'  {code:<8} {name:<10} NO DATA')
        continue
    r = stock.iloc[0]
    p = float(r.get('close', 0))
    ret5 = float(r.get('mom_5', 0)) * 100
    ret20 = float(r.get('mom_20', 0)) * 100
    sc = float(r.get('score', 0))
    rank = code_rank.get(code, 9999)
    pct = (1 - rank / n_total) * 100

    fd = {}
    for fn in top_factors:
        if fn in r.index: fd[fn] = float(r[fn])

    results.append({'code': code, 'name': name, 'price': p, 'ret5': ret5, 'ret20': ret20, 'score': sc, 'rank': rank, 'pct': pct, 'factors': fd})
    P(f'  {code:<8} {name:<10} {p:>8.2f} {ret5:>+6.1f}% {ret20:>+7.1f}% {sc:>8.2f} {rank:>6} {pct:>5.1f}%')

# Ranking
P(f'\n[4] Ranking:')
sorted_r = sorted(results, key=lambda x: x['score'], reverse=True)
for i, r in enumerate(sorted_r):
    tag = ' *** TOP10%' if r['rank'] <= n_total * 0.1 else ' ** TOP30%' if r['rank'] <= n_total * 0.3 else ' * TOP50%' if r['rank'] <= n_total * 0.5 else ''
    P(f'  {i+1}. {r["code"]} {r["name"]:<10} Score={r["score"]:.2f}  Rank#{r["rank"]}/{n_total}  Top{r["pct"]:.0f}%{tag}')

# Factor comparison
P(f'\n[5] Factor Comparison:')
P(f'  {"Code":<8} {"Name":<10} {"Amihud":>8} {"Alph42":>8} {"Alph44":>8} {"VolRto":>8} {"Qual":>8} {"Turn":>8}')
P(f'  {"-"*68}')
for r in sorted_r:
    f = r['factors']
    P(f'  {r["code"]:<8} {r["name"]:<10} {f.get("amihud_20",0):>8.3f} {f.get("wq_alpha42",0):>8.3f} {f.get("wq_alpha44",0):>8.3f} {f.get("vol_ratio",0):>8.3f} {f.get("quality_score",0):>8.3f} {f.get("turnover_ma_20",0):>8.3f}')

# Recent price trend
P(f'\n[6] Price Trend:')
P(f'  {"Code":<8} {"Name":<10} {"MA20":>8} {"MA60":>8} {"vsMA20":>8} {"vsMA60":>8} {"Vol20d":>8}')
P(f'  {"-"*68}')
for ts, code, name in ts_codes:
    stock = df[df['ts_code'] == ts].sort_values('trade_date')
    if len(stock) < 60: continue
    last = stock.iloc[-1]
    ma20 = stock['close'].tail(20).mean()
    ma60 = stock['close'].tail(60).mean()
    p = float(last['close'])
    gap20 = (p / ma20 - 1) * 100
    gap60 = (p / ma60 - 1) * 100
    vol20 = stock['returns'].tail(20).std() * 100
    P(f'  {code:<8} {name:<10} {ma20:>8.2f} {ma60:>8.2f} {gap20:>+7.1f}% {gap60:>+7.1f}% {vol20:>7.1f}%')

# Conclusion
P(f'\n[7] Conclusion:')
good = [r for r in sorted_r if r['rank'] <= n_total * 0.3]
mid = [r for r in sorted_r if n_total * 0.3 < r['rank'] <= n_total * 0.7]
bad = [r for r in sorted_r if r['rank'] > n_total * 0.7]

if good:
    P(f'  Good (Top30%): {" | ".join([r["name"] for r in good])}')
if mid:
    P(f'  Mid  (30-70%): {" | ".join([r["name"] for r in mid])}')
if bad:
    P(f'  Bad  (Bottom30%): {" | ".join([r["name"] for r in bad])}')
