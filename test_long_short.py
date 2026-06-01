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
    try: df[name] = get_factor(name).compute(df)
    except: pass

# Test: buy LOW values of negative IC factors
bt = RealisticBacktester(initial_cash=1_000_000, top_n=30, rebalance_freq='M')
neg_factors = ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change']

for f in neg_factors:
    if f not in df.columns: continue
    df['neg_' + f] = -df[f]
    result = bt.run(df, 'neg_' + f)
    s = result['summary']
    print("LONG LOW-%-20s Sharpe=%7.3f  Annual=%7.1f%%  MaxDD=%7.1f%%" % (f, s.get('sharpe',0), s.get('annual_return',0)*100, s.get('max_drawdown',0)*100))

# Composite
comp = pd.Series(0.0, index=df.index)
cnt = 0
for f in neg_factors:
    if f not in df.columns: continue
    z = df.groupby('trade_date')[f].transform(lambda x: -(x - x.mean()) / (x.std() + 1e-10))
    comp += z.fillna(0)
    cnt += 1
df['low_vol_comp'] = comp / cnt

# Test different top_n
for n in [10, 20, 30, 50]:
    bt_n = RealisticBacktester(initial_cash=1_000_000, top_n=n, rebalance_freq='M')
    r = bt_n.run(df, 'low_vol_comp')
    s = r['summary']
    print("LOW-VOL Comp Top-%-3d  Sharpe=%7.3f  Annual=%7.1f%%  MaxDD=%7.1f%%  WinRate=%5.1f%%" % (n, s.get('sharpe',0), s.get('annual_return',0)*100, s.get('max_drawdown',0)*100, s.get('win_rate',0)*100))
