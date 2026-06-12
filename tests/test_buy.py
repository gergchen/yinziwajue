import sys, time
sys.stdout.reconfigure(encoding='utf-8')
import easytrader

user = easytrader.use("ths")
user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")

# 获取000725当前行情 (京东方A, 便宜好测试)
# 先查账户确认有钱
bal = user.balance
cash = float(bal.get('可用金额',0))
print(f"可用资金: {cash:,.2f}")

# 用略高于市价的价格买100股000725
code = "000725"
price = 6.75  # 略高于信号中的6.70
shares = 100

print(f"\n尝试买入: {code} {shares}股 @ {price} = {shares*price}元")
try:
    result = user.buy(code, price=price, amount=shares)
    print(f"返回结果: {result}")
except Exception as e:
    print(f"异常: {e}")

time.sleep(3)

# 检查结果
pos = user.position
active = [p for p in pos if int(p.get('股票余额',0)) > 0]
print(f"\n活跃持仓: {len(active)}")
for p in active:
    print(f"  {p.get('证券代码')} {p.get('证券名称')} {p.get('股票余额')}股")

bal2 = user.balance
cash2 = float(bal2.get('可用金额',0))
print(f"\n可用资金: {cash2:,.2f} (变化: {cash-cash2:,.2f})")
