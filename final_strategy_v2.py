"""
final_strategy_v2.py - 最终建仓策略 (实时价格+因子+官方公告)
============================================================
修正: 使用实时价格替代历史收盘价
============================================================
"""
import sys, json, requests
sys.path.insert(0, r"D:\claude\yinziwajue")

import pandas as pd
import numpy as np
import akshare as ak
from datetime import datetime

API = "http://localhost:8005"
TOTAL_CAPITAL = 170000

print("=" * 70)
print("  最终建仓策略 (实时价格+因子+官方公告)")
print("=" * 70)

# 加载因子数据
cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
last_date = df["trade_date"].max()
latest = df[df["trade_date"] == last_date].copy()

# 因子配置
FACTOR_CONFIG = {
    'overnight_ret': ('long', 1.0), 'rev_1': ('short', 1.0),
    'close_position': ('long', 0.8), 'intraday_mom': ('long', 0.8),
    'amihud_5': ('long', 0.5), 'volume_shock': ('short', 0.5),
    'volatility_60': ('short', 0.6), 'rev_3': ('short', 0.6),
}
SELL_CFG = {'rsi_overbought':0.0,'bollinger_upper':0.95,'volume_climax':0.5,'smart_money_outflow':5000,'momentum_exhaustion':0.01,'turnover_spike':1.0}

def calc_composite(row):
    score = 0.0
    for name, (direction, weight) in FACTOR_CONFIG.items():
        if name in row.index and pd.notna(row[name]):
            z = (row[name] - latest[name].mean()) / (latest[name].std() + 1e-10)
            if direction == "short": z = -z
            score += z * weight
    return score

def calc_sell(row):
    s = 0
    for f, th in SELL_CFG.items():
        if f in row.index and pd.notna(row[f]) and row[f] > th: s += 1
    return s / 7.0

def get_realtime(code):
    try:
        r = requests.post(f"{API}/api/stock/realtime", json={"symbol": code}, timeout=10)
        d = r.json()
        return {
            "price": float(d.get("最新价", 0)),
            "name": d.get("名称", ""),
            "change": float(d.get("涨跌幅", 0)),
        }
    except:
        return None

print(f"\n  数据日期: {last_date.strftime('%Y-%m-%d')} (因子)")
print(f"  实时价格: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

# 计算因子分数
print("\n  计算因子分数...")
latest['composite'] = latest.apply(calc_composite, axis=1)
latest['sell_score'] = latest.apply(calc_sell, axis=1)

# 筛选Top50候选
print("  筛选候选股...")
ranked = latest.dropna(subset=["composite"]).sort_values("composite", ascending=False)

candidates = []
checked = 0
for _, row in ranked.head(500).iterrows():
    code = str(row["ts_code"]).split(".")[0]
    
    # 排除卖出信号强的
    if row['sell_score'] > 0.5:
        continue
    
    # 获取实时价格
    rt = get_realtime(code)
    if not rt or rt["price"] <= 0:
        continue
    
    price = rt["price"]
    name = rt["name"]
    change = rt["change"]
    
    # 价格筛选
    if price < 3 or price > 100:
        continue
    
    # 排除今天涨停的(买不进)
    if change >= 9.5:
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
    if checked >= 30:
        break

# 按因子分数排序
candidates.sort(key=lambda x: -x['composite'])
selected = candidates[:10]

# 输出结果
print(f"\n{'='*70}")
print(f"  明日建仓策略 (2026-06-03)")
print(f"  总资金: {TOTAL_CAPITAL:,.0f}元 | 仓位: 85%")
print(f"  价格来源: 实时行情 (腾讯)")
print(f"{'='*70}")

print(f"\n  Top10选股 (实时价格+因子)")
print(f"  {'─'*70}")
print(f"  {'序号':<5} {'代码':<8} {'名称':<10} {'实时价':<10} {'涨跌幅':<8} {'因子分':<8} {'卖出分':<8}")
print(f"  {'─'*70}")

for i, s in enumerate(selected, 1):
    print(f"  {i:<5} {s['code']:<8} {s['name']:<10} {s['price']:<10.2f} {s['change']:<+8.2f} {s['composite']:<8} {s['sell_score']:<8}")

# 生成操作清单
per_stock = TOTAL_CAPITAL * 0.85 / len(selected)
print(f"\n{'='*70}")
print(f"  明日操作清单 (实时价格)")
print(f"{'='*70}")

total_cost = 0
print(f"\n  买入计划:")
print(f"  {'序号':<5} {'代码':<8} {'名称':<10} {'实时价':<10} {'股数':<8} {'金额':<12}")
print(f"  {'─'*65}")

for i, s in enumerate(selected, 1):
    shares = int(per_stock / s['price'] / 100) * 100
    if shares <= 0: shares = 100
    cost = shares * s['price']
    total_cost += cost
    print(f"  {i:<5} {s['code']:<8} {s['name']:<10} {s['price']:<10.2f} {shares:<8} {cost:<12,.0f}")

print(f"\n  {'─'*65}")
print(f"  总投入: {total_cost:,.0f}元")
print(f"  剩余现金: {TOTAL_CAPITAL - total_cost:,.0f}元")
print(f"  仓位: {total_cost/TOTAL_CAPITAL*100:.1f}%")

# 验证价格准确性
print(f"\n{'='*70}")
print(f"  价格验证")
print(f"{'='*70}")
for s in selected:
    rt = get_realtime(s['code'])
    if rt:
        match = abs(rt['price'] - s['price']) < 0.01
        status = "OK" if match else "MISMATCH"
        print(f"  {s['code']} {s['name']}: 实时={rt['price']:.2f} 策略={s['price']:.2f} [{status}]")

print(f"\n{'='*70}")
print(f"  风险提示")
print(f"{'='*70}")
print(f"  1. 价格为当前实时价，明早开盘可能有变化")
print(f"  2. 因子基于历史数据，不代表未来收益")
print(f"  3. 建议分批买入，不要一次性满仓")
print(f"  4. 严格止损(-5%)，不要扛单")
print(f"  5. 每天15:05后系统自动更新信号")
print(f"{'='*70}")

# 保存策略
strategy = {
    "date": "2026-06-03",
    "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "price_source": "实时行情 (腾讯)",
    "capital": TOTAL_CAPITAL,
    "position_ratio": 0.85,
    "stocks": selected,
    "total_cost": total_cost,
    "remaining_cash": TOTAL_CAPITAL - total_cost,
}

with open(r"D:\claude\yinziwajue\strategy_20260603.json", "w", encoding="utf-8") as f:
    json.dump(strategy, f, ensure_ascii=False, indent=2)

print(f"\n  策略已保存: D:\\claude\\yinziwajue\\strategy_20260603.json")
