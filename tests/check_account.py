import sys, json
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding='utf-8')

import easytrader

print("连接同花顺下单程序 ...")
user = easytrader.use("ths")
user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")
print("[OK] 连接成功\n")

# 查资金
print("=" * 50)
print("  账户资金")
print("=" * 50)
balance = user.balance
for k, v in balance.items():
    if isinstance(v, (int, float)):
        print(f"  {k}: {v:,.2f}")
    else:
        print(f"  {k}: {v}")

# 查持仓
print("\n" + "=" * 50)
print("  当前持仓")
print("=" * 50)
try:
    positions = user.position
    if positions:
        total_market_value = 0
        for p in positions:
            code = p.get('证券代码', '')
            name = p.get('证券名称', '')
            qty = p.get('股票余额', 0)
            cost = p.get('成本价', 0)
            price = p.get('市价', 0)
            mkt_val = p.get('市值', 0)
            pnl = p.get('盈亏', 0)
            pnl_pct = p.get('盈亏比例(%)', 0)
            total_market_value += float(mkt_val) if mkt_val else 0
            print(f"  {code} {name:<8} {qty}股 成本{cost} 现价{price} 市值{mkt_val} 盈亏{pnl}({pnl_pct}%)")
        print(f"\n  持仓市值合计: {total_market_value:,.2f}")
    else:
        print("  (空仓)")
except Exception as e:
    print(f"  查询持仓失败: {e}")

# 查今日委托
print("\n" + "=" * 50)
print("  今日委托")
print("=" * 50)
try:
    entrusts = user.today_entrusts
    if entrusts:
        for e in entrusts:
            print(f"  {e}")
    else:
        print("  (无)")
except Exception as e:
    print(f"  查询失败: {e}")
