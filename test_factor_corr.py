"""新旧因子相关性分析"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
from data.loader import load_data
from factors.factory import list_factors, get_factor

df = load_data()
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

new_factors = ['rsi_14', 'bollinger_pos', 'dist_52w_high', 'mean_reversion_20',
               'rolling_sharpe_60', 'downside_deviation', 'return_consistency', 'max_recovery_speed',
               'obv_trend', 'volume_price_corr', 'volume_weighted_mom', 'smart_money_flow',
               'momentum_acceleration', 'volume_confirmed_mom', 'relative_strength_60', 'momentum_quality']

old_factors = ['momentum_120', 'volatility_60']

for name in new_factors + old_factors:
    try:
        factor = get_factor(name)
        df[name] = factor.compute(df)
    except:
        pass

# Cross-sectional correlation of new vs old
print("New factors correlation with momentum_120 and volatility_60:")
print(f"{'Factor':<28} {'vs mom120':>10} {'vs vol60':>10} {'IC':>10}")
print("-" * 60)

from evaluation.ic import calc_ic
for name in new_factors:
    if name not in df.columns:
        continue
    corr_mom = df[name].corr(df['momentum_120'])
    corr_vol = df[name].corr(df['volatility_60'])
    cross = df.dropna(subset=[name, 'next_return'])
    ic = calc_ic(cross[name], cross['next_return'])
    ic = float(ic) if ic is not None and not np.isnan(ic) else 0
    print(f"{name:<28} {corr_mom:>10.3f} {corr_vol:>10.3f} {ic:>10.4f}")
