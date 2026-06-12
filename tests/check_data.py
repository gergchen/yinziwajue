import pandas as pd, sys
sys.path.insert(0, r"d:\claude\yinziwajue")

# Check raw data
df = pd.read_parquet(r"d:\claude\yinziwajue\data\raw\daily.parquet")
print(f"=== raw/daily.parquet (143 MB) ===")
print(f"Rows: {len(df):,}")
print(f"Stocks: {df['ts_code'].nunique()}")
print(f"Date range: {df['trade_date'].min()} -> {df['trade_date'].max()}")
print(f"Days: {df['trade_date'].nunique()}")
print(f"Cols: {list(df.columns)}")

print()

# Check cached data
try:
    df2 = pd.read_parquet(r"d:\claude\yinziwajue\data\cache\daily_full_factors.parquet")
    print(f"=== cache/daily_full_factors.parquet (1.5 GB) ===")
    print(f"Rows: {len(df2):,}")
    print(f"Stocks: {df2['ts_code'].nunique()}")
    print(f"Date range: {df2['trade_date'].min()} -> {df2['trade_date'].max()}")
    print(f"Days: {df2['trade_date'].nunique()}")
    print(f"Cols ({len(df2.columns)}): {list(df2.columns)[:15]}...")
except Exception as e:
    print(f"Cache file error: {e}")
