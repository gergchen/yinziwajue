import sys
sys.stdout.reconfigure(encoding='utf-8')
import easytrader

user = easytrader.use("ths")
user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")

bal = user.balance
print(f"可用金额: {float(bal.get('可用金额',0)):,.2f}")
print(f"股票市值: {float(bal.get('股票市值',0)):,.2f}")
print(f"总资产: {float(bal.get('总资产',0)):,.2f}")

pos = user.position
active = [p for p in pos if int(p.get('股票余额',0)) > 0]
print(f"\n活跃持仓 ({len(active)}):")
for p in active:
    print(f"  {p.get('证券代码')} {p.get('证券名称')} {p.get('股票余额')}股 市值{p.get('市值')}")

if not active:
    print("  (无活跃持仓)")
    print("\n当日委托 (有买入/卖出记录的):")
    for p in pos:
        buy = int(p.get('当日买入',0))
        sell = int(p.get('当日卖出',0))
        if buy > 0 or sell > 0:
            print(f"  {p.get('证券代码')} {p.get('证券名称')} 买{buy} 卖{sell}")
