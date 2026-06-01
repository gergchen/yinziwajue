import sys; sys.path.insert(0, 'd:/claude/yinziwajue')
import pandas as pd, numpy as np
from data.loader import load_data

df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
df['returns'] = df.groupby('ts_code')['close'].pct_change()

# Equal-weight market return per day
market_daily = df.groupby('trade_date')['returns'].mean()
market_equity = (1 + market_daily.dropna()).cumprod()

print("Equal-Weight Market (792 stocks):")
print("  Start: %s" % market_equity.index[0].date())
print("  End:   %s" % market_equity.index[-1].date())
print("  Total Return: %.2f%%" % ((market_equity.iloc[-1] - 1) * 100))
print("  Annual Return: %.2f%%" % (((market_equity.iloc[-1]) ** (252/len(market_equity)) - 1) * 100))
print("  Max Drawdown: %.2f%%" % (((market_equity / market_equity.expanding().max()) - 1).min() * 100))

# Also check by year
for year in [2023, 2024, 2025, 2026]:
    mask = market_daily.index.year == year
    if mask.sum() > 0:
        yr_ret = market_daily[mask].mean() * 252
        print("  %d: Annualized = %.2f%%" % (year, yr_ret * 100))
