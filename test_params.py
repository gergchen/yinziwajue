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

neg_factors = ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change']
comp = pd.Series(0.0, index=df.index)
cnt = 0
for f in neg_factors:
    if f not in df.columns: continue
    z = df.groupby('trade_date')[f].transform(lambda x: -(x - x.mean()) / (x.std() + 1e-10))
    comp += z.fillna(0)
    cnt += 1
df['best_comp'] = comp / max(cnt, 1)

print("Testing different Top-N and rebalance frequencies:")
print("%-8s %-8s %8s %8s %8s %8s" % ("TopN", "Freq", "Sharpe", "Annual", "MaxDD", "WinRate"))
print("-" * 55)

for n in [30, 50, 100, 150, 200]:
    for freq in ['M', 'W']:
        try:
            bt = RealisticBacktester(initial_cash=1_000_000, top_n=n, rebalance_freq=freq)
            r = bt.run(df, 'best_comp')
            s = r.get('summary', {})
            if s:
                print("%-8d %-8s %8.3f %7.1f%% %7.1f%% %6.1f%%" % (
                    n, freq, s.get('sharpe',0), s.get('annual_return',0)*100,
                    s.get('max_drawdown',0)*100, s.get('win_rate',0)*100))
            else:
                print("%-8d %-8s  (no result)" % (n, freq))
        except Exception as e:
            print("%-8d %-8s  ERR: %s" % (n, freq, e))
