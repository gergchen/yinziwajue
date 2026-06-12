# -*- coding: utf-8 -*-
"""宏观因子时序IC分析 — 正确的评估方式"""
import sys
sys.path.insert(0, r'D:\claude\yinziwajue')

import pandas as pd
import numpy as np
from pathlib import Path

print('=' * 70)
print('  Macro Factor TIME-SERIES IC Analysis')
print('=' * 70)

# 1. Load and compute
print('\n[1] Loading data...')
from factors.macro_commodities import compute_macro_factors

astock = pd.read_parquet('data/raw/daily.parquet')
astock['trade_date'] = pd.to_datetime(astock['trade_date'])

result = compute_macro_factors(astock, data_dir=Path('data/raw'))

# 2. Compute market-wide daily return (equal-weighted)
print('[2] Computing market returns...')
mkt = result.groupby('trade_date').agg(
    mkt_ret=('returns', 'mean'),
).reset_index()
mkt = mkt.sort_values('trade_date')
mkt['mkt_ret_fwd1'] = mkt['mkt_ret'].shift(-1)  # next day market return

# 3. Get one row per day for macro factors
print('[3] Extracting daily macro factors...')
macro_cols = [c for c in result.columns if c.startswith(('wti_', 'natgas_', 'gold_', 'silver_', 'copper_', 'bdi_', 'cn_', 'eia_'))]

# Take first stock's values (same for all stocks per day)
daily_macro = result.groupby('trade_date')[macro_cols].first().reset_index()

# Merge with market returns
merged = mkt.merge(daily_macro, on='trade_date', how='inner')
merged = merged.dropna(subset=['mkt_ret_fwd1'])
print('  Merged: %d days' % len(merged))

# 4. Calculate time-series IC (rolling 60-day correlation)
print('\n[4] Calculating time-series IC...')
print('  %-25s %8s %8s %8s %8s %8s' % ('Factor', 'IC', 'IR', 'WinRate', 'p-value', 'Days'))

results = []
for col in macro_cols:
    valid = merged[[col, 'mkt_ret_fwd1']].dropna()
    if len(valid) < 60:
        results.append({'factor': col, 'ic': 0, 'ir': 0, 'win_rate': 0, 'p_value': 1, 'days': len(valid)})
        continue

    # Rolling 60-day correlation
    rolling_ic = valid[col].rolling(60).corr(valid['mkt_ret_fwd1']).dropna()
    
    if len(rolling_ic) < 10:
        results.append({'factor': col, 'ic': 0, 'ir': 0, 'win_rate': 0, 'p_value': 1, 'days': len(rolling_ic)})
        continue

    from scipy import stats
    ic_mean = rolling_ic.mean()
    ic_std = rolling_ic.std()
    ir = ic_mean / ic_std if ic_std > 0 else 0
    win_rate = (rolling_ic > 0).mean()
    t_stat, p_val = stats.ttest_1samp(rolling_ic.dropna(), 0)

    results.append({
        'factor': col,
        'ic': ic_mean,
        'ir': ir,
        'win_rate': win_rate,
        'p_value': p_val,
        'days': len(rolling_ic),
    })

# 5. Also calculate full-period IC (simple correlation)
print('\n[5] Full-period correlation...')
full_period = []
for col in macro_cols:
    valid = merged[[col, 'mkt_ret_fwd1']].dropna()
    if len(valid) < 60:
        full_period.append({'factor': col, 'corr': 0, 'p_value': 1, 'days': len(valid)})
        continue
    corr, p_val = stats.pearsonr(valid[col], valid['mkt_ret_fwd1'])
    full_period.append({'factor': col, 'corr': corr, 'p_value': p_val, 'days': len(valid)})

# 6. Quintile analysis
print('\n[6] Quintile analysis (top 20%% vs bottom 20%% days)...')
quintile_results = []
for col in macro_cols:
    valid = merged[[col, 'mkt_ret_fwd1']].dropna()
    if len(valid) < 100:
        quintile_results.append({'factor': col, 'q5_ret': 0, 'q1_ret': 0, 'spread': 0, 'days': len(valid)})
        continue
    
    valid = valid.copy()
    valid['quintile'] = pd.qcut(valid[col], 5, labels=False, duplicates='drop') + 1
    q5_ret = valid[valid['quintile'] == 5]['mkt_ret_fwd1'].mean()
    q1_ret = valid[valid['quintile'] == 1]['mkt_ret_fwd1'].mean()
    spread = q5_ret - q1_ret
    quintile_results.append({
        'factor': col,
        'q5_ret': q5_ret,
        'q1_ret': q1_ret,
        'spread': spread,
        'days': len(valid),
    })

# 7. Summary
print('\n' + '=' * 70)
print('  TIME-SERIES IC RANKING')
print('=' * 70)

df_ts = pd.DataFrame(results)
df_ts['abs_ic'] = df_ts['ic'].abs()
df_ts = df_ts.sort_values('abs_ic', ascending=False)

print('')
print('  %-25s %8s %8s %8s %8s %6s' % ('Factor', 'IC', 'IR', 'WinRate', 'p-value', 'Days'))
print('  ' + '-' * 70)
for _, row in df_ts.iterrows():
    sig = '***' if row['p_value'] < 0.01 else '**' if row['p_value'] < 0.05 else '*' if row['p_value'] < 0.1 else ''
    print('  %-25s %8.4f %8.2f %7.1f%% %8.4f %5d %s' % (
        row['factor'], row['ic'], row['ir'], row['win_rate']*100, row['p_value'], row['days'], sig))

# Full-period correlation
print('\n' + '=' * 70)
print('  FULL-PERIOD CORRELATION')
print('=' * 70)
df_fp = pd.DataFrame(full_period)
df_fp['abs_corr'] = df_fp['corr'].abs()
df_fp = df_fp.sort_values('abs_corr', ascending=False)

print('')
print('  %-25s %8s %8s %6s' % ('Factor', 'Corr', 'p-value', 'Days'))
print('  ' + '-' * 55)
for _, row in df_fp.iterrows():
    sig = '***' if row['p_value'] < 0.01 else '**' if row['p_value'] < 0.05 else '*' if row['p_value'] < 0.1 else ''
    print('  %-25s %8.4f %8.4f %5d %s' % (row['factor'], row['corr'], row['p_value'], row['days'], sig))

# Quintile analysis
print('\n' + '=' * 70)
print('  QUINTILE ANALYSIS')
print('=' * 70)
df_q = pd.DataFrame(quintile_results)
df_q['abs_spread'] = df_q['spread'].abs()
df_q = df_q.sort_values('abs_spread', ascending=False)

print('')
print('  %-25s %8s %8s %8s %6s' % ('Factor', 'Q5(top)', 'Q1(bot)', 'Spread', 'Days'))
print('  ' + '-' * 60)
for _, row in df_q.iterrows():
    if row['days'] < 100:
        continue
    print('  %-25s %7.4f%% %7.4f%% %7.4f%% %5d' % (
        row['factor'], row['q5_ret']*100, row['q1_ret']*100, row['spread']*100, row['days']))

# Significant factors
print('\n' + '=' * 70)
sig_ts = df_ts[df_ts['p_value'] < 0.1]
print('  SIGNIFICANT TIME-SERIES FACTORS (p < 0.10): %d / %d' % (len(sig_ts), len(df_ts)))
if len(sig_ts) > 0:
    for _, row in sig_ts.iterrows():
        direction = 'POSITIVE' if row['ic'] > 0 else 'NEGATIVE'
        print('  - %s: IC=%.4f (%s) %s' % (row['factor'], row['ic'], direction, '***' if row['p_value'] < 0.01 else '**' if row['p_value'] < 0.05 else '*'))
else:
    print('  No statistically significant factors at p < 0.10')

# Top 5 actionable
print('\n' + '=' * 70)
print('  TOP 5 ACTIONABLE FACTORS')
print('=' * 70)
top5 = df_ts.head(5)
for _, row in top5.iterrows():
    direction = 'LONG' if row['ic'] > 0 else 'SHORT'
    print('  %s: IC=%.4f  IR=%.2f  WinRate=%.0f%% (%s)' % (
        row['factor'], row['ic'], row['ir'], row['win_rate']*100, direction))

print('\nDone.')
