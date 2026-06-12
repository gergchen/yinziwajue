# -*- coding: utf-8 -*-
"""今日 Top10 策略 - 基于排名最优因子"""
import sys, os, warnings, time, json
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from datetime import datetime
from data.loader import load_data
from factors.alpha_v2 import compute_all_factors, FACTOR_CONFIG
from factors.wq_alphas import compute_wq_alphas, WQ_ALPHA_CONFIG

P = lambda *a, **kw: print(*a, **kw, flush=True)
P("=" * 70)
P(f"  Top10 Strategy  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
P("=" * 70)

holdings = {}
if os.path.exists('data/portfolio_holdings.csv'):
    h = pd.read_csv('data/portfolio_holdings.csv', dtype={'code': str})
    for _, r in h.iterrows():
        holdings[str(r['code']).zfill(6)] = {'name': r['name'], 'qty': int(r['qty']), 'cost': float(r['cost_price']), 'cat': r['category']}

P(f"\n  当前持仓: {len(holdings)} 只")
for code, h in holdings.items():
    P(f"    {code} {h['name']:<8} {h['qty']}股 成本{h['cost']:.2f}")

P(f"\n[1] 加载数据 ...")
t0 = time.time()
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns:
    df['returns'] = df.groupby('ts_code')['close'].pct_change()
ld = df['trade_date'].max()
P(f"  {df['ts_code'].nunique()} stocks, date: {ld} ({time.time()-t0:.1f}s)")

avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()

P(f"\n[2] 计算因子 ...")
t0 = time.time()
df = compute_all_factors(df)
df = compute_wq_alphas(df)
P(f"  Done ({time.time()-t0:.1f}s)")

latest = df[df['trade_date'] == ld].copy()
px = latest['ts_code'].str[:3]
lim = np.where(px.isin(['300','301','688','689']), 0.195, 0.095)
mask = np.abs(latest['returns'].fillna(0).values) < lim
latest = latest[mask].copy()

top_factors = {
    'amihud_20':      {'w': 1.0, 'd': 'long',  'sharpe': 1.826, 'label': 'Amihud非流动性'},
    'wq_alpha42':     {'w': 0.9, 'd': 'long',  'sharpe': 1.375, 'label': 'VWAP偏离'},
    'wq_alpha44':     {'w': 0.8, 'd': 'long',  'sharpe': 1.155, 'label': '量价相关'},
    'wq_alpha46':     {'w': 0.7, 'd': 'short', 'sharpe': 1.064, 'label': '日反转'},
    'wq_alpha2':      {'w': 0.7, 'd': 'short', 'sharpe': 1.015, 'label': '开量相关'},
    'vol_ratio':      {'w': 0.6, 'd': 'short', 'sharpe': 0.904, 'label': '波动比'},
    'wq_alpha99':     {'w': 0.6, 'd': 'long',  'sharpe': 0.855, 'label': '高低价量'},
    'quality_score':  {'w': 0.5, 'd': 'long',  'sharpe': 0.846, 'label': '低波动质量'},
    'turnover_ma_20': {'w': 0.5, 'd': 'short', 'sharpe': 0.722, 'label': '换手率'},
    'wq_alpha22':     {'w': 0.4, 'd': 'short', 'sharpe': 0.720, 'label': '高价量变化'},
}

P(f"\n[3] 评分因子:")
P(f"  {'因子':<20} {'方向':<6} {'权重':>6} {'Sharpe':>8} {'说明'}")
P(f"  {'-'*65}")
for fn, cfg in top_factors.items():
    d = '买高' if cfg['d'] == 'long' else '买低'
    P(f"  {fn:<20} {d:<6} {cfg['w']:>6.1f} {cfg['sharpe']:>8.3f} {cfg['label']}")

parts = []
for fn, cfg in top_factors.items():
    if fn not in latest.columns:
        continue
    v = latest[fn].astype(float)
    mu, sg = v.mean(), v.std()
    if sg < 1e-10:
        continue
    z = ((v - mu) / sg).clip(-3, 3)
    if cfg['d'] == 'short':
        z = -z
    parts.append(z.rename(fn) * cfg['w'] * cfg['sharpe'])

stacked = pd.concat(parts, axis=1)
latest['score'] = stacked.sum(axis=1)
valid = latest.dropna(subset=['score'])
valid = valid[np.isfinite(valid['score'])]

P(f"\n[4] Top 10 候选:")
top10 = valid.nlargest(10, 'score')
P(f"\n  {'#':<4} {'Code':<8} {'Name':<10} {'Score':>8} {'Price':>8} {'Ret%':>7} {'AmtW':>7} {'Status'}")
P(f"  {'-'*70}")

candidates = []
for i, (_, r) in enumerate(top10.iterrows()):
    code = str(r['ts_code']).split('.')[0].zfill(6)
    p = r.get('close', 0)
    ret = r.get('returns', 0) * 100
    sc = r['score']
    am = r.get('amount', 0) / 10000
    name = holdings.get(code, {}).get('name', '')
    if code in holdings:
        pnl = (p / holdings[code]['cost'] - 1) * 100
        status = f'HOLD({pnl:+.1f}%)'
    else:
        status = 'NEW'
    candidates.append({'code': code, 'score': float(sc), 'price': float(p)})
    P(f"  {i+1:<4} {code:<8} {name:<10} {sc:>8.2f} {p:>8.2f} {ret:>+6.1f}% {am:>7.0f}  {status}")

P(f"\n[5] 持仓诊断:")
top10_codes = set(c['code'] for c in candidates)
all_ranked = valid.sort_values('score', ascending=False).reset_index(drop=True)
code_rank = {}
for i, (_, r) in enumerate(all_ranked.iterrows()):
    c = str(r['ts_code']).split('.')[0].zfill(6)
    code_rank[c] = i + 1

P(f"  {'Code':<8} {'Name':<10} {'Cost':>8} {'Score':>8} {'Rank':>6} {'建议'}")
P(f"  {'-'*60}")

recs = []
for code, h in holdings.items():
    rank = code_rank.get(code, 9999)
    row = valid[valid['ts_code'].str.startswith(code)]
    sc = float(row['score'].iloc[0]) if len(row) > 0 else 0
    if code in top10_codes:
        advice = 'HOLD'
    elif rank <= 50:
        advice = 'HOLD'
    elif rank <= 200:
        advice = 'WATCH'
    else:
        advice = 'SELL'
    recs.append({'code': code, 'name': h['name'], 'advice': advice, 'rank': rank, 'score': sc})
    P(f"  {code:<8} {h['name']:<10} {h['cost']:>8.2f} {sc:>8.2f} {rank:>6}  {advice}")

P(f"\n{'='*70}")
P(f"  操作建议")
P(f"{'='*70}")

sell_list = [r for r in recs if r['advice'] == 'SELL']
buy_list = [c for c in candidates if c['code'] not in holdings]
hold_list = [r for r in recs if r['advice'] == 'HOLD']
watch_list = [r for r in recs if r['advice'] == 'WATCH']

if sell_list:
    P(f"\n  [卖出] 排名过低:")
    for s in sell_list:
        P(f"    {s['code']} {s['name']}  排名#{s['rank']}")
if buy_list:
    P(f"\n  [买入] Top10新股票:")
    for b in buy_list:
        rank = code_rank.get(b['code'], 9999)
        P(f"    {b['code']}  Score={b['score']:.2f}  排名#{rank}  Price={b['price']:.2f}")
if hold_list:
    P(f"\n  [持有]:")
    for h2 in hold_list:
        P(f"    {h2['code']} {h2['name']}  排名#{h2['rank']}")
if watch_list:
    P(f"\n  [观察] 可持有不加仓:")
    for w in watch_list:
        P(f"    {w['code']} {w['name']}  排名#{w['rank']}")

result = {
    'date': str(ld), 'factors': list(top_factors.keys()),
    'top10': candidates,
    'sell': [s['code'] for s in sell_list],
    'buy': [b['code'] for b in buy_list],
    'hold': [h2['code'] for h2 in hold_list],
    'watch': [w['code'] for w in watch_list],
}
os.makedirs('reports', exist_ok=True)
with open('reports/today_top10_strategy.json', 'w', encoding='utf-8') as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
P(f"\n  保存: reports/today_top10_strategy.json")
