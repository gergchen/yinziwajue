import sys, json
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding='utf-8')

# 1. 列出所有已注册因子
from factors.factory import list_factors, get_factor
all_factors = list_factors()
print(f"=== 已注册因子 ({len(all_factors)}个) ===")
for f in sorted(all_factors):
    factor = get_factor(f)
    desc = getattr(factor, 'description', '') or ''
    print(f"  {f}: {desc}")

# 2. 搜索是否有消息面/公告/减持相关因子
print("\n=== 消息面相关因子搜索 ===")
keywords = ["news", "announcement", "reduce", "减持", "公告", "sentiment", "消息", "insider", "内部"]
found = False
for f in sorted(all_factors):
    for kw in keywords:
        if kw.lower() in f.lower():
            print(f"  [FOUND] {f}")
            found = True
            break
if not found:
    print("  [未找到] 没有消息面/减持/公告相关因子")

# 3. 检查config中的BUY_FACTORS是否包含消息面
from config import BUY_FACTORS
print(f"\n=== BUY_FACTORS ({len(BUY_FACTORS)}个) ===")
for name, (direction, weight) in BUY_FACTORS.items():
    print(f"  {name}: {direction} x{weight}")

# 4. 检查是否有过滤规则
print("\n=== 过滤规则检查 ===")
from config import SELL_FACTORS
print(f"SELL_FACTORS: {list(SELL_FACTORS.keys())}")

# 5. 检查data目录是否有公告数据
import os
data_dir = r"d:\claude\yinziwajue\data"
for root, dirs, files in os.walk(data_dir):
    for f in files:
        if any(kw in f.lower() for kw in ["news", "announce", "公告", "减持", "sentiment"]):
            print(f"  [数据文件] {os.path.join(root, f)}")
