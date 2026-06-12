import sys
import os
sys.path.insert(0, r'D:\claude\yinziwajue')
import pandas as pd
import numpy as np

# Load existing cache
cache = r'D:\claude\yinziwajue\data\cache\daily_full_factors.parquet'
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
print('Loaded cache:', df.shape)

# Import factor factory
from factors.factory import get_factor, list_factors

# New sell/T factors to compute
new_factors = [
    'rsi_overbought', 'bollinger_upper', 'volume_climax', 'smart_money_outflow',
    'momentum_exhaustion', 'atr_stop', 'turnover_spike',
    'intraday_range', 'gap_reversal', 'close_position_extreme', 'volume_reversal'
]

print('Computing new factors...')
for fname in new_factors:
    try:
        factor = get_factor(fname)
        df[fname] = factor.compute(df)
        print(f'  {fname}: OK (non-null: {df[fname].notna().sum()})')
    except Exception as e:
        print(f'  {fname}: FAILED - {e}')

# Save updated cache
df.to_parquet(cache, index=False)
print()
print('Cache saved:', df.shape)
print('Total columns:', len(df.columns))
