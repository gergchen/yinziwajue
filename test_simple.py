import sys, warnings; warnings.filterwarnings('ignore')
sys.path.insert(0, 'd:/claude/yinziwajue')
from backtest.realistic_backtest import RealisticBacktester
from data.loader import load_data
import pandas as pd, numpy as np

df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

# Market proxy
market_daily = df.groupby('trade_date')['next_return'].mean()
market_eq = (1 + market_daily.dropna()).cumprod()
total_ret = market_eq.iloc[-1] - 1
n_years = len(market_eq) / 252
ann_ret = (1 + total_ret) ** (1/n_years) - 1
ann_vol = market_daily.std() * np.sqrt(252)
sharpe = ann_ret / ann_vol if ann_vol > 0 else 0
mdd = ((market_eq / market_eq.expanding().max()) - 1).min()
print("Market (792 stocks equal weight):")
print("  Sharpe=%7.3f  Annual=%7.1f%%  MaxDD=%7.1f%%" % (sharpe, ann_ret*100, mdd*100))

# Random single trial
np.random.seed(42)
df['random'] = np.random.random(len(df))
bt = RealisticBacktester(initial_cash=1_000_000, top_n=30, rebalance_freq='M')
r = bt.run(df, 'random')
s = r['summary']
print("\nRandom Top30:")
print("  Sharpe=%7.3f  Annual=%7.1f%%  MaxDD=%7.1f%%" % (s.get('sharpe',0), s.get('annual_return',0)*100, s.get('max_drawdown',0)*100))

# Buy highest amount (most liquid)
df['neg_amount'] = -df['amount']
r = bt.run(df, 'neg_amount')
s = r['summary']
print("\nTop30 by Amount (most liquid):")
print("  Sharpe=%7.3f  Annual=%7.1f%%  MaxDD=%7.1f%%" % (s.get('sharpe',0), s.get('annual_return',0)*100, s.get('max_drawdown',0)*100))
