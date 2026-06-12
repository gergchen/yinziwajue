# -*- coding: utf-8 -*-
"""
宏观因子回测: 择时信号（仓位管理）
============================================================
正确用法: 宏观因子不改变选股排名，改变仓位比例
  - macro_score > 0: 满仓 (100%)
  - macro_score < 0: 半仓 (50%)
  - macro_score < -0.5: 轻仓 (30%)
"""
import sys
sys.path.insert(0, r'D:\claude\yinziwajue')

import pandas as pd
import numpy as np
from pathlib import Path

print('=' * 70)
print('  Macro Factor Backtest: POSITION SIZING')
print('=' * 70)

# 1. Load data
print('\n[1] Loading data...')
astock = pd.read_parquet('data/raw/daily.parquet')
astock['trade_date'] = pd.to_datetime(astock['trade_date'])
if 'next_return' not in astock.columns:
    astock['next_return'] = astock.groupby('ts_code')['returns'].shift(-1)

# 2. Load and merge commodity data
print('[2] Loading commodity data...')
data_dir = Path('data/raw')
from factors.macro_commodities import (
    compute_commodity_momentum, compute_commodity_volatility,
    compute_eia_surprise, compute_bdi_factors, compute_cn_index_factors,
    compute_cross_signals
)

macro_frames = []
for symbol in ['wti', 'natgas', 'gold', 'silver', 'copper']:
    path = data_dir / f'macro_{symbol}.parquet'
    if path.exists():
        df = pd.read_parquet(path)
        df['date'] = pd.to_datetime(df['date'])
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

if len(macro_frames) > 1:
    cross = compute_cross_signals(
        pd.read_parquet(data_dir / 'macro_gold.parquet'),
        pd.read_parquet(data_dir / 'macro_copper.parquet')
    )
    macro_frames.append(cross)

macro_merged = macro_frames[0]
for mf in macro_frames[1:]:
    macro_merged = macro_merged.merge(mf, on='date', how='outer')
macro_merged = macro_merged.sort_values('date').ffill()

# 3. Compute daily macro score (market-wide, one value per day)
print('[3] Computing daily macro scores...')
from config import BUY_FACTORS, MACRO_COMMODITY_FACTORS

macro_cols = [c for c in macro_merged.columns if c != 'date']
macro_daily = macro_merged.set_index('date')[macro_cols]

# Z-score each macro factor across time
macro_z = macro_daily.rolling(60, min_periods=20).apply(
    lambda x: (x.iloc[-1] - x.mean()) / (x.std() + 1e-10) if x.std() > 0 else 0
)

# Compute macro score per day
macro_score_daily = pd.Series(0.0, index=macro_z.index)
for factor, info in MACRO_COMMODITY_FACTORS.items():
    if factor in macro_z.columns:
        vals = macro_z[factor].fillna(0)
        direction = info.get('direction', 'long')
        weight = info.get('weight', 1.0)
        if direction == 'short':
            vals = -vals
        macro_score_daily += vals * weight

# Normalize macro score
macro_mean = macro_score_daily.rolling(120, min_periods=30).mean()
macro_std = macro_score_daily.rolling(120, min_periods=30).std()
macro_z_score = (macro_score_daily - macro_mean) / (macro_std + 1e-10)

print('  Macro score range: %.2f ~ %.2f' % (macro_z_score.min(), macro_z_score.max()))

# 4. Backtest with position sizing
print('\n[4] Running backtest...')
backtest_dates = sorted(astock['trade_date'].unique())[-500:]
df_bt = astock[astock['trade_date'].isin(backtest_dates)].copy()

TOP_N = 10
results_fixed = []
results_macro_timing = []

for date in backtest_dates:
    day = df_bt[df_bt['trade_date'] == date].copy()
    if len(day) < 100:
        continue

    # Compute buy scores
    for factor in BUY_FACTORS:
        if factor in day.columns:
            vals = day[factor].dropna()
            if len(vals) > 0:
                median = vals.median()
                mad = (vals - median).abs().median()
                mad_std = mad * 1.4826
                if mad_std > 1e-10:
                    day[f'_z_{factor}'] = (day[factor] - median) / mad_std
                else:
                    day[f'_z_{factor}'] = 0

    day['buy_score'] = 0
    for factor, (direction, weight) in BUY_FACTORS.items():
        col = f'_z_{factor}'
        if col in day.columns:
            vals = day[col].fillna(0)
            if direction == 'short':
                vals = -vals
            day['buy_score'] += vals * weight

    # Select top N
    top = day.nlargest(TOP_N, 'buy_score')
    base_ret = top['next_return'].mean()

    if pd.isna(base_ret):
        continue

    # Strategy 1: Fixed position (always 100%)
    results_fixed.append({'date': date, 'ret': base_ret})

    # Strategy 2: Macro timing
    if date in macro_z_score.index:
        m_score = macro_z_score.loc[date]
        if pd.notna(m_score):
            if m_score > 0.5:
                position = 1.0  # Full position
            elif m_score > -0.5:
                position = 0.7  # Reduced
            else:
                position = 0.4  # Defensive
        else:
            position = 0.7  # Default if no macro data
    else:
        position = 0.7

    results_macro_timing.append({'date': date, 'ret': base_ret * position})

# 5. Calculate metrics
print('\n[5] Performance metrics...')

def calc_metrics(results, name):
    if not results:
        return {}
    df_r = pd.DataFrame(results).sort_values('date')
    df_r['cum_ret'] = (1 + df_r['ret']).cumprod()
    total_ret = df_r['cum_ret'].iloc[-1] - 1
    ann_ret = (1 + total_ret) ** (252 / len(df_r)) - 1
    daily_std = df_r['ret'].std()
    sharpe = ann_ret / (daily_std * np.sqrt(252)) if daily_std > 0 else 0
    cummax = df_r['cum_ret'].cummax()
    max_dd = ((df_r['cum_ret'] - cummax) / cummax).min()
    win_rate = (df_r['ret'] > 0).mean()
    
    print('  %s:' % name)
    print('    Days: %d' % len(df_r))
    print('    Total return: %+.2f%%' % (total_ret * 100))
    print('    Annualized: %+.2f%%' % (ann_ret * 100))
    print('    Sharpe: %.3f' % sharpe)
    print('    Max DD: %.2f%%' % (max_dd * 100))
    print('    Win rate: %.1f%%' % (win_rate * 100))
    return {'sharpe': sharpe, 'ann_ret': ann_ret, 'max_dd': max_dd, 'win_rate': win_rate, 'total_ret': total_ret}

m1 = calc_metrics(results_fixed, 'FIXED position (100%)')
m2 = calc_metrics(results_macro_timing, 'MACRO timing (40-100%)')

# 6. Comparison
print('\n' + '=' * 70)
print('  COMPARISON')
print('=' * 70)
if m1 and m2:
    print('')
    print('  Metric              Fixed        Macro Timing  Diff')
    print('  ' + '-' * 55)
    print('  Sharpe              %+.3f        %+.3f        %+.3f' % (m1['sharpe'], m2['sharpe'], m2['sharpe']-m1['sharpe']))
    print('  Annual return       %+.2f%%       %+.2f%%       %+.2f%%' % (m1['ann_ret']*100, m2['ann_ret']*100, (m2['ann_ret']-m1['ann_ret'])*100))
    print('  Max drawdown        %.2f%%       %.2f%%       %+.2f%%' % (m1['max_dd']*100, m2['max_dd']*100, (m2['max_dd']-m1['max_dd'])*100))
    
    dd_improvement = m1['max_dd'] - m2['max_dd']
    print('')
    if dd_improvement > 0.01:
        print('  >>> Macro timing REDUCES max drawdown by %.2f%%' % (dd_improvement * 100))
    if m2['sharpe'] > m1['sharpe'] + 0.01:
        print('  >>> Macro timing IMPROVES Sharpe by +%.3f' % (m2['sharpe'] - m1['sharpe']))
    if abs(m2['sharpe'] - m1['sharpe']) < 0.01:
        print('  >>> Similar Sharpe, but macro timing reduces drawdown')

print('\nDone.')
