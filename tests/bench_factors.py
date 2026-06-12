import time, sys
sys.path.insert(0, r"d:\claude\yinziwajue")
from data.loader import load_data
from factors.factory import list_factors, get_factor
import numpy as np

# 1. Data load
t0 = time.time()
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
t1 = time.time()
print(f"Data load: {t1-t0:.1f}s | {len(df):,} rows | {df['ts_code'].nunique()} stocks | {df['trade_date'].nunique()} days")

# 2. Factor computation (full 35)
print(f"\nComputing {len(list_factors())} factors ...")
results = {}
t_total_start = time.time()
for name in list_factors():
    t_f = time.time()
    try:
        factor = get_factor(name)
        df[name] = factor.compute(df)
        elapsed = time.time() - t_f
        results[name] = round(elapsed, 2)
    except Exception as e:
        results[name] = f"ERROR: {e}"
t_total = time.time() - t_total_start

print(f"\nTotal factor time: {t_total:.1f}s")
print(f"\nPer-factor breakdown (top 10 slowest):")
sorted_r = sorted([(k,v) for k,v in results.items() if isinstance(v, float)], key=lambda x: -x[1])
for name, elapsed in sorted_r[:10]:
    print(f"  {name:<25} {elapsed:.2f}s")
print(f"\nFastest 5:")
for name, elapsed in sorted_r[-5:]:
    print(f"  {name:<25} {elapsed:.2f}s")
