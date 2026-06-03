import sys
sys.path.insert(0, r"D:\claude\yinziwajue")
import pandas as pd
import numpy as np
import json
import requests

API = "http://localhost:8005"

print("=" * 70)
print("  Step 2: Factor Optimization")
print("=" * 70)

# Load factor analysis
with open(r"D:\claude\yinziwajue\factor_analysis.json", "r", encoding="utf-8") as f:
    analysis = json.load(f)

# Select effective factors (|IC| > 0.015)
effective = [r for r in analysis if r["abs_ic"] > 0.015 and r["factor"] != "next_return"]
print(f"\n  Effective factors (|IC|>0.015): {len(effective)}")

# Group by direction
positive_ic = [r for r in effective if r["ic"] > 0]
negative_ic = [r for r in effective if r["ic"] < 0]

print(f"  Positive IC (higher = better): {len(positive_ic)}")
print(f"  Negative IC (lower = better): {len(negative_ic)}")

print(f"\n  Optimized Factor Config:")
print(f"  {'Factor':<25} {'IC':<10} {'Direction':<10} {'Weight':<10}")
print(f"  " + "-" * 55)

# Build optimized config
new_config = {}
for r in effective:
    direction = "long" if r["ic"] > 0 else "short"
    weight = r["abs_ic"] * 20  # Scale weight by IC strength
    weight = min(weight, 2.0)  # Cap at 2.0
    weight = max(weight, 0.5)  # Floor at 0.5
    new_config[r["factor"]] = (direction, round(weight, 2))
    print(f"  {r['factor']:<25} {r['ic']:<10.4f} {direction:<10} {weight:<10.2f}")

print(f"\n  Total factors: {len(new_config)}")

# Save optimized config
config_save = {k: list(v) for k, v in new_config.items()}
with open(r"D:\claude\yinziwajue\optimized_factor_config.json", "w", encoding="utf-8") as f:
    json.dump(config_save, f, ensure_ascii=False, indent=2)

print(f"  Saved: D:\\claude\\yinziwajue\\optimized_factor_config.json")

# Backtest: compare old vs new config on recent 30 days
print(f"\n{'='*70}")
print(f"  Backtest: Old Config vs New Config (30 days)")
print(f"{'='*70}")

cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
df = df.sort_values(["ts_code", "trade_date"])
df["next_ret"] = df.groupby("ts_code")["close"].pct_change().shift(-1)

recent_dates = df["trade_date"].sort_values().unique()[-30:]
df_recent = df[df["trade_date"].isin(recent_dates)].copy()

# Old config
old_config = {
    'overnight_ret': ('long', 1.0), 'rev_1': ('short', 1.0),
    'close_position': ('long', 0.8), 'intraday_mom': ('long', 0.8),
    'amihud_5': ('long', 0.5), 'volume_shock': ('short', 0.5),
    'volatility_60': ('short', 0.6), 'rev_3': ('short', 0.6),
}

def calc_score(row, config):
    score = 0.0
    for name, (direction, weight) in config.items():
        if name in row.index and pd.notna(row[name]):
            z = (row[name] - df_recent[name].mean()) / (df_recent[name].std() + 1e-10)
            if direction == "short":
                z = -z
            score += z * weight
    return score

print(f"\n  Calculating scores...")
df_recent["old_score"] = df_recent.apply(lambda r: calc_score(r, old_config), axis=1)
df_recent["new_score"] = df_recent.apply(lambda r: calc_score(r, new_config), axis=1)

# Backtest each day
old_returns = []
new_returns = []

for date in recent_dates[-20:]:  # Use last 20 days
    day_data = df_recent[df_recent["trade_date"] == date].dropna(subset=["next_ret"])
    if len(day_data) < 100:
        continue
    
    # Top 10 by old score
    old_top10 = day_data.nlargest(10, "old_score")["next_ret"].mean()
    old_returns.append(old_top10)
    
    # Top 10 by new score
    new_top10 = day_data.nlargest(10, "new_score")["next_ret"].mean()
    new_returns.append(new_top10)

old_cumret = (1 + pd.Series(old_returns)).cumprod().iloc[-1] - 1
new_cumret = (1 + pd.Series(new_returns)).cumprod().iloc[-1] - 1

print(f"\n  Backtest Results (20 days, Top10 each day):")
print(f"  Old Config Return: {old_cumret*100:+.2f}%")
print(f"  New Config Return: {new_cumret*100:+.2f}%")
print(f"  Improvement: {(new_cumret - old_cumret)*100:+.2f}%")

# Also test with ST exclusion
print(f"\n  With ST exclusion:")
def is_st(name):
    return "ST" in str(name).upper() or "*ST" in str(name).upper()

# We don't have name in df, so use price < 3 as proxy for ST risk
old_returns_no_st = []
new_returns_no_st = []

for date in recent_dates[-20:]:
    day_data = df_recent[df_recent["trade_date"] == date].dropna(subset=["next_ret"])
    day_data = day_data[day_data["close"] >= 3]  # Exclude low-price ST-like stocks
    if len(day_data) < 100:
        continue
    
    old_top10 = day_data.nlargest(10, "old_score")["next_ret"].mean()
    old_returns_no_st.append(old_top10)
    
    new_top10 = day_data.nlargest(10, "new_score")["next_ret"].mean()
    new_returns_no_st.append(new_top10)

old_cumret_no_st = (1 + pd.Series(old_returns_no_st)).cumprod().iloc[-1] - 1
new_cumret_no_st = (1 + pd.Series(new_returns_no_st)).cumprod().iloc[-1] - 1

print(f"  Old Config Return (no ST): {old_cumret_no_st*100:+.2f}%")
print(f"  New Config Return (no ST): {new_cumret_no_st*100:+.2f}%")
print(f"  Improvement: {(new_cumret_no_st - old_cumret_no_st)*100:+.2f}%")

print(f"\n{'='*70}")
if new_cumret > old_cumret:
    print(f"  CONCLUSION: New config is BETTER by {(new_cumret - old_cumret)*100:+.2f}%")
    print(f"  Recommend: Use new factor config")
else:
    print(f"  CONCLUSION: Old config is still better, keep testing")
print(f"{'='*70}")
