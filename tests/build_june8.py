import sys, json
from datetime import datetime
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')

ACCOUNT_FILE = Path(r"d:\claude\yinziwajue\paper_account.json")
TRADE_LOG = Path(r"d:\claude\yinziwajue\reports\paper_trades.jsonl")

nc = json.load(open(r"d:\claude\yinziwajue\data\cache\stock_names.json", "r", encoding="utf-8"))

# 今天6/8的Top5信号
picks = [
    {"code": "300831", "close": 20.92, "score": 36.04, "reason": "评分最高(36.0), 液冷散热龙头"},
    {"code": "000608", "close": 6.00,  "score": 8.68,  "reason": "低价高评分, 阳光股份/地产转型"},
    {"code": "301528", "close": 92.15, "score": 8.41,  "reason": "评分第三, 创业板"},
    {"code": "603823", "close": 32.17, "score": 8.25,  "reason": "评分第四, 沪主板分散"},
    {"code": "603078", "close": 44.58, "score": 8.20,  "reason": "评分第五, 沪主板分散"},
]

# 补全名称
for p in picks:
    p["name"] = nc.get(p["code"], p["code"])

cash = 170000
budget = cash / len(picks)
positions = {}
trades = []

print("=" * 70)
print(f"  6/8 建仓  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print(f"  策略: 牛市满仓, 因子驱动Top5, 止损-5%/止盈+15%")
print(f"  总资金: {cash:,.0f}  |  每只: {budget:,.0f}")
print("=" * 70)

for s in picks:
    code = s["code"]
    price = s["close"]
    shares = int(budget / price / 100) * 100
    if shares < 100:
        shares = 100
    cost = shares * price
    cash -= cost
    
    positions[code] = {
        "qty": shares, "cost_price": price, "name": s["name"],
        "buy_date": "2026-06-08", "score": s["score"], "reason": s["reason"],
    }
    trades.append({
        "time": "2026-06-08 11:00", "action": "BUY",
        "code": code, "name": s["name"], "qty": shares,
        "price": price, "cost": cost, "score": s["score"], "reason": s["reason"],
    })
    
    print(f"\n  BUY {code} {s['name']}")
    print(f"    {shares}股 @ {price} = {cost:,.0f}")
    print(f"    评分: {s['score']}  |  {s['reason']}")

acct = {"cash": cash, "positions": positions, "trades": trades,
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

with open(ACCOUNT_FILE, 'w', encoding='utf-8') as f:
    json.dump(acct, f, ensure_ascii=False, indent=2)

TRADE_LOG.parent.mkdir(parents=True, exist_ok=True)
with open(TRADE_LOG, 'a', encoding='utf-8') as f:
    for t in trades:
        f.write(json.dumps(t, ensure_ascii=False) + '\n')

print(f"\n{'='*70}")
print(f"  建仓完成  |  持仓5只  |  剩余现金: {cash:,.0f}")
print(f"{'='*70}")
