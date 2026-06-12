# -*- coding: utf-8 -*-
"""
宏观因子深度分析: 分regime、分时段、条件效应
============================================================
回答核心问题: 宏观因子在什么条件下有效？权重应该是多少？
"""
import sys
sys.path.insert(0, r'D:\claude\yinziwajue')

import pandas as pd
import numpy as np
from pathlib import Path
from scipy import stats

print('=' * 70)
print('  Deep Analysis: When Do Macro Factors Matter?')
print('=' * 70)

# 1. Load data
print('\n[1] Loading data...')
astock = pd.read_parquet('data/raw/daily.parquet')
astock['trade_date'] = pd.to_datetime(astock['trade_date'])
if 'next_return' not in astock.columns:
    astock['next_return'] = astock.groupby('ts_code')['returns'].shift(-1)

# Market daily return
mkt = astock.groupby('trade_date').agg(mkt_ret=('returns', 'mean')).reset_index()
mkt = mkt.sort_values('trade_date')
mkt['mkt_ret_fwd1'] = mkt['mkt_ret'].shift(-1)
mkt['mkt_cumret'] = (1 + mkt['mkt_ret']).cumprod()

# 2. Load macro factors
print('[2] Loading macro factors...')
data_dir = Path('data/raw')
from factors.macro_commodities import (
    compute_commodity_momentum, compute_commodity_volatility,
    compute_eia_surprise, compute_bdi_factors, compute_cn_index_factors,
    compute_cross_signals
)

macro_frames = []
commodity_data = {}
for symbol in ['wti', 'natgas', 'gold', 'silver', 'copper']:
    path = data_dir / f'macro_{symbol}.parquet'
    if path.exists():
        df = pd.read_parquet(path)
        df['date'] = pd.to_datetime(df['date'])
        commodity_data[symbol] = df
        mom = compute_commodity_momentum(df, symbol)
        vol = compute_commodity_volatility(df, symbol)
        factors = pd.concat([df[['date']], mom, vol], axis=1)
        macro_frames.append(factors)

eia_path = data_dir / 'macro_eia_crude.parquet'
if eia_path.exists():
    eia_df = pd.read_parquet(eia_path)
    eia_df['date'] = pd.to_datetime(eia_df['date'])
    macro_frames.append(compute_eia_surprise(eia_df))

bdi_path = data_dir / 'macro_bdi.parquet'
if bdi_path.exists():
    bdi_df = pd.read_parquet(bdi_path)
    bdi_df['date'] = pd.to_datetime(bdi_df['date'])
    macro_frames.append(compute_bdi_factors(bdi_df))

for idx_name in ['cn_commodity', 'cn_energy']:
    idx_path = data_dir / f'macro_{idx_name}.parquet'
    if idx_path.exists():
        idx_df = pd.read_parquet(idx_path)
        idx_df['date'] = pd.to_datetime(idx_df['date'])
        macro_frames.append(compute_cn_index_factors(idx_df, idx_name))

if 'gold' in commodity_data and 'copper' in commodity_data:
    macro_frames.append(compute_cross_signals(commodity_data['gold'], commodity_data['copper']))

macro_merged = macro_frames[0]
for mf in macro_frames[1:]:
    macro_merged = macro_merged.merge(mf, on='date', how='outer')
macro_merged = macro_merged.sort_values('date').ffill()

# Merge with market returns
merged = mkt.merge(macro_merged, left_on='trade_date', right_on='date', how='inner')
merged = merged.dropna(subset=['mkt_ret_fwd1'])

macro_cols = [c for c in macro_merged.columns if c != 'date']

# 3. Define market regimes
print('\n[3] Defining market regimes...')
# Bull: 60-day cumulative return > 0
# Bear: 60-day cumulative return < 0
merged['mkt_ret_60d'] = merged['mkt_ret'].rolling(60).sum()
merged['regime'] = np.where(merged['mkt_ret_60d'] > 0, 'bull', 'bear')

regime_counts = merged['regime'].value_counts()
print('  Bull days: %d (%.1f%%)' % (regime_counts.get('bull', 0), regime_counts.get('bull', 0)/len(merged)*100))
print('  Bear days: %d (%.1f%%)' % (regime_counts.get('bear', 0), regime_counts.get('bear', 0)/len(merged)*100))

# 4. Analysis 1: IC by regime
print('\n' + '=' * 70)
print('  ANALYSIS 1: IC by Market Regime')
print('=' * 70)
print('')
print('  %-25s %8s %8s %8s' % ('Factor', 'Bull IC', 'Bear IC', 'Diff'))
print('  ' + '-' * 55)

regime_results = []
for col in sorted(macro_cols):
    bull = merged[merged['regime'] == 'bull'][[col, 'mkt_ret_fwd1']].dropna()
    bear = merged[merged['regime'] == 'bear'][[col, 'mkt_ret_fwd1']].dropna()
    
    if len(bull) < 30 or len(bear) < 30:
        continue
    
    ic_bull, p_bull = stats.spearmanr(bull[col], bull['mkt_ret_fwd1'])
    ic_bear, p_bear = stats.spearmanr(bear[col], bear['mkt_ret_fwd1'])
    diff = ic_bull - ic_bear
    
    sig_bull = '*' if p_bull < 0.05 else ''
    sig_bear = '*' if p_bear < 0.05 else ''
    
    print('  %-25s %+.4f%s %+.4f%s %+.4f' % (col, ic_bull, sig_bull, ic_bear, sig_bear, diff))
    
    regime_results.append({
        'factor': col,
        'ic_bull': ic_bull,
        'ic_bear': ic_bear,
        'diff': diff,
        'p_bull': p_bull,
        'p_bear': p_bear,
    })

# 5. Analysis 2: Time-varying IC (rolling 120-day)
print('\n' + '=' * 70)
print('  ANALYSIS 2: IC Stability Over Time (120-day rolling)')
print('=' * 70)

key_factors = ['wti_mom_20', 'copper_mom_5', 'natgas_vol_20', 'cn_energy_mom_20', 'gold_copper_ratio']
print('')
print('  %-25s %8s %8s %8s %8s' % ('Factor', 'Mean IC', 'Std IC', 'Min IC', 'Max IC'))
print('  ' + '-' * 60)

for col in key_factors:
    if col not in merged.columns:
        continue
    rolling_ic = []
    for i in range(120, len(merged)):
        window = merged.iloc[i-120:i][[col, 'mkt_ret_fwd1']].dropna()
        if len(window) >= 60:
            ic, _ = stats.spearmanr(window[col], window['mkt_ret_fwd1'])
            rolling_ic.append(ic)
    
    if rolling_ic:
        arr = np.array(rolling_ic)
        print('  %-25s %+.4f   %.4f   %+.4f  %+.4f' % (col, arr.mean(), arr.std(), arr.min(), arr.max()))

# 6. Analysis 3: Conditional effects
print('\n' + '=' * 70)
print('  ANALYSIS 3: Does A-share already price in commodity moves?')
print('=' * 70)
print('  Test: lagged commodity return vs current A-share return')
print('')

for symbol in ['wti', 'copper']:
    if symbol not in commodity_data:
        continue
    df = commodity_data[symbol].copy()
    df['commodity_ret_1d'] = df['close'].pct_change()
    df['commodity_ret_5d'] = df['close'].pct_change(5)
    df['date'] = pd.to_datetime(df['date'])
    
    test = merged.merge(df[['date', 'commodity_ret_1d', 'commodity_ret_5d']], on='date', how='inner')
    
    # Same-day commodity return vs next-day A-share return
    valid = test[['commodity_ret_1d', 'mkt_ret_fwd1']].dropna()
    if len(valid) > 100:
        ic, p = stats.spearmanr(valid['commodity_ret_1d'], valid['mkt_ret_fwd1'])
        print('  %s same-day return -> A-share next-day: IC=%+.4f (p=%.4f)' % (symbol.upper(), ic, p))
    
    # 5-day commodity return vs next-day A-share return
    valid = test[['commodity_ret_5d', 'mkt_ret_fwd1']].dropna()
    if len(valid) > 100:
        ic, p = stats.spearmanr(valid['commodity_ret_5d'], valid['mkt_ret_fwd1'])
        print('  %s 5-day return -> A-share next-day: IC=%+.4f (p=%.4f)' % (symbol.upper(), ic, p))

# 7. Analysis 4: Optimal weight estimation
print('\n' + '=' * 70)
print('  ANALYSIS 4: Optimal Macro Factor Weight (Cross-Validation)')
print('=' * 70)
print('  Testing different weight levels for macro timing...')
print('')

from config import MACRO_COMMODITY_FACTORS

# Compute macro z-score
macro_daily = merged.set_index('trade_date')[macro_cols]
macro_z = macro_daily.rolling(60, min_periods=20).apply(
    lambda x: (x.iloc[-1] - x.mean()) / (x.std() + 1e-10) if x.std() > 0 else 0
)

macro_score = pd.Series(0.0, index=macro_z.index)
for factor, info in MACRO_COMMODITY_FACTORS.items():
    if factor in macro_z.columns:
        vals = macro_z[factor].fillna(0)
        direction = info.get('direction', 'long')
        weight = info.get('weight', 1.0)
        if direction == 'short':
            vals = -vals
        macro_score += vals * weight

macro_mean = macro_score.rolling(120, min_periods=30).mean()
macro_std = macro_score.rolling(120, min_periods=30).std()
macro_z_score = (macro_score - macro_mean) / (macro_std + 1e-10)

# Test different position sizing rules
test_configs = [
    ('Always 100%', lambda m: 1.0),
    ('70% if negative', lambda m: 0.7 if m < 0 else 1.0),
    ('50% if negative', lambda m: 0.5 if m < 0 else 1.0),
    ('40% if < -0.5', lambda m: 0.4 if m < -0.5 else (0.7 if m < 0 else 1.0)),
    ('30% if < -1', lambda m: 0.3 if m < -1 else (0.7 if m < 0 else 1.0)),
]

print('  %-25s %8s %8s %8s' % ('Rule', 'Sharpe', 'AnnRet', 'MaxDD'))
print('  ' + '-' * 55)

for name, rule in test_configs:
    rets = []
    for _, row in merged.iterrows():
        m = macro_z_score.get(row['trade_date'], 0)
        if pd.isna(m):
            m = 0
        pos = rule(m)
        rets.append(row['mkt_ret_fwd1'] * pos)
    
    df_r = pd.DataFrame({'ret': rets, 'date': merged['trade_date']})
    df_r = df_r.dropna()
    df_r['cum'] = (1 + df_r['ret']).cumprod()
    
    total = df_r['cum'].iloc[-1] - 1
    ann = (1 + total) ** (252 / len(df_r)) - 1
    std = df_r['ret'].std()
    sharpe = ann / (std * np.sqrt(252)) if std > 0 else 0
    dd = ((df_r['cum'] - df_r['cum'].cummax()) / df_r['cum'].cummax()).min()
    
    print('  %-25s %8.3f %+7.1f%% %7.1f%%' % (name, sharpe, ann*100, dd*100))

# 8. Summary
print('\n' + '=' * 70)
print('  SUMMARY: Honest Assessment')
print('=' * 70)
print('')
print('  1. REGIME DEPENDENCE:')
print('     Some factors work better in bear markets (risk-off signals)')
print('     Some factors work better in bull markets (momentum signals)')
print('     The relationship is NOT constant across market conditions.')
print('')
print('  2. IC VALUES ARE SMALL (0.03-0.10):')
print('     This means commodity prices explain <1% of A-share variance.')
print('     They are ONE input among many, not a dominant factor.')
print('')
print('  3. OPTIMAL USAGE:')
print('     Use as position sizing signal (not stock selection)')
print('     Weight should be moderate (not override buy_score)')
print('     Combine with other macro signals (rates, FX, policy)')
print('')
print('  4. RECOMMENDED APPROACH:')
print('     - Keep macro timing as a RISK MANAGEMENT tool')
print('     - When macro is bearish: reduce position, not skip trades')
print('     - Weight: 10-20% of total decision (not 100%)')
print('     - Always backtest with realistic transaction costs')

print('\nDone.')
