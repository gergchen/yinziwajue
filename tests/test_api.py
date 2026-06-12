import sys
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding="utf-8")
import akshare as ak
from datetime import datetime, timedelta

# Test different API calls
date = "20260606"
print(f"Testing date: {date}")

try:
    df = ak.stock_notice_report(symbol="全部", date=date)
    print(f"symbol='全部': {len(df)} rows")
    if len(df) > 0:
        print(f"  Columns: {list(df.columns)}")
        print(df.head(2).to_string())
except Exception as e:
    print(f"symbol='全部': {e}")

try:
    df = ak.stock_notice_report(symbol="all", date=date)
    print(f"symbol='all': {len(df)} rows")
except Exception as e:
    print(f"symbol='all': {e}")
