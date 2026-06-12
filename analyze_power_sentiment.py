# -*- coding: utf-8 -*-
import sys, os, warnings
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from data.loader import load_data
from factors.overlay import overlay

P = lambda *a, **kw: print(*a, **kw, flush=True)

targets = {
    '000767': 'JinKongDL', '600863': 'HuaNengMD', '000722': 'HuNanFZ',
    '000037': 'ShenNanDA', '600979': 'GuangAnAZ', '600011': 'HuaNengGJ',
    '002608': 'JiangSuGX',
}

P('='*70)
P('  Power Stocks + Market Sentiment')
P('='*70)

P('\n[1] Load ...')
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns:
    df['returns'] = df.groupby('ts_code')['close'].pct_change()

P('\n[2] Market Overlay ...')
signal = overlay.compute(df)
P(overlay.format_report(signal))

P('\n[3] Electric Sector ...')
ld = df['trade_date'].max()
today = df[df['trade_date'] == ld].copy()

g = df.groupby('ts_code')
df['_ret5'] = g['close'].transform(lambda s: s.pct_change(5))
df['_ret20'] = g['close'].transform(lambda s: s.pct_change(20))
df['_vol20'] = g['returns'].transform(lambda s: s.rolling(20, min_periods=10).std())
df['_turn'] = g['vol'].transform(lambda s: s / s.rolling(20, min_periods=10).mean())

prefix = today['ts_code'].str[:3]
lim_up = np.where(prefix.isin(['300','301','688','689']), 0.195, 0.095)
today['is_lu'] = today['returns'].values >= lim_up

n_up = (today['returns'] > 0).sum()
n_down = (today['returns'] < 0).sum()
n_lu = today['is_lu'].sum()
P(f'  Market: Up={n_up} Down={n_down} LimitUp={n_lu} Breadth={n_up/max(n_down,1):.2f}')

codes_6 = list(targets.keys())
electric_today = df[(df['trade_date'] == ld) & (df['ts_code'].str[:6].isin(codes_6))]

P(f'\n  7 Electric Stocks:')
for _, r in electric_today.iterrows():
    code = str(r['ts_code']).split('.')[0]
    name = targets.get(code, code)
    ret = r['returns'] * 100 if not pd.isna(r['returns']) else 0
    ret5 = r['_ret5'] * 100 if not pd.isna(r['_ret5']) else 0
    ret20 = r['_ret20'] * 100 if not pd.isna(r['_ret20']) else 0
    vol = r['_vol20'] * 100 if not pd.isna(r['_vol20']) else 0
    turn = r['_turn'] if not pd.isna(r['_turn']) else 0
    lu_tag = ' **LIMIT_UP' if (r['returns'] >= 0.195 if str(r['ts_code'])[:3] in ['300','301','688','689'] else r['returns'] >= 0.095) else ''
    P(f'  {code} {name:<12} Ret={ret:>+5.1f}%  5d={ret5:>+5.1f}%  20d={ret20:>+6.1f}%  Vol={vol:.1f}%  Turn={turn:.1f}x{lu_tag}')

mkt_ret5 = df[df['trade_date'] == ld].set_index('ts_code')['_ret5'].mean() * 100
mkt_ret20 = df[df['trade_date'] == ld].set_index('ts_code')['_ret20'].mean() * 100
elec_ret5 = electric_today['_ret5'].mean() * 100
elec_ret20 = electric_today['_ret20'].mean() * 100

P(f'\n  Sector vs Market:')
P(f'  Electric 5d:  {elec_ret5:+.1f}%  Market: {mkt_ret5:+.1f}%  Excess: {elec_ret5-mkt_ret5:+.1f}%')
P(f'  Electric 20d: {elec_ret20:+.1f}%  Market: {mkt_ret20:+.1f}%  Excess: {elec_ret20-mkt_ret20:+.1f}%')

P(f'\n[4] Sentiment Verdict:')
regime = signal['regime']
score = signal['details'].get('sentiment_score', 50)
breadth = signal['details'].get('breadth', 1.0)
pos = signal['position_ratio']

P(f'  Market Regime: {regime}')
P(f'  Market Score:  {score}/100')
P(f'  Breadth:       {breadth:.2f}')
P(f'  Suggested Pos: {pos*100:.0f}%')

if elec_ret5 > 20:
    heat = 'EXTREMELY HOT'
    risk = 'VERY HIGH'
    advice = 'Do NOT chase. Wait for pullback to MA20.'
elif elec_ret5 > 10:
    heat = 'HOT'
    risk = 'HIGH'
    advice = 'If holding, set stop-loss at MA20. If not, wait.'
elif elec_ret5 > 5:
    heat = 'WARM'
    risk = 'MEDIUM'
    advice = 'Momentum building. Small position OK for best ranked.'
else:
    heat = 'NORMAL'
    risk = 'LOW'
    advice = 'Sector quiet. Good entry if fundamentals support.'

P(f'  Sector Heat:   {heat} (avg 5d: {elec_ret5:+.1f}%)')
P(f'  Chase Risk:    {risk}')
P(f'  Advice:        {advice}')

P(f'\n[5] If Must Pick One:')
best = None
best_score = -999
for _, r in electric_today.iterrows():
    code = str(r['ts_code']).split('.')[0]
    ret5 = r['_ret5'] * 100 if not pd.isna(r['_ret5']) else 0
    turn = r['_turn'] if not pd.isna(r['_turn']) else 0
    combined = -ret5 * 0.5 - turn * 0.3
    if combined > best_score:
        best_score = combined
        best = (code, targets.get(code, code), float(r.get('close', 0)), ret5, turn)

if best:
    P(f'  {best[0]} {best[1]} - Price={best[2]:.2f} 5d={best[3]:+.1f}% Turn={best[4]:.1f}x')
    P(f'  Reason: least extended + reasonable liquidity')
