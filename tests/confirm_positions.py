import sys
sys.stdout.reconfigure(encoding='utf-8')
import easytrader

user = easytrader.use("ths")
user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")

balance = user.balance
print(f"可用金额: {float(balance.get('可用金额',0)):,.2f}")
print(f"股票市值: {float(balance.get('股票市值',0)):,.2f}")
print(f"总资产: {float(balance.get('总资产',0)):,.2f}")

print("\n持仓:")
for p in user.position:
    code = p.get('证券代码','')
    name = p.get('证券名称','')
    qty = int(p.get('股票余额',0))
    if qty > 0:
        cost = p.get('成本价',0)
        price = p.get('市价',0)
        mkt = p.get('市值',0)
        print(f"  {code} {name:<8} {qty}股 成本{cost} 现价{price} 市值{mkt}")
