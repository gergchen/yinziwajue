import sys
sys.stdout.reconfigure(encoding='utf-8')
import easytrader

print("连接同花顺 (32-bit Python) ...")
user = easytrader.use("ths")
user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")
print("[OK] 连接成功")

print("\n查询资金 ...")
balance = user.balance
for k, v in balance.items():
    if isinstance(v, (int, float)):
        print(f"  {k}: {v:,.2f}")
    else:
        print(f"  {k}: {v}")

print("\n查询持仓 ...")
positions = user.position
if positions:
    for p in positions:
        code = p.get('证券代码', '')
        name = p.get('证券名称', '')
        qty = p.get('股票余额', 0)
        cost = p.get('成本价', 0)
        price = p.get('市价', 0)
        mkt_val = p.get('市值', 0)
        pnl = p.get('盈亏', 0)
        print(f"  {code} {name} {qty}股 成本{cost} 现价{price} 市值{mkt_val} 盈亏{pnl}")
else:
    print("  (空仓)")
