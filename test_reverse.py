import sys, warnings; warnings.filterwarnings('ignore')
sys.path.insert(0, 'd:/claude/yinziwajue')
from backtest.realistic_backtest import RealisticBacktester
from data.loader import load_data
from factors.factory import list_factors, get_factor
import pandas as pd, numpy as np

df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

for name in list_factors():
    try:
        df[name] = get_factor(name).compute(df)
    except: pass

bt = RealisticBacktester(initial_cash=1_000_000, top_n=30, rebalance_freq='M')

# Test: buy LOW-volume stocks (negate negative IC factors)
neg_ic_factors = ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change']

print("Single factor reversal (buy LOW values of negative-IC factors):")
for factor_name in neg_ic_factors:
    if factor_name not in df.columns:
        continue
    df_copy = df.copy()
    df_copy['neg'] = -df_copy[factor_name]
    result = bt.run(df_copy, 'neg')
    s = result['summary']
    print(f"  LOW-{factor_name:<20} Sharpe={s.get('sharpe',0):>7.3f}  Annual={s.get('annual_return',0):>7.1%}  MaxDD={s.get('max_drawdown',0):>7.1%}")

# Multi-factor composite
print("\nMulti-factor (all neg-IC factors reversed):")
composite = pd.Series(0.0, index=df.index)
valid = 0
for col in neg_ic_factors:
    if col not in df.columns:
        continue
    z = df.groupby('trade_date')[col].transform(lambda x: -(x - x.mean()) / (x.std() + 1e-10))
    composite += z.fillna(0)
    valid += 1
df['low_vol_comp'] = composite / valid
result = bt.run(df, 'low_vol_comp')
s = result['summary']
print(f"  Low-Vol Composite    Sharpe={s.get('sharpe',0):>7.3f}  Annual={s.get('annual_return',0):>7.1%}  MaxDD={s.get('max_drawdown',0):>7.1%}")

# Also test with Regime filter: only buy in bull/sideways
print("\nRegime-filtered (only buy in bull/sideways, stay cash in bear/high_vol):")
from regime.regime_detector import RegimeDetector
df = RegimeDetector().classify(df)
df['neg_comp'] = composite / valid

# Filter: only hold when regime is bull or sideways
df['filtered_comp'] = df['neg_comp']
bear_mask = df['regime'].isin(['bear', 'high_vol'])
df.loc[bear_mask, 'filtered_comp'] = 0  # cash in bear

result2 = bt.run(df, 'filtered_comp')
s2 = result2['summary']
print(f"  Regime-Filtered      Sharpe={s2.get('sharpe',0):>7.3f}  Annual={s2.get('annual_return',0):>7.1%}  MaxDD={s2.get('max_drawdown',0):>7.1%}")
