import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.loader import load_data
from factors.factory import list_factors, get_factor

df = load_data()
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

print("Total factors:", len(list_factors()))
print("Data rows:", len(df), "Stocks:", df['ts_code'].nunique())

# Compute all factors
for name in list_factors():
    try:
        factor = get_factor(name)
        df[name] = factor.compute(df)
    except Exception as e:
        print(f"  [ERR] {name}: {e}")

# Run realistic backtest
from backtest.realistic_backtest import run_realistic_backtest

header = f"{'Factor':<30} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'Cost%':>8} {'WinRate':>8}"
print(f"\n{header}")
print("-" * 80)

results = []
for name in list_factors():
    if name not in df.columns:
        continue
    try:
        result = run_realistic_backtest(df, name, top_n=10, freq='M')
        s = result['summary']
        if s:
            line = f"{name:<30} {s.get('sharpe',0):>8.3f} {s.get('annual_return',0):>8.2%} {s.get('max_drawdown',0):>8.2%} {s.get('cost_ratio',0):>8.4%} {s.get('win_rate',0):>8.2%}"
            print(line)
            results.append((name, s))
    except Exception as e:
        print(f"{name:<30}  ERR: {e}")

# Sort by Sharpe
print(f"\n{'='*80}")
print("TOP 10 by Sharpe:")
print(f"{'='*80}")
results.sort(key=lambda x: x[1].get('sharpe', -999), reverse=True)
for name, s in results[:10]:
    print(f"  {name:<30} Sharpe={s.get('sharpe',0):>7.3f}  Annual={s.get('annual_return',0):>7.2%}  MaxDD={s.get('max_drawdown',0):>7.2%}")
