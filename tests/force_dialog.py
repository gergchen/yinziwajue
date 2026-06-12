import sys, time
sys.stdout.reconfigure(encoding='utf-8')
import easytrader
from pywinauto import Application, Desktop

user = easytrader.use("ths")
user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")

print("买入 000725 100股 @ 7.00 ...")
result = user.buy("000725", price=7.00, amount=100)
print(f"buy返回: {result}")

time.sleep(3)

# 枚举所有可见窗口
print("\n所有顶层窗口:")
desktop = Desktop(backend="win32")
for w in desktop.windows():
    title = w.window_text()
    if title and len(title) > 1:
        print(f"  [{w.class_name()}] '{title}'")
        # 尝试在每个对话框中找按钮
        if "确认" in title or "交易" in title or "安全" in title or "提示" in title or "下单" in title:
            try:
                for btn in w.children(class_name="Button"):
                    print(f"    按钮: {btn.window_text()}")
            except:
                pass
