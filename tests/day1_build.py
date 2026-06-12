import sys, json
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

ACCOUNT_FILE = Path(r"d:\claude\yinziwajue\paper_account.json")
TRADE_LOG = Path(r"d:\claude\yinziwajue\reports\paper_trades.jsonl")

# 重置账户
acct = {
    "cash": 170000,
    "positions": {},
    "trades": [],
    "updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
}

# 选股策略: 从Top20中选5只, 考虑:
# 1. 名称已解析(可确认不是ST/退市)
# 2. 价格适中(10-80元, 太贵买不够100股, 太便宜质量差)
# 3. 分散板块(不全选创业板)
# 4. 评分高

# Top20候选
candidates = [
    {"code": "300319", "name": "麦捷科技", "close": 22.64, "score": 20.74, "board": "创业板"},
    {"code": "301303", "name": "真兰仪表", "close": 17.50, "score": 15.24, "board": "创业板"},
    {"code": "600552", "name": "600552",  "close": 21.71, "score": 11.31, "board": "沪主板"},
    {"code": "603989", "name": "603989",  "close": 36.76, "score": 10.84, "board": "沪主板"},
    {"code": "300162", "name": "300162",  "close": 10.52, "score": 11.79, "board": "创业板"},
    {"code": "300334", "name": "300334",  "close": 9.01,  "score": 11.61, "board": "创业板"},
    {"code": "688559", "name": "688559",  "close": 70.84, "score": 10.84, "board": "科创板"},
    {"code": "603005", "name": "603005",  "close": 47.30, "score": 10.65, "board": "沪主板"},
]

# 选5只: 优先名称已解析 + 评分高 + 板块分散
selected = [
    {"code": "300319", "name": "麦捷科技", "close": 22.64, "score": 20.74, "reason": "评分最高, 磁性元器件龙头"},
    {"code": "301303", "name": "真兰仪表", "close": 17.50, "score": 15.24, "reason": "评分第二, 智能仪表"},
    {"code": "300162", "name": "300162",  "close": 10.52, "score": 11.79, "reason": "低价高评分, 性价比好"},
    {"code": "603989", "name": "603989",  "close": 36.76, "score": 10.84, "reason": "沪主板, 分散板块"},
    {"code": "603005", "name": "603005",  "close": 47.30, "score": 10.65, "reason": "沪主板, 晶圆制造"},
]

cash = 170000
budget = cash / len(selected)
positions = {}
trades = []

print("=" * 70)
print(f"  Day 1 建仓  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print(f"  策略: 牛市满仓, 因子驱动, 5只分散")
print(f"  总资金: {cash:,.0f}  |  每只: {budget:,.0f}")
print("=" * 70)

for s in selected:
    code = s["code"]
    price = s["close"]
    shares = int(budget / price / 100) * 100
    cost = shares * price
    cash -= cost
    
    positions[code] = {
        "qty": shares,
        "cost_price": price,
        "name": s["name"],
        "buy_date": "2026-06-05",
        "score": s["score"],
        "reason": s["reason"],
    }
    
    trade = {
        "time": "2026-06-05 14:40",
        "action": "BUY", "code": code, "name": s["name"],
        "qty": shares, "price": price, "cost": cost,
        "score": s["score"], "reason": s["reason"],
    }
    trades.append(trade)
    print(f"\n  BUY {code} {s['name']}")
    print(f"    {shares}股 @ {price} = {cost:,.0f}")
    print(f"    理由: {s['reason']}")

acct["cash"] = cash
acct["positions"] = positions
acct["trades"] = trades

with open(ACCOUNT_FILE, 'w', encoding='utf-8') as f:
    json.dump(acct, f, ensure_ascii=False, indent=2)

TRADE_LOG.parent.mkdir(parents=True, exist_ok=True)
with open(TRADE_LOG, 'a', encoding='utf-8') as f:
    for t in trades:
        f.write(json.dumps(t, ensure_ascii=False) + '\n')

print(f"\n{'='*70}")
print(f"  建仓完成")
print(f"  持仓: {len(positions)}只  |  剩余现金: {cash:,.0f}")
print(f"  每只票都有买入理由, 记录在 paper_account.json")
print(f"{'='*70}")
