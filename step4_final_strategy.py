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
print("  Final Optimized Strategy")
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

# Calculate scores
print("  Calculating scores...")
for name, (direction, weight) in config.items():
    if name in latest.columns:
        z = (latest[name] - latest[name].mean()) / (latest[name].std() + 1e-10)
        if direction == "short":
            z = -z
        latest[name + "_score"] = z.fillna(0) * weight

score_cols = [c for c in latest.columns if c.endswith("_score")]
latest["composite"] = latest[score_cols].sum(axis=1)

# Sell factor
SELL_CFG = {'rsi_overbought':0.0,'bollinger_upper':0.95,'volume_climax':0.5,'smart_money_outflow':5000,'momentum_exhaustion':0.01,'turnover_spike':1.0}
def calc_sell(row):
    s = 0
    for f, th in SELL_CFG.items():
        if f in row.index and pd.notna(row[f]) and row[f] > th:
            s += 1
    return s / 7.0
latest['sell_score'] = latest.apply(calc_sell, axis=1)

# Rank and filter
ranked = latest.dropna(subset=["composite"]).sort_values("composite", ascending=False)

candidates = []
checked = 0
for _, row in ranked.head(500).iterrows():
    code = str(row["ts_code"]).split(".")[0]
    
    # Exclude high sell score
    if row['sell_score'] > 0.5:
        continue
    
    # Get realtime price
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
    # Exclude ST
    if "ST" in name.upper():
        continue
    # Exclude limit up (can't buy)
    if change >= 9.5:
        continue
    # Exclude big drops (> 5%)
    if change <= -5:
        continue
    # Exclude big gains (> 5%, chasing risk)
    if change >= 5:
        continue
    
    candidates.append({
        "code": code,
        "name": name,
        "price": price,
        "change": change,
        "composite": round(float(row["composite"]), 4),
        "sell_score": round(float(row['sell_score']), 2),
    })
    
    checked += 1
    if checked >= 20:
        break

selected = candidates[:10]
per_stock = TOTAL_CAPITAL * 0.85 / len(selected)

print(f"\n{'='*70}")
print(f"  Optimized Strategy (Real-time Prices)")
print(f"  Capital: {TOTAL_CAPITAL:,.0f} RMB | Position: 85%")
print(f"  Price Source: Tencent Real-time")
print(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print(f"{'='*70}")

print(f"\n  {'Rank':<5} {'Code':<8} {'Name':<12} {'Price':<10} {'Change':<10} {'Score':<10} {'Sell':<8}")
print(f"  " + "-" * 65)

for i, s in enumerate(selected, 1):
    print(f"  {i:<5} {s['code']:<8} {s['name']:<12} {s['price']:<10.2f} {s['change']:>+8.2f}%  {s['composite']:<10} {s['sell_score']:<8}")

# Buy plan
total_cost = 0
print(f"\n  Buy Plan:")
print(f"  {'Rank':<5} {'Code':<8} {'Name':<12} {'Price':<10} {'Shares':<8} {'Amount':<12}")
print(f"  " + "-" * 60)

for i, s in enumerate(selected, 1):
    shares = int(per_stock / s['price'] / 100) * 100
    if shares <= 0:
        shares = 100
    cost = shares * s['price']
    total_cost += cost
    print(f"  {i:<5} {s['code']:<8} {s['name']:<12} {s['price']:<10.2f} {shares:<8} {cost:<12,.0f}")

print(f"\n  " + "-" * 60)
print(f"  Total Investment: {total_cost:,.0f} RMB")
print(f"  Remaining Cash: {TOTAL_CAPITAL - total_cost:,.0f} RMB")
print(f"  Position: {total_cost/TOTAL_CAPITAL*100:.1f}%")

# Save
strategy = {
    "date": "2026-06-03",
    "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "version": "optimized_v2",
    "factors_used": len(config),
    "filters": "No ST, No >5% change, Price 3-100",
    "capital": TOTAL_CAPITAL,
    "stocks": selected,
    "total_cost": total_cost,
    "remaining_cash": TOTAL_CAPITAL - total_cost,
}
with open(r"D:\claude\yinziwajue\strategy_optimized.json", "w", encoding="utf-8") as f:
    json.dump(strategy, f, ensure_ascii=False, indent=2)

print(f"\n  Strategy saved: D:\\claude\\yinziwajue\\strategy_optimized.json")
print(f"\n{'='*70}")
print(f"  Optimization Summary:")
print(f"  - Used {len(config)} effective factors (vs 8 old)")
print(f"  - Excluded ST stocks")
print(f"  - Excluded stocks with >5% daily change")
print(f"  - Weights based on IC (Information Coefficient)")
print(f"  - Real-time prices from Tencent API")
print(f"{'='*70}")
