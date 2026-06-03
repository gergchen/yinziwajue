import os, sys, json
from datetime import datetime
from pathlib import Path
import pandas as pd, numpy as np

PROJECT_ROOT = Path(r"D:\claude\yinziwajue")
sys.path.insert(0, str(PROJECT_ROOT))

# 加载数据
cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
last_date = df["trade_date"].max()
latest = df[df["trade_date"] == last_date].copy()

TOTAL_CAPITAL = 170000

FACTOR_CONFIG = {
    'overnight_ret': ('long', 1.0), 'rev_1': ('short', 1.0),
    'close_position': ('long', 0.8), 'intraday_mom': ('long', 0.8),
    'amihud_5': ('long', 0.5), 'volume_shock': ('short', 0.5),
    'volatility_60': ('short', 0.6), 'rev_3': ('short', 0.6),
}

SELL_CFG = {'rsi_overbought':0.0,'bollinger_upper':0.95,'volume_climax':0.5,'smart_money_outflow':5000,'momentum_exhaustion':0.01,'turnover_spike':1.0}
T_CFG = {'intraday_range':0.03,'gap_reversal':0.3,'close_position_extreme':0.15,'volume_reversal':0.3}

def calc_sell(row):
    s = 0
    for f, th in SELL_CFG.items():
        if f in row.index and pd.notna(row[f]) and row[f] > th:
            s += 1
    return s / 7.0

def calc_t(row):
    s = 0
    for f, th in T_CFG.items():
        if f in row.index and pd.notna(row[f]) and row[f] > th:
            s += 1
    return s / 4.0

def calc_composite(row):
    score = 0.0
    for name, (direction, weight) in FACTOR_CONFIG.items():
        if name in row.index and pd.notna(row[name]):
            z = (row[name] - latest[name].mean()) / (latest[name].std() + 1e-10)
            if direction == "short":
                z = -z
            score += z * weight
    return score

# 全市场计算
latest['composite'] = latest.apply(calc_composite, axis=1)
latest['sell_score'] = latest.apply(calc_sell, axis=1)
latest['t_score'] = latest.apply(calc_t, axis=1)

# Top20候选
ranked = latest.dropna(subset=["composite"]).sort_values("composite", ascending=False)
candidates = []
for _, row in ranked.head(500).iterrows():
    code = str(row["ts_code"]).split(".")[0]
    price = row["close"]
    if price < 3 or price > 100:
        continue
    if row['sell_score'] > 0.5:
        continue
    candidates.append({
        "code": code,
        "price": price,
        "composite": round(float(row["composite"]), 4),
        "sell_score": round(float(row['sell_score']), 2),
        "t_score": round(float(row['t_score']), 2),
    })
    if len(candidates) >= 20:
        break

print("=" * 70)
print("  明日建仓策略 (2026-06-03)")
print(f"  总资金: {TOTAL_CAPITAL:,.0f}元")
print(f"  数据日期: {last_date.strftime('%Y-%m-%d')}")
print("=" * 70)

print(f"\n  Top20候选股:")
print(f"  {'排名':<5} {'代码':<8} {'价格':<10} {'综合分':<10} {'卖出分':<8} {'T分':<8}")
print(f"  {'─'*55}")
for i, c in enumerate(candidates, 1):
    print(f"  {i:<5} {c['code']:<8} {c['price']:<10.2f} {c['composite']:<10} {c['sell_score']:<8} {c['t_score']:<8}")

# 建仓策略: 选Top10, 均匀分配资金
selected = candidates[:10]
per_stock = TOTAL_CAPITAL * 0.9 / len(selected)

print(f"\n{'='*70}")
print(f"  建仓方案 (选Top10, 均匀分配)")
print(f"{'='*70}")
print(f"  每只分配: ~{per_stock:,.0f}元")
print(f"\n  {'序号':<5} {'代码':<8} {'价格':<10} {'买入股数':<10} {'金额':<12} {'综合分':<10}")
print(f"  {'─'*60}")

total_cost = 0
for i, s in enumerate(selected, 1):
    shares = int(per_stock / s['price'] / 100) * 100
    if shares <= 0:
        shares = 100
    cost = shares * s['price']
    total_cost += cost
    print(f"  {i:<5} {s['code']:<8} {s['price']:<10.2f} {shares:<10} {cost:<12,.0f} {s['composite']:<10}")

print(f"\n  {'─'*60}")
print(f"  总投入: {total_cost:,.0f}元")
print(f"  剩余现金: {TOTAL_CAPITAL - total_cost:,.0f}元")
print(f"  仓位: {total_cost/TOTAL_CAPITAL*100:.1f}%")

print(f"\n{'='*70}")
print(f"  明日操作步骤:")
print(f"{'='*70}")
print(f"  1. 9:30开盘后按上面清单依次买入")
print(f"  2. 每只股票分2-3笔买入 (避免追高)")
print(f"  3. 如果某只高开>3%, 等回调再买")
print(f"  4. 15:05后系统自动更新信号")
print(f"  5. 次日根据卖出/做T信号操作")
print(f"{'='*70}")
