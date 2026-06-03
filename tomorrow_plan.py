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

# 加载账户
with open(PROJECT_ROOT / "paper_account.json", encoding="utf-8") as f:
    account = json.load(f)

SELL_CFG = {'rsi_overbought':0.0,'bollinger_upper':0.95,'volume_climax':0.5,'smart_money_outflow':5000,'momentum_exhaustion':0.01,'turnover_spike':1.0}
T_CFG = {'intraday_range':0.03,'gap_reversal':0.3,'close_position_extreme':0.15,'volume_reversal':0.3}
FACTOR_CONFIG = {
    'overnight_ret': ('long', 1.0), 'rev_1': ('short', 1.0),
    'close_position': ('long', 0.8), 'intraday_mom': ('long', 0.8),
    'amihud_5': ('long', 0.5), 'volume_shock': ('short', 0.5),
    'volatility_60': ('short', 0.6), 'rev_3': ('short', 0.6),
}

# 计算卖出分数
def calc_sell(row):
    s = 0
    for f, th in SELL_CFG.items():
        if f in row.index and pd.notna(row[f]) and row[f] > th:
            s += 1
    return s / 7.0

# 计算做T分数
def calc_t(row):
    s = 0
    for f, th in T_CFG.items():
        if f in row.index and pd.notna(row[f]) and row[f] > th:
            s += 1
    return s / 4.0

# 计算综合选股分数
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
latest['sell_score'] = latest.apply(calc_sell, axis=1)
latest['t_score'] = latest.apply(calc_t, axis=1)
latest['composite'] = latest.apply(calc_composite, axis=1)

# Top10选股
ranked = latest.dropna(subset=["composite"]).sort_values("composite", ascending=False)
target = []
for _, row in ranked.head(200).iterrows():
    if len(target) >= 10:
        break
    code = str(row["ts_code"]).split(".")[0]
    price = row["close"]
    if price < 2 or price > 200:
        continue
    target.append({"code": code, "price": price, "score": round(float(row["composite"]), 4)})

print("=" * 70)
print(f"  明日操作计划 (2026-06-03)")
print(f"  基于 {last_date.strftime('%Y-%m-%d')} 收盘数据")
print("=" * 70)

print(f"\n  账户状态: 现金 {account['cash']:,.0f} | 持仓 {len(account['positions'])}只")

# 当前持仓分析
print(f"\n{'─'*70}")
print("  当前持仓分析")
print(f"{'─'*70}")
print(f"  {'代码':<8} {'名称':<10} {'股数':<8} {'成本':<10} {'卖出分':<8} {'T分':<8} {'建议'}")
print(f"  {'─'*65}")

sell_list = []
t_list = []
hold_list = []

for code, pos in account['positions'].items():
    row = latest[latest['ts_code'].str.startswith(code)]
    if row.empty:
        print(f"  {code:<8} {pos.get('name',''):<10} {pos['shares']:<8} {pos['avg_price']:<10.2f} {'N/A':<8} {'N/A':<8} 无数据")
        continue
    r = row.iloc[0]
    ss = calc_sell(r)
    ts = calc_t(r)
    name = pos.get('name', '')
    
    if ss > 0.5:
        action = "卖出一半"
        sell_list.append({"code": code, "name": name, "shares": int(pos['shares'] * 0.5 / 100) * 100, "score": ss})
    elif ts > 0.5:
        action = "做T高抛100股"
        t_list.append({"code": code, "name": name, "score": ts})
    else:
        action = "持有"
        hold_list.append(code)
    
    print(f"  {code:<8} {name:<10} {pos['shares']:<8} {pos['avg_price']:<10.2f} {ss:<8.2f} {ts:<8.2f} {action}")

# Top10新股
print(f"\n{'─'*70}")
print("  Top10选股 (综合因子)")
print(f"{'─'*70}")
print(f"  {'排名':<6} {'代码':<8} {'价格':<10} {'综合分':<10} {'在持仓中'}")
print(f"  {'─'*45}")

buy_list = []
for i, s in enumerate(target, 1):
    in_hold = "是" if s['code'] in account['positions'] else "否"
    if s['code'] not in account['positions']:
        buy_list.append(s)
    print(f"  {i:<6} {s['code']:<8} {s['price']:<10.2f} {s['score']:<10} {in_hold}")

# 生成操作清单
print(f"\n{'='*70}")
print(f"  明日操作清单 (按顺序执行)")
print(f"{'='*70}")

step = 1
total_sell = 0
total_buy = 0

# 卖出操作
if sell_list:
    print(f"\n  一、因子卖出 (开盘后执行)")
    for item in sell_list:
        print(f"    {step}. 卖出 {item['code']} {item['name']} {item['shares']}股")
        total_sell += item['shares']
        step += 1

# 做T操作
if t_list:
    print(f"\n  二、做T高抛 (盘中执行)")
    for item in t_list:
        print(f"    {step}. {item['code']} {item['name']} 高抛100股")
        step += 1

# 买入操作
if buy_list:
    available_cash = account['cash'] + total_sell * 20  # 估算卖出回款
    per_stock = available_cash * 0.7 / max(len(buy_list), 1)
    print(f"\n  三、买入新股 (卖出后执行)")
    for item in buy_list:
        shares = int(per_stock / item['price'] / 100) * 100
        if shares <= 0:
            continue
        cost = shares * item['price']
        print(f"    {step}. 买入 {item['code']} {shares}股 @ {item['price']:.2f} (约{cost:,.0f}元)")
        total_buy += cost
        step += 1

if step == 1:
    print("  无操作")

# 资金预估
print(f"\n{'─'*70}")
print(f"  资金预估")
print(f"{'─'*70}")
print(f"  当前现金:     {account['cash']:,.0f}")
print(f"  预计卖出回款: ~{total_sell * 20:,.0f} (估算)")
print(f"  预计买入支出: ~{total_buy:,.0f}")
print(f"  操作后现金:   ~{account['cash'] + total_sell * 20 - total_buy:,.0f}")

print(f"\n{'='*70}")
print(f"  注意: 明天15:05后系统会自动更新信号")
print(f"  如果信号变化，后天再调整")
print(f"{'='*70}")
