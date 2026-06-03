import sys
sys.path.insert(0, r"D:\claude\yinziwajue")
import pandas as pd
import numpy as np
import json
import requests
from datetime import datetime

API = "http://localhost:8005"
TOTAL_CAPITAL = 170000

print("=" * 70)
print("  Optimized Strategy (Simplified)")
print("=" * 70)

# Load optimized config
with open(r"D:\claude\yinziwajue\optimized_factor_config.json", "r") as f:
    config_raw = json.load(f)
config = {k: tuple(v) for k, v in config_raw.items()}

print(f"\n  Using {len(config)} optimized factors")

# Load data
cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
last_date = df["trade_date"].max()
latest = df[df["trade_date"] == last_date].copy()

# Calculate composite score using vectorized operations
print("  Calculating scores...")
composite = pd.Series(0.0, index=latest.index)
for name, (direction, weight) in config.items():
    if name in latest.columns:
        z = (latest[name] - latest[name].mean()) / (latest[name].std() + 1e-10)
        if direction == "short":
            z = -z
        composite += z.fillna(0) * weight

latest["composite"] = composite

# Rank
ranked = latest.dropna(subset=["composite"]).sort_values("composite", ascending=False)

# Get realtime prices for top candidates
candidates = []
for _, row in ranked.head(100).iterrows():
    code = str(row["ts_code"]).split(".")[0]
    
    try:
        r = requests.post(f"{API}/api/stock/realtime", json={"symbol": code}, timeout=5)
        d = r.json()
        price = float(d.get("\u6700\u65b0\u4ef7", 0))
        name = d.get("\u540d\u79f0", "")
        change = float(d.get("\u6da8\u8dcc\u5e45", 0))
    except:
        continue
    
    # Filters
    if price < 3 or price > 100:
        continue
    if price <= 0:
        continue
    if "ST" in name.upper():
        continue
    if change >= 9.5 or change <= -5:
        continue
    if change >= 5:
        continue
    
    candidates.append({
        "code": code,
        "name": name,
        "price": price,
        "change": change,
        "composite": round(float(row["composite"]), 4),
    })
    
    if len(candidates) >= 15:
        break

selected = candidates[:10]
per_stock = TOTAL_CAPITAL * 0.85 / len(selected)

print(f"\n{'='*70}")
print(f"  Tomorrow Strategy (2026-06-03)")
print(f"  Capital: {TOTAL_CAPITAL:,.0f} RMB | Position: 85%")
print(f"  Filters: No ST, No >5% change, Price 3-100")
print(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print(f"{'='*70}")

print(f"\n  {'#':<4} {'Code':<8} {'Name':<12} {'Price':<10} {'Change':<10} {'Score':<10}")
print(f"  " + "-" * 55)

for i, s in enumerate(selected, 1):
    print(f"  {i:<4} {s['code']:<8} {s['name']:<12} {s['price']:<10.2f} {s['change']:>+8.2f}%  {s['composite']:<10}")

total_cost = 0
print(f"\n  Buy Plan:")
print(f"  {'#':<4} {'Code':<8} {'Name':<12} {'Price':<10} {'Shares':<8} {'Amount':<12}")
print(f"  " + "-" * 55)

for i, s in enumerate(selected, 1):
    shares = int(per_stock / s['price'] / 100) * 100
    if shares <= 0:
        shares = 100
    cost = shares * s['price']
    total_cost += cost
    print(f"  {i:<4} {s['code']:<8} {s['name']:<12} {s['price']:<10.2f} {shares:<8} {cost:<12,.0f}")

print(f"\n  " + "-" * 55)
print(f"  Total: {total_cost:,.0f} RMB | Cash: {TOTAL_CAPITAL - total_cost:,.0f} RMB | Pos: {total_cost/TOTAL_CAPITAL*100:.1f}%")

# Save
strategy = {
    "date": "2026-06-03",
    "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "version": "optimized_v2",
    "factors": len(config),
    "filters": "No ST, No >5% change, Price 3-100",
    "capital": TOTAL_CAPITAL,
    "stocks": selected,
    "total_cost": total_cost,
    "cash": TOTAL_CAPITAL - total_cost,
}
with open(r"D:\claude\yinziwajue\strategy_optimized.json", "w", encoding="utf-8") as f:
    json.dump(strategy, f, ensure_ascii=False, indent=2)

print(f"\n  Saved: D:\\claude\\yinziwajue\\strategy_optimized.json")
