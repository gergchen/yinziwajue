# -*- coding: utf-8 -*-
"""Launch Strategy v2 - Squeeze Pool + Breakout Trigger"""
import sys, os as _os, warnings, time, json
warnings.filterwarnings('ignore')
_os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from datetime import datetime
from data.loader import load_data
from factors.launch_detector import compute_launch_factors
from utils.name_resolver import get_stock_name as gsn
from factors.launch_detector import LAUNCH_FACTOR_CONFIG
from factors.overlay import overlay

P = lambda *a, **kw: print(*a, **kw, flush=True)
P('='*70)
P('  Launch Detector v2 - Squeeze + Breakout')
P('='*70)

P('\n[1] Load ...')
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns: df['returns'] = df.groupby('ts_code')['close'].pct_change()
if 'next_return' not in df.columns: df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
ld = df['trade_date'].max()
P(f'  {df["ts_code"].nunique()} stocks, {ld}')

P('\n[2] Filter ...')
avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt >= 50000000].index)].copy()
latest_f = df[df['trade_date'] == ld]
price_ok = latest_f[latest_f['close'] >= 3]['ts_code'].unique()
df = df[df['ts_code'].isin(price_ok)].copy()

# ST filter
import json as _json
from pathlib import Path as _Path
_st_path = _Path('d:/claude/yinziwajue/data/st_codes.json')
if _st_path.exists():
    with open(_st_path) as _f:
        _st_codes = set(_json.load(_f))
    df = df[~df['ts_code'].str[:6].isin(_st_codes)].copy()

P(f'  -> {df["ts_code"].nunique()} stocks (no ST)')

P('\n[3] Launch factors ...')
t0 = time.time()
df = compute_launch_factors(df)
P(f'  Done ({time.time()-t0:.1f}s)')

P('\n[4] Overlay ...')
signal = overlay.compute(df)
pos_ratio = signal['position_ratio']
regime = signal['regime']
P(f'  Regime: {regime}  Pos: {pos_ratio*100:.0f}%')

# ============================================================
# v2: Two-step approach
# Step 1: Squeeze Pool (vol_squeeze < 0.7 AND atr_squeeze < 0.7)
# Step 2: Breakout Trigger (today vol > 1.5x 20d avg OR MACD turn OR close_pos > 0.7)
# ============================================================
P('\n[5] Two-step selection ...')
latest = df[df['trade_date'] == ld].copy()

# Recent 5d return filter
g5 = df.groupby('ts_code')
df['_ret5'] = g5['close'].transform(lambda s: s.pct_change(5))
r5 = df[df['trade_date'] == ld][['ts_code','_ret5']].set_index('ts_code')['_ret5']
latest = latest.merge(r5, left_on='ts_code', right_index=True, how='left')

# Step 1: Squeeze pool
squeeze_mask = (
    (latest['vp_squeeze'] < 0.75) &    # Volume compressed
    (latest['tp_atr_squeeze'] < 0.80) & # ATR compressed
    (latest['vp_low_days'] >= 3) &      # At least 3 low-volume days in 10d
    (latest['_ret5'] <= 0.10)           # Not surged >10%
)
squeeze_pool = latest[squeeze_mask].copy()
P(f'  Step 1 - Squeeze pool: {len(squeeze_pool)} stocks')

# Step 2: Breakout trigger
if len(squeeze_pool) > 0:
    breakout_mask = (
        (squeeze_pool['vp_breakout'] > 1.3) |    # Volume > 1.3x 20d avg
        (squeeze_pool['tp_macd_turn'] == 1) |     # MACD just turned positive
        (squeeze_pool['mf_close_ma'] > 0.65)      # Closing at high of day
    )
    breakout = squeeze_pool[breakout_mask].copy()
    P(f'  Step 2 - Breakout trigger: {len(breakout)} stocks')
else:
    breakout = pd.DataFrame()
    P(f'  Step 2 - No squeeze pool')

# If too few, relax criteria
if len(breakout) < 10:
    P(f'  Relaxing criteria ...')
    squeeze_mask2 = (
        (latest['vp_squeeze'] < 0.85) &
        (latest['tp_atr_squeeze'] < 0.90) &
        (latest['_ret5'] <= 0.15)
    )
    squeeze_pool2 = latest[squeeze_mask2].copy()
    breakout_mask2 = (
        (squeeze_pool2['vp_breakout'] > 1.2) |
        (squeeze_pool2['tp_macd_turn'] == 1) |
        (squeeze_pool2['mf_close_ma'] > 0.60)
    )
    breakout = squeeze_pool2[breakout_mask2].copy()
    P(f'  Relaxed: {len(breakout)} stocks')

# Score breakout candidates
if len(breakout) > 0:
    # Score = squeeze tightness + breakout strength + sector alpha
    breakout['launch_score'] = (
        (1 - breakout['vp_squeeze']) * 2 +       # Tighter squeeze = better
        (breakout['vp_breakout'] - 1) * 1 +      # Stronger breakout = better
        breakout['sector_alpha'] * 10 +           # Sector alpha
        breakout['mf_close_ma'] * 0.5 +           # Closing strength
        breakout['tp_macd_turn'] * 0.3            # MACD confirmation
    )
    
    # Exclude already surged
    breakout = breakout[breakout['_ret5'] <= 0.15]
    
    top10 = breakout.nlargest(10, 'launch_score')
    
    P(f'\n[6] Top 10 Launch Candidates:')
    P(f'  {"#":<4} {"Code":<10} {"Name":<10} {"Price":>8} {"5d":>7} {"Score":>7} {"Sqz":>6} {"Brk":>6} {"MACD":>5}')
    P(f'  {"-"*65}')
    for i in range(len(top10)):
        r = top10.iloc[i]
        code = str(r['ts_code']); p = float(r.get('close',0))
        r5v = float(r.get('_ret5',0))*100; sc = float(r['launch_score'])
        sq = float(r.get('vp_squeeze',0)); bk = float(r.get('vp_breakout',0))
        mc = int(r.get('tp_macd_turn',0)); sa = float(r.get('sector_alpha',0))*100
        P(f'  {i+1:<4} {code:<10} {gsn(code.split(".")[0]):<10} {p:>8.2f} {r5v:>+6.1f}% {sc:>7.2f} {sq:>6.2f} {bk:>6.2f} {mc:>5}')
else:
    P(f'\n  No breakout candidates found today')

# Backtest: squeeze pool + breakout trigger
P(f'\n[7] Backtest ...')
dates = sorted(df['trade_date'].unique())
codes = sorted(df['ts_code'].unique())
n_dates, n_codes = len(dates), len(codes)
date_idx = {d: i for i, d in enumerate(dates)}
code_idx = {c: i for i, c in enumerate(codes)}
di = df['trade_date'].map(date_idx).values
ci = df['ts_code'].map(code_idx).values
vm = (~pd.isna(di)) & (~pd.isna(ci))
di = di[vm].astype(int); ci = ci[vm].astype(int)

rp = np.full((n_dates, n_codes), np.nan)
rp[di, ci] = df.loc[vm, 'next_return'].values

# Build factor pivots needed
needed = ['vp_squeeze','tp_atr_squeeze','vp_low_days','vp_breakout','tp_macd_turn','mf_close_ma','sector_alpha','_ret5']
fp = {}
for fn in needed:
    if fn in df.columns:
        fp[fn] = np.full((n_dates, n_codes), np.nan)
        fp[fn][di, ci] = df.loc[vm, fn].values

equity = 1.0; daily_rets = []; hold = None; days = 10
for idx in range(120, n_dates):
    days += 1
    if days >= 10:
        # Step 1: Squeeze
        sq = fp.get('vp_squeeze', None)
        atr = fp.get('tp_atr_squeeze', None)
        ld_arr = fp.get('vp_low_days', None)
        r5_arr = fp.get('_ret5', None)
        
        squeeze_ok = np.ones(n_codes, dtype=bool)
        if sq is not None: squeeze_ok &= (~np.isnan(sq[idx])) & (sq[idx] < 0.75)
        if atr is not None: squeeze_ok &= (~np.isnan(atr[idx])) & (atr[idx] < 0.80)
        if ld_arr is not None: squeeze_ok &= (~np.isnan(ld_arr[idx])) & (ld_arr[idx] >= 3)
        if r5_arr is not None: squeeze_ok &= (~np.isnan(r5_arr[idx])) & (r5_arr[idx] <= 0.10)
        
        # Step 2: Breakout
        bk = fp.get('vp_breakout', None)
        mc = fp.get('tp_macd_turn', None)
        cm = fp.get('mf_close_ma', None)
        sa = fp.get('sector_alpha', None)
        
        trigger = np.zeros(n_codes, dtype=bool)
        if bk is not None: trigger |= (~np.isnan(bk[idx])) & (bk[idx] > 1.3)
        if mc is not None: trigger |= (mc[idx] == 1)
        if cm is not None: trigger |= (~np.isnan(cm[idx])) & (cm[idx] > 0.65)
        
        candidates = np.where(squeeze_ok & trigger)[0]
        
        if len(candidates) < 5:
            # Relax
            squeeze_ok2 = np.ones(n_codes, dtype=bool)
            if sq is not None: squeeze_ok2 &= (~np.isnan(sq[idx])) & (sq[idx] < 0.85)
            if atr is not None: squeeze_ok2 &= (~np.isnan(atr[idx])) & (atr[idx] < 0.90)
            trigger2 = np.zeros(n_codes, dtype=bool)
            if bk is not None: trigger2 |= (~np.isnan(bk[idx])) & (bk[idx] > 1.2)
            if mc is not None: trigger2 |= (mc[idx] == 1)
            if cm is not None: trigger2 |= (~np.isnan(cm[idx])) & (cm[idx] > 0.60)
            candidates = np.where(squeeze_ok2 & trigger2)[0]
        
        if len(candidates) > 20:
            # Rank by score
            score = np.zeros(n_codes)
            if sq is not None: score += (1 - np.nan_to_num(sq[idx], nan=0.5)) * 2
            if bk is not None: score += (np.nan_to_num(bk[idx], nan=1) - 1) * 1
            if sa is not None: score += np.nan_to_num(sa[idx], nan=0) * 10
            cand_scores = score[candidates]
            top_idx = np.argsort(-cand_scores)[:20]
            new = candidates[top_idx]
        else:
            new = candidates
        
        if len(new) == 0:
            new = np.array([], dtype=int)
        
        if hold is not None and len(hold) > 0 and len(new) > 0:
            os_s = set(hold.tolist()); ns = set(new.tolist())
            ov = len(os_s & ns); ms = max(len(os_s), len(ns))
            turn = 1 - ov / ms if ms > 0 else 0
            equity *= (1 - turn * 0.002)
        hold = new; days = 0
    
    ret = 0
    if hold is not None and len(hold) > 0:
        r = rp[idx, hold]; v = r[~np.isnan(r)]
        if len(v) > 0: ret = v.mean(); equity *= (1 + ret)
    daily_rets.append(ret)

dr = np.array(daily_rets)
mu = np.nanmean(dr); sg = np.nanstd(dr)
sh = mu / sg * np.sqrt(252) if sg > 0 else 0
tr = np.prod(1 + dr) - 1; yrs = len(dr) / 252
ann = (1 + tr) ** (1/yrs) - 1 if yrs > 0 and tr > -1 else -1
e2 = np.cumprod(1 + dr)
mdd = ((e2 - np.maximum.accumulate(e2)) / np.maximum.accumulate(e2)).min()
win = (dr > 0).sum() / len(dr) * 100
mkt = np.nanmean(rp[120:], axis=1)
msh = np.nanmean(mkt) / np.nanstd(mkt) * np.sqrt(252)

P(f'  Sharpe: {sh:.3f}  Annual: {ann*100:.1f}%  MDD: {mdd*100:.1f}%  Win: {win:.1f}%')
P(f'  Market: {msh:.3f}  Alpha: {sh - msh:+.3f}')

# Save
_os.makedirs('reports', exist_ok=True)
result = {'date': str(ld), 'regime': regime, 'pos': pos_ratio,
    'squeeze_pool': int(len(squeeze_pool)) if 'squeeze_pool' in dir() else 0,
    'breakout': int(len(breakout)) if 'breakout' in dir() else 0,
    'bt': {'sharpe': sh, 'annual': ann, 'mdd': mdd, 'win': win, 'alpha': sh - msh}}
with open('reports/launch_strategy.json', 'w', encoding='utf-8') as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
P(f'\n  Saved: reports/launch_strategy.json')
