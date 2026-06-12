import sys, time
sys.path.insert(0, r"d:\claude\yinziwajue")

print("Step 1: Load parquet ...")
t0 = time.time()
from data_pipeline import FactorDataSource
fds = FactorDataSource()
fds.load(window=120)
df = fds.df
print(f"  {time.time()-t0:.1f}s | {len(df):,} rows | {df['ts_code'].nunique()} stocks")

print("Step 2: Regime detector on 120 days ...")
t1 = time.time()
from regime.regime_detector import RegimeDetector
recent_dates = sorted(df["trade_date"].unique())[-120:]
df_recent = df[df["trade_date"].isin(recent_dates)].copy()
print(f"  Subset: {time.time()-t1:.1f}s | {len(df_recent):,} rows")
t2 = time.time()
df_recent = RegimeDetector().classify(df_recent)
print(f"  RegimeDetector: {time.time()-t2:.1f}s")

print("Step 3: Get latest day ...")
t3 = time.time()
last_date = df["trade_date"].max()
latest = df[df["trade_date"] == last_date].copy()
print(f"  {time.time()-t3:.1f}s | {len(latest)} stocks")

print(f"\nTotal: {time.time()-t0:.1f}s")
