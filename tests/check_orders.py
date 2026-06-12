import sys
sys.stdout.reconfigure(encoding='utf-8')
import easytrader

user = easytrader.use("ths")
user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")

print("今日委托:")
for e in user.today_entrusts:
    print(f"  {e}")
