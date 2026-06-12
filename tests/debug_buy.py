import sys, time, json
sys.stdout.reconfigure(encoding='utf-8')
import easytrader

user = easytrader.use("ths")
user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")

# 1. 检查模拟盘当前状态
print("=" * 50)
print("1. 账户状态")
print("=" * 50)
bal = user.balance
for k,v in bal.items():
    print(f"  {k}: {v}")

# 2. 检查是否有未成交委托
print("\n" + "=" * 50)
print("2. 今日委托明细")
print("=" * 50)
try:
    entrusts = user.today_entrusts
    if entrusts:
        for e in entrusts:
            print(f"  {json.dumps(e, ensure_ascii=False)}")
    else:
        print("  (无)")
except Exception as ex:
    print(f"  查询失败: {ex}")

# 3. 检查今日成交
print("\n" + "=" * 50)
print("3. 今日成交")
print("=" * 50)
try:
    deals = user.today_trades
    if deals:
        for d in deals:
            print(f"  {json.dumps(d, ensure_ascii=False)}")
    else:
        print("  (无成交)")
except Exception as ex:
    print(f"  查询失败: {ex}")

# 4. 尝试用更高价格买入000725
print("\n" + "=" * 50)
print("4. 测试买入 (高价)")
print("=" * 50)
code = "000725"
# 用涨停价买入, 保证能成交
result = user.buy(code, price=7.40, amount=100)
print(f"  buy返回: {result}")
time.sleep(5)

# 再查
bal2 = user.balance
print(f"\n  可用金额变化: {float(bal.get('可用金额',0)):,.2f} -> {float(bal2.get('可用金额',0)):,.2f}")
pos2 = [p for p in user.position if int(p.get('股票余额',0)) > 0]
print(f"  活跃持仓: {len(pos2)}")
for p in pos2:
    print(f"    {p.get('证券代码')} {p.get('证券名称')} {p.get('股票余额')}股")
