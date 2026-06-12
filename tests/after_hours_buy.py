import sys, time
sys.stdout.reconfigure(encoding='utf-8')
import easytrader
from pywinauto import timings

user = easytrader.use("ths")
user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")

# 设置弹窗处理策略: 自动确认
user.pop_dialog_handler = lambda *args: None

print("尝试买入 000725 100股 @ 7.00 ...")
try:
    result = user.buy("000725", price=7.00, amount=100)
    print(f"结果: {result}")
except Exception as e:
    print(f"异常: {e}")
    # 尝试用 cancel_order 方式
    print("\n尝试直接通过 trade 方法 ...")
    try:
        result = user.trade("000725", price=7.00, amount=100)
        print(f"trade结果: {result}")
    except Exception as e2:
        print(f"trade异常: {e2}")

time.sleep(3)
bal = user.balance
print(f"\n可用金额: {float(bal.get('可用金额',0)):,.2f}")
