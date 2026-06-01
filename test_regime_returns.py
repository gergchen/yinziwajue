import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
from data.loader import load_data
from regime.regime_detector import RegimeDetector

df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

df = RegimeDetector().classify(df)

# Market return by regime
print("Market average return by regime:")
for regime in ['bull', 'sideways', 'bear', 'high_vol']:
    mask = df['regime'] == regime
    avg_ret = df.loc[mask, 'next_return'].mean()
    ann_ret = avg_ret * 252
    print(f"  {regime:<12} Daily={avg_ret:>8.4%}  Annualized={ann_ret:>8.2%}")

# Overall market return
avg_all = df['next_return'].mean()
print(f"  {'ALL':<12} Daily={avg_all:>8.4%}  Annualized={avg_all*252:>8.2%}")

# Also check: what if we only hold during bull?
print("\nRegime duration:")
regime_by_date = df.groupby('trade_date')['regime'].first()
total_days = len(regime_by_date)
for regime in ['bull', 'sideways', 'bear', 'high_vol']:
    days = (regime_by_date == regime).sum()
    print(f"  {regime:<12} {days:>4} days ({days/total_days:.1%})")
