
from tdxrs import TdxHqClient
import pandas as pd

client = TdxHqClient()
client.connect_to_any()

stocks = []

# Fetch SH stocks (Market 0)
print('Fetching SH stocks (batch 1)...')
batch = client.get_security_list(0, 0)
if batch:
    stocks.extend([x for x in batch if x['code'].startswith('6')])

# Fetch SZ stocks (Market 1)
print('Fetching SZ stocks (batch 1)...')
batch = client.get_security_list(1, 0)
if batch:
    stocks.extend([x for x in batch if x['code'].startswith('0') or x['code'].startswith('3')])

print(f'Total stocks found: {len(stocks)}')

# Test fetch for one stock
if stocks:
    s = stocks[0]
    mkt = 0 if s['code'].startswith('6') else 1
    print(f'\nFetching bars for {s["code"]} ({s["name"]})...')
    try:
        # start=0 means latest data? Or oldest?
        # TDX usually: start=0 is latest, count=10 means 10 bars ending at latest.
        df = client.get_security_bars_dataframe(4, mkt, s['code'], 0, 10)
        print(df)
    except Exception as e:
        print('Error:', e)
