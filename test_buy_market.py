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

# Test 1: Random selection (baseline)
print("Random baseline (100 trials):")
sharpes = []
np.random.seed(42)
for _ in range(100):
    df['random'] = np.random.random(len(df))
    bt = RealisticBacktester(initial_cash=1_000_000, top_n=30, rebalance_freq='M')
    r = bt.run(df, 'random')
    sharpes.append(r['summary'].get('sharpe', 0))
print("  Mean Sharpe: %.3f  Std: %.3f" % (np.mean(sharpes), np.std(sharpes)))

# Test 2: Buy highest amount (most liquid)
df['neg_amount'] = -df['amount']
bt = RealisticBacktester(initial_cash=1_000_000, top_n=30, rebalance_freq='M')
r = bt.run(df, 'neg_amount')
s = r['summary']
print("\nBuy Highest Amount (most liquid):")
print("  Sharpe=%7.3f  Annual=%7.1f%%  MaxDD=%7.1f%%" % (s.get('sharpe',0), s.get('annual_return',0)*100, s.get('max_drawdown',0)*100))

# Test 3: Buy highest close (most expensive)
bt = RealisticBacktester(initial_cash=1_000_000, top_n=30, rebalance_freq='M')
r = bt.run(df, 'close')
s = r['summary']
print("\nBuy Highest Price:")
print("  Sharpe=%7.3f  Annual=%7.1f%%  MaxDD=%7.1f%%" % (s.get('sharpe',0), s.get('annual_return',0)*100, s.get('max_drawdown',0)*100))

# Test 4: Buy highest vol (most active)
bt = RealisticBacktester(initial_cash=1_000_000, top_n=30, rebalance_freq='M')
r = bt.run(df, 'vol')
s = r['summary']
print("\nBuy Highest Volume:")
print("  Sharpe=%7.3f  Annual=%7.1f%%  MaxDD=%7.1f%%" % (s.get('sharpe',0), s.get('annual_return',0)*100, s.get('max_drawdown',0)*100))

# Test 5: Equal weight all 792 stocks (market proxy)
print("\nMarket proxy (all 792 stocks equal weight):")
market_daily = df.groupby('trade_date')['next_return'].mean()
market_eq = (1 + market_daily.dropna()).cumprod()
total_ret = market_eq.iloc[-1] - 1
n_years = len(market_eq) / 252
ann_ret = (1 + total_ret) ** (1/n_years) - 1
ann_vol = market_daily.std() * np.sqrt(252)
sharpe = ann_ret / ann_vol if ann_vol > 0 else 0
mdd = ((market_eq / market_eq.expanding().max()) - 1).min()
print("  Sharpe=%7.3f  Annual=%7.1f%%  MaxDD=%7.1f%%" % (sharpe, ann_ret*100, mdd*100))
