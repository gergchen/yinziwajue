
from tdxrs import TdxHqClient
import pandas as pd
import time

client = TdxHqClient()
print('Connecting...')
client.connect_to_any()
print('Connected:', client.is_connected())

# Test 1: 平安银行 (000001)  最新 500 根日线
print('\n--- Test 1: 平安银行 000001 (SZ) Daily 500 bars ---')
try:
    start_time = time.time()
    df = client.get_security_bars_dataframe(4, 1, '000001', 0, 500)
    elapsed = time.time() - start_time
    print(f'Time: {elapsed:.2f}s, Rows: {len(df)}')
    if not df.empty:
        print(df.head(3))
        print('...')
        print(df.tail(3))
    else:
        print('Empty DataFrame!')
except Exception as e:
    print('Error:', e)

# Test 2: 贵州茅台 (600519)  最新 500 根日线
print('\n--- Test 2: 贵州茅台 600519 (SH) Daily 500 bars ---')
try:
    start_time = time.time()
    df = client.get_security_bars_dataframe(4, 0, '600519', 0, 500)
    elapsed = time.time() - start_time
    print(f'Time: {elapsed:.2f}s, Rows: {len(df)}')
    if not df.empty:
        print(df.head(3))
        print('...')
        print(df.tail(3))
    else:
        print('Empty DataFrame!')
except Exception as e:
    print('Error:', e)

# Test 3: Real-time quotes
print('\n--- Test 3: Real-time quotes ---')
try:
    quotes = client.get_security_quotes_dataframe([(1, '000001'), (0, '600519'), (1, '300750'), (1, '000858')])
    print(quotes[['code', 'name', 'price', 'last_close']])
except Exception as e:
    print('Error:', e)
