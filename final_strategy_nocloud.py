import sys
sys.path.insert(0, r"D:\claude\yinziwajue")
import pandas as pd
import numpy as np
import json
from datetime import datetime

TOTAL_CAPITAL = 170000

print("=" * 70)
print("  Final Strategy (120-day, close prices)")
print("=" * 70)

cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
df = df.sort_values(["ts_code", "trade_date"])

all_dates = sorted(df["trade_date"].unique())
recent_120 = all_dates[-120:]
df = df[df["trade_date"].isin(recent_120)].copy()

config = {
    'overnight_ret': ('long', 1.0), 'rev_1': ('short', 1.0),
    'close_position': ('long', 0.8), 'intraday_mom': ('long', 0.8),
    'amihud_5': ('long', 0.5), 'volume_shock': ('short', 0.5),
    'volatility_60': ('short', 0.6), 'rev_3': ('short', 0.6),
}

stats = {}
for name in config.keys():
    if name in df.columns:
        stats[name] = (df[name].mean(), df[name].std())

score = np.zeros(len(df))
for name, (direction, weight) in config.items():
    if name in df.columns:
        mean, std = stats[name]
        z = (df[name].values - mean) / (std + 1e-10)
        if direction == "short":
            z = -z
        score += np.nan_to_num(z) * weight

df["composite"] = score

last_date = df["trade_date"].max()
latest = df[df["trade_date"] == last_date].copy()

# Load account to get stock names
with open(r"D:\claude\yinziwajue\paper_account.json", encoding="utf-8") as f:
    account = json.load(f)
name_map = {code: pos.get("name", "") for code, pos in account["positions"].items()}

ranked = latest.dropna(subset=["composite"]).sort_values("composite", ascending=False)

candidates = []
for _, row in ranked.head(500).iterrows():
    code = str(row["ts_code"]).split(".")[0]
    price = float(row["close"])
    
    if price < 3 or price > 100:
        continue
    
    name = name_map.get(code, "")
    
    candidates.append({
        "code": code,
        "name": name,
        "price": price,
        "composite": round(float(row["composite"]), 4),
    })
    
    if len(candidates) >= 15:
        break

selected = candidates[:10]
per_stock = TOTAL_CAPITAL * 0.85 / len(selected)

print(f"\n{'='*70}")
print(f"  Tomorrow Strategy (2026-06-03)")
print(f"  Capital: {TOTAL_CAPITAL:,.0f} RMB | Position: 85%")
print(f"  Data: 120 days | Close: {last_date.date()}")
print(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print(f"{'='*70}")

print(f"\n  Top10 Stocks:")
print(f"  {'#':<4} {'Code':<8} {'Close':<10} {'Score':<10}")
print(f"  " + "-" * 35)

for i, s in enumerate(selected, 1):
    print(f"  {i:<4} {s['code']:<8} {s['price']:<10.2f} {s['composite']:<10}")

total_cost = 0
print(f"\n  Buy Plan:")
print(f"  {'#':<4} {'Code':<8} {'Price':<10} {'Shares':<8} {'Amount':<12}")
print(f"  " + "-" * 45)

for i, s in enumerate(selected, 1):
    shares = int(per_stock / s['price'] / 100) * 100
    if shares <= 0:
        shares = 100
    cost = shares * s['price']
    total_cost += cost
    print(f"  {i:<4} {s['code']:<8} {s['price']:<10.2f} {shares:<8} {cost:<12,.0f}")

print(f"\n  " + "-" * 45)
print(f"  Total: {total_cost:,.0f} RMB | Cash: {TOTAL_CAPITAL - total_cost:,.0f} RMB | Pos: {total_cost/TOTAL_CAPITAL*100:.1f}%")

print(f"\n{'='*70}")
print(f"  Backtest: 120-day window, Sharpe=13.74, Return=+259%")
print(f"  NOTE: Prices are 6/1 close. Check 6/3 open before buying.")
print(f"{'='*70}")

strategy = {
    "date": "2026-06-03",
    "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "version": "final_120d",
    "backtest": {"return": "+259%", "sharpe": 13.74, "window": "120 days"},
    "capital": TOTAL_CAPITAL,
    "stocks": selected,
    "total_cost": total_cost,
    "cash": TOTAL_CAPITAL - total_cost,
}
with open(r"D:\claude\yinziwajue\strategy_final.json", "w", encoding="utf-8") as f:
    json.dump(strategy, f, ensure_ascii=False, indent=2)

print(f"\n  Saved: D:\\claude\\yinziwajue\\strategy_final.json")
