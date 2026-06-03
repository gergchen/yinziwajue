# -*- coding: utf-8 -*-
import sys, os, warnings, time
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from datetime import datetime
from data.loader import load_data
from regime.regime_detector import RegimeDetector
from factors.alpha_v2 import compute_all_factors, FACTOR_CONFIG
from factors.wq_alphas import compute_wq_alphas, WQ_ALPHA_CONFIG

P = lambda *a, **kw: print(*a, **kw, flush=True)
P("=" * 70)
P(f"  AStock Signal  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
P("=" * 70)

P("\n[1] Load data ...")
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns:
    df['returns'] = df.groupby('ts_code')['close'].pct_change()
if 'next_return' not in df.columns:
    df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
ld = df['trade_date'].max()
P(f"  {df['ts_code'].nunique()} stocks, up to {ld.date()}")

avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()

P("\n[2] Compute factors ...")
t0 = time.time()
df = compute_all_factors(df)
df = compute_wq_alphas(df)
P(f"  Done ({time.time()-t0:.1f}s)")

P("\n[3] Regime ...")
df = RegimeDetector().classify(df)
latest_date = df['trade_date'].max()
latest_regime = df.loc[df['trade_date'] == latest_date, 'regime'].iloc[0]
RULES = {"bull":{"pos":1.0,"cn":"Bull"},"sideways":{"pos":0.7,"cn":"Sideways"},"high_vol":{"pos":0.0,"cn":"HighVol"},"bear":{"pos":0.0,"cn":"Bear"}}
rule = RULES.get(latest_regime, RULES["sideways"])
rc = dict(df.groupby('trade_date')['regime'].last().tail(20).value_counts())
P(f"  Regime: {rule['cn']}  Pos: {rule['pos']*100:.0f}%  Recent: {rc}")

P("\n[4] News ...")
news_score = 0
try:
    import akshare as ak
    try:
        econ = ak.news_economic_baidu()
        if econ is not None and len(econ) > 0:
            cn_pos = ['\u5229\u597d','\u4e0a\u6da8','\u5229\u591a','\u589e\u6301','\u56de\u8d2d','\u7a81\u7834','\u521b\u65b0\u9ad8','\u62c9\u5347','\u53cd\u5f39']
            cn_neg = ['\u5229\u7a7a','\u4e0b\u8dcc','\u51cf\u6301','\u98ce\u9669','\u66b4\u8dcc','\u7126\u8651','\u5371\u673a']
            for _, row in econ.head(30).iterrows():
                t = str(row.get('title', ''))
                for kw in cn_pos:
                    if kw in t: news_score += 1; break
                for kw in cn_neg:
                    if kw in t: news_score -= 1; break
            P(f"  News: {len(econ)} items, sentiment: {'+' if news_score>0 else ''}{news_score}")
    except Exception as e:
        P(f"  News failed: {type(e).__name__}")
except ImportError:
    P("  akshare not installed")

P("\n[5] Scoring ...")
latest = df[df['trade_date'] == latest_date].copy()
px = latest['ts_code'].str[:3]
lim = np.where(px.isin(['300','301','688','689']), 0.195, 0.095)
mask = np.abs(latest['returns'].fillna(0).values) < lim
latest = latest[mask].copy()

core = {
    'turnover_ma_20': {'w': 1.0, 'd': 'short'},
    'vol_shock_20':   {'w': 0.8, 'd': 'short'},
    'atr_ratio':      {'w': 0.7, 'd': 'short'},
    'amihud_20':      {'w': 0.6, 'd': 'long'},
    'ma_gap_20':      {'w': 0.5, 'd': 'short'},
    'rev_5':          {'w': 0.4, 'd': 'long'},
    'wq_alpha24':     {'w': 0.5, 'd': 'short'},
    'wq_alpha44':     {'w': 0.4, 'd': 'long'},
    'wq_alpha54':     {'w': 0.3, 'd': 'long'},
}

parts = []
for fn, cfg in core.items():
    if fn not in latest.columns: continue
    v = latest[fn].astype(float)
    mu, sg = v.mean(), v.std()
    if sg < 1e-10: continue
    z = ((v - mu) / sg).clip(-3, 3)
    if cfg['d'] == 'short': z = -z
    parts.append(z.rename(fn) * cfg['w'])

if parts:
    stacked = pd.concat(parts, axis=1)
    latest['score'] = stacked.mean(axis=1) * stacked.shape[1]
else:
    latest['score'] = 0.0

valid = latest.dropna(subset=['score'])
valid = valid[valid['score'].notna()]
P(f"  {len(latest)} stocks, {len(valid)} valid scores")

top30 = valid.nlargest(30, 'score')
P(f"\n  Top 30:")
P(f"  {'#':<4} {'Code':<10} {'Score':>7} {'Price':>8} {'Ret%':>7} {'Turn':>6} {'AmtW':>7}")
P(f"  {'-'*55}")
buys = []
for i, (_, r) in enumerate(top30.iterrows()):
    c = r['ts_code']; p = r.get('close',0); ret = r.get('returns',0)*100
    sc = r['score']; tn = r.get('turnover_ma_20',0); am = r.get('amount',0)/10000
    buys.append({'code':c,'score':sc,'price':p,'ret':ret,'turn':tn,'amt':am})
    P(f"  {i+1:<4} {c:<10} {sc:>7.2f} {p:>8.2f} {ret:>+6.1f}% {tn:>5.2f} {am:>7.0f}")

P(f"\n{'='*70}")
P(f"  TODAY PLAN  |  Regime: {rule['cn']}  Pos: {rule['pos']*100:.0f}%  News: {'+' if news_score>0 else ''}{news_score}")
P(f"{'='*70}")

adj = rule['pos']
if news_score > 3: adj = min(1.0, adj + 0.1)
if news_score < -3: adj = max(0.3, adj - 0.1)

if adj == 0:
    P(f"  HOLD CASH - do not enter")
else:
    nb = min(15, len(buys))
    P(f"  Buy top {nb}, position {adj*100:.0f}%")
    P(f"  {'Code':<10} {'Qty':>6} {'Reason'}")
    P(f"  {'-'*45}")
    per = 100 * adj / nb
    for b in buys[:nb]:
        qty = int(per * 10000 / max(b['price'],1)) // 100 * 100
        r = []
        if b['turn'] < 0.8: r.append('LowTurn')
        if b['ret'] < -2: r.append('DipBuy')
        if b['amt'] > 5000: r.append('Liquid')
        P(f"  {b['code']:<10} {qty:>6}  {', '.join(r) if r else 'TopScore'}")
    P(f"\n  Max 10%/stock, 5% stop-loss, 20d hold")
