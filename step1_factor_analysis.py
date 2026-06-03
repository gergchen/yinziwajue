import sys
sys.path.insert(0, r"D:\claude\yinziwajue")
import pandas as pd
import numpy as np
import json

print("=" * 70)
print("  Step 1: Factor Predictive Power Analysis")
print("=" * 70)

cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
df = df.sort_values(["ts_code", "trade_date"])
df["next_ret"] = df.groupby("ts_code")["close"].pct_change().shift(-1)

recent_dates = df["trade_date"].sort_values().unique()[-60:]
df_recent = df[df["trade_date"].isin(recent_dates)].copy()
print(f"\n  Data: {len(recent_dates)} days, {len(df_recent)} rows")

exclude = {"ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount", "returns", "next_ret", "regime"}
all_factors = [c for c in df.columns if c not in exclude]
print(f"  Factors: {len(all_factors)}")

results = []
for factor in all_factors:
    if factor not in df_recent.columns:
        continue
    valid = df_recent[[factor, "next_ret"]].dropna()
    if len(valid) < 100:
        continue
    ic = valid[factor].corr(valid["next_ret"])
    try:
        valid["quintile"] = pd.qcut(valid[factor], 5, labels=False, duplicates="drop")
        group_ret = valid.groupby("quintile")["next_ret"].mean()
        spread = float(group_ret.iloc[-1] - group_ret.iloc[0]) if len(group_ret) >= 5 else 0
    except:
        spread = 0
    results.append({"factor": factor, "ic": round(float(ic), 4), "spread": round(spread, 4), "abs_ic": round(abs(float(ic)), 4)})

results.sort(key=lambda x: -x["abs_ic"])

print(f"\n  Top 20 Predictive Factors:")
print(f"  {'Rank':<5} {'Factor':<25} {'IC':<10} {'Spread':<10} {'Rating':<10}")
print(f"  " + "-" * 60)
for i, r in enumerate(results[:20], 1):
    rating = "STRONG" if r["abs_ic"] > 0.05 else ("MEDIUM" if r["abs_ic"] > 0.03 else ("WEAK" if r["abs_ic"] > 0.01 else "USELESS"))
    print(f"  {i:<5} {r['factor']:<25} {r['ic']:<10} {r['spread']:<10} {rating:<10}")

weak = [r for r in results if r["abs_ic"] < 0.01]
print(f"\n  Useless factors (|IC|<0.01): {len(weak)}")

strong = len([r for r in results if r["abs_ic"] > 0.05])
medium = len([r for r in results if 0.03 < r["abs_ic"] <= 0.05])
weak_c = len([r for r in results if 0.01 < r["abs_ic"] <= 0.03])
invalid = len([r for r in results if r["abs_ic"] <= 0.01])
print(f"\n  Quality: STRONG={strong}, MEDIUM={medium}, WEAK={weak_c}, USELESS={invalid}")

with open(r"D:\claude\yinziwajue\factor_analysis.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print(f"\n  Saved: D:\\claude\\yinziwajue\\factor_analysis.json")
