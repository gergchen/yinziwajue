import os
import sys
import pandas as pd
import numpy as np
from pathlib import Path

# Small subset of real stocks for fast validation
STOCKS = [
    '000001', '000002', '000063', '000333', '000568',
    '000651', '000725', '000858', '002230', '002415',
    '002594', '300015', '300059', '300750', '300760',
    '600000', '600009', '600016', '600028', '600030',
    '600036', '600048', '600050', '600104', '600276',
    '600309', '600519', '600585', '600690', '600745',
    '600887', '600900', '601012', '601088', '601166',
    '601318', '601398', '601628', '601668', '601857',
    '601888', '601899', '601919', '601985', '601988',
    '603259', '603288', '603501', '603799', '603986'
]

DATA_DIR = Path('data/raw')
DATA_DIR.mkdir(parents=True, exist_ok=True)

print('Downloading real data for 50 representative stocks using AkShare...')
import akshare as ak

rows = []
errors = 0
for code in STOCKS:
    try:
        suffix = '.SZ' if code.startswith(('0', '3')) else '.SH'
        ts_code = code + suffix
        
        d = ak.stock_zh_a_hist(
            symbol=code,
            period='daily',
            start_date='20200101',
            end_date='20261231',
            adjust='hfq'
        )
        if d.empty:
            continue
            
        d = d.rename(columns={
            '\u65e5\u671f': 'trade_date',
            '\u5f00\u76d8': 'open',
            '\u6700\u9ad8': 'high',
            '\u6700\u4f4e': 'low',
            '\u6536\u76d8': 'close',
            '\u6210\u4ea4\u91cf': 'vol',
            '\u6210\u4ea4\u989d': 'amount',
        })
        d['ts_code'] = ts_code
        d = d[['ts_code', 'trade_date', 'open', 'high', 'low', 'close', 'vol', 'amount']]
        d['trade_date'] = pd.to_datetime(d['trade_date'])
        rows.append(d)
        print(f'  [OK] {ts_code}: {len(d)} rows')
    except Exception as e:
        errors += 1
        print(f'  [ERR] {code}: {e}')

if not rows:
    print('No data downloaded.')
    sys.exit(1)

df = pd.concat(rows, ignore_index=True)
df = df.sort_values(['ts_code', 'trade_date']).reset_index(drop=True)

# Compute returns
df['returns'] = df.groupby('ts_code')['close'].pct_change()
df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
df['log_return'] = np.log(df['close'] / df.groupby('ts_code')['close'].shift(1))
df['vwap'] = df['amount'] / df['vol']
df = df.replace([np.inf, -np.inf], np.nan)

# Save
path = DATA_DIR / 'daily.parquet'
df.to_parquet(path, index=False)

print(f'\nDone! Saved {len(df):,} rows ({df["ts_code"].nunique()} stocks) to {path}')
print(f'Date range: {df["trade_date"].min()} -> {df["trade_date"].max()}')
