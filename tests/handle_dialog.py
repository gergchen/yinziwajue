import sys, time
sys.stdout.reconfigure(encoding='utf-8')
import easytrader
from pywinauto import Application, findwindows

user = easytrader.use("ths")
user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")

print("买入 000725 100股 @ 7.00 ...")
result = user.buy("000725", price=7.00, amount=100)
print(f"buy返回: {result}")

# 等待弹窗出现
time.sleep(2)

# 查找并处理弹窗
print("\n查找弹窗 ...")
try:
    # 查找所有顶层窗口
    dialogs = findwindows.find_windows(class_name="#32770")  # 标准对话框类
    for hwnd in dialogs:
        app = Application().connect(handle=hwnd)
        dlg = app.window(handle=hwnd)
        title = dlg.window_text()
        print(f"  发现窗口: '{title}'")
        
        # 查找确认/OK按钮
        for btn_text in ["确定", "OK", "确认", "是(&Y)", "&Yes", "买入"]:
            try:
                btn = dlg.child_window(title=btn_text, control_type="Button")
                if btn.exists():
                    print(f"  点击: {btn_text}")
                    btn.click()
                    time.sleep(1)
                    break
            except:
                pass
except Exception as e:
    print(f"  弹窗处理: {e}")

time.sleep(3)
bal = user.balance
cash = float(bal.get('可用金额',0))
print(f"\n可用金额: {cash:,.2f}")
pos = [p for p in user.position if int(p.get('股票余额',0)) > 0]
print(f"活跃持仓: {len(pos)}")
for p in pos:
    print(f"  {p.get('证券代码')} {p.get('证券名称')} {p.get('股票余额')}股")
