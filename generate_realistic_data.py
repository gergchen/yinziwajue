import pandas as pd
import numpy as np
from pathlib import Path

np.random.seed(42)

DATA_DIR = Path('data/raw')
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Generate realistic market data with regime cycles
n_stocks = 50
n_days = 1500  # ~6 years
dates = pd.bdate_range('2020-01-02', periods=n_days)

# Create regime cycles: bull -> sideways -> bear -> sideways -> bull
regime_len = n_days // 5
regimes = (
    ['bull'] * regime_len +
    ['sideways'] * regime_len +
    ['bear'] * regime_len +
    ['high_vol'] * regime_len +
    ['bull'] * (n_days - 4 * regime_len)
)

# Base parameters per regime
regime_params = {
    'bull':     {'drift': 0.0008, 'vol': 0.015},
    'bear':     {'drift': -0.0006, 'vol': 0.020},
    'sideways': {'drift': 0.0001, 'vol': 0.012},
    'high_vol': {'drift': -0.0002, 'vol': 0.035},
}

stocks = [f'{str(i).zfill(6)}.{"SZ" if i < 300000 else "SH"}' for i in np.random.choice(range(1, 604000), n_stocks, replace=False)]

rows = []
for code in stocks:
    price = np.random.uniform(10, 200)
    for day_idx, date in enumerate(dates):
        regime = regimes[day_idx]
        params = regime_params[regime]
        
        ret = np.random.normal(params['drift'], params['vol'])
        price = price * (1 + ret)
        price = max(price, 1.0)
        
        daily_vol = abs(np.random.normal(0, 0.01))
        high = price * (1 + daily_vol)
        low = price * (1 - daily_vol)
        opn = price * (1 + np.random.normal(0, 0.003))
        vol = np.random.randint(50000, 5000000)
        amount = vol * price
        
        rows.append({
            'ts_code': code,
            'trade_date': date,
            'open': round(opn, 2),
            'high': round(high, 2),
            'low': round(low, 2),
            'close': round(price, 2),
            'vol': vol,
            'amount': round(amount, 2)
        })

df = pd.DataFrame(rows)
df = df.sort_values(['ts_code', 'trade_date']).reset_index(drop=True)

# Compute returns
df['returns'] = df.groupby('ts_code')['close'].pct_change()
df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
df['log_return'] = np.log(df['close'] / df.groupby('ts_code')['close'].shift(1))
df['vwap'] = df['amount'] / df['vol']
df = df.replace([np.inf, -np.inf], np.nan)

path = DATA_DIR / 'daily.parquet'
df.to_parquet(path, index=False)

print(f'Generated: {len(df):,} rows, {n_stocks} stocks, {n_days} days')
print(f'Date range: {dates[0].date()} -> {dates[-1].date()}')
print(f'Regime distribution: {pd.Series(regimes).value_counts().to_dict()}')
