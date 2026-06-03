"""
recompute_sell_t_factors.py - 只计算卖出和做T因子的最新值
============================================================
只计算最新日期的数据，不重算4M行历史缓存
============================================================
"""
import sys
import os
sys.path.insert(0, r'D:\claude\yinziwajue')
import pandas as pd
import numpy as np

# 加载缓存
cache = r'D:\claude\yinziwajue\data\cache\daily_full_factors.parquet'
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
print('Loaded cache:', df.shape)

# 只取最近30天的数据来计算因子 (需要滚动窗口)
recent_dates = df['trade_date'].sort_values().unique()[-30:]
df_recent = df[df['trade_date'].isin(recent_dates)].copy()
print('Recent data (30 days):', df_recent.shape)

# 导入因子工厂
from factors.factory import get_factor

# 新因子列表
new_factors = [
    'rsi_overbought', 'bollinger_upper', 'volume_climax', 'smart_money_outflow',
    'momentum_exhaustion', 'atr_stop', 'turnover_spike',
    'intraday_range', 'gap_reversal', 'close_position_extreme', 'volume_reversal'
]

# 计算新因子
for fname in new_factors:
    try:
        factor = get_factor(fname)
        df_recent[fname] = factor.compute(df_recent)
        non_null = df_recent[fname].notna().sum()
        print(f'  {fname}: OK ({non_null} non-null)')
    except Exception as e:
        print(f'  {fname}: FAILED - {e}')

# 将新因子列合并回原缓存
# 只更新最新日期的数据
last_date = df_recent['trade_date'].max()
print(f'\nMerging back to cache for date {last_date}...')

for fname in new_factors:
    if fname in df_recent.columns:
        # 添加新列到原df (如果不存在)
        if fname not in df.columns:
            df[fname] = np.nan
        # 只更新最近30天的数据
        mask = df['trade_date'].isin(recent_dates)
        df.loc[mask, fname] = df_recent[fname].values

# 保存
df.to_parquet(cache, index=False)
print(f'\nCache updated! Shape: {df.shape}, Columns: {len(df.columns)}')
print('New factor columns added:', new_factors)

# 验证
print('\n=== 验证最新日期因子值 ===')
latest = df[df['trade_date'] == last_date]
stocks = ['300956', '300197', '300649', '300849', '301329', '301236', '300967', '300103', '603890', '301107']
for stock in stocks:
    sdata = latest[latest['ts_code'].str.startswith(stock)]
    if not sdata.empty:
        row = sdata.iloc[0]
        sell_vals = {f: row.get(f, None) for f in new_factors[:7]}
        t_vals = {f: row.get(f, None) for f in new_factors[7:]}
        print(f'{stock}: sell={sell_vals}, t={t_vals}')
