
import os
import sys
import shutil

# 1. Handle Token
token = os.getenv("TUSHARE_TOKEN")
if not token and len(sys.argv) > 1:
    token = sys.argv[1]

if not token:
    print("未检测到 Tushare Token。")
    print("将使用 AkShare 下载数据 (无需 Token，但速度较慢)...")
    
    # Update config to use akshare
    with open("config.py", "r", encoding="utf-8") as f:
        content = f.read()
    content = content.replace('DATA_SOURCE = "tushare"', 'DATA_SOURCE = "akshare"')
    with open("config.py", "w", encoding="utf-8") as f:
        f.write(content)
else:
    os.environ["TUSHARE_TOKEN"] = token
    print(f"Tushare Token 已检测到。")
    # Update config to use tushare
    with open("config.py", "r", encoding="utf-8") as f:
        content = f.read()
    if 'DATA_SOURCE = "akshare"' in content:
        content = content.replace('DATA_SOURCE = "akshare"', 'DATA_SOURCE = "tushare"')
        with open("config.py", "w", encoding="utf-8") as f:
            f.write(content)

# 2. Clean old mock data
data_path = "data/raw/daily.parquet"
if os.path.exists(data_path):
    print("清理旧的模拟数据...")
    os.remove(data_path)

# 3. Run Download
print("开始下载真实数据 (这可能需要几分钟到几十分钟)...")
from data.download import download_all

try:
    df = download_all()
    if not df.empty:
        print(f"\n下载完成！")
        print(f"总行数: {len(df):,}")
        print(f"股票数: {df['ts_code'].nunique()}")
        print(f"日期范围: {df['trade_date'].min()} -> {df['trade_date'].max()}")
        print(f"数据已保存至: {data_path}")
        print("\n你现在可以运行 python run_all.py 来进行真实数据回测了！")
    else:
        print("\n下载失败或无数据。请检查网络或 Token。")
except Exception as e:
    print(f"\n下载出错: {e}")
