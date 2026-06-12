import sys, json
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd

print("=" * 60)
print("  VERIFICATION: News Sentiment Factor System")
print("=" * 60)

# 1. Test files
print("\n[1/7] Unit Tests")
import subprocess
result = subprocess.run(["python", "tests/test_news_factors.py"], 
                       capture_output=True, text=True, cwd=r"d:\claude\yinziwajue")
lines = result.stdout.strip().split("\n")
passed = sum(1 for l in lines if l.startswith("PASS"))
failed = sum(1 for l in lines if l.startswith("FAIL"))
print(f"  {passed}/{passed+failed} passed")
if failed > 0:
    for l in lines:
        if l.startswith("FAIL"):
            print(f"  {l}")

# 2. Data files
print("\n[2/7] Data Files")
import os
for f in ["data/announcements.parquet", "data/block_trades.parquet"]:
    path = os.path.join(r"d:\claude\yinziwajue", f)
    if os.path.exists(path):
        size = os.path.getsize(path)
        print(f"  {f}: {size:,} bytes")
    else:
        print(f"  {f}: MISSING")

# 3. Factor modules
print("\n[3/7] Factor Modules")
for f in ["factors/news_sentiment.py", "factors/block_trade.py"]:
    path = os.path.join(r"d:\claude\yinziwajue", f)
    if os.path.exists(path):
        print(f"  {f}: EXISTS")
    else:
        print(f"  {f}: MISSING")

# 4. Config
print("\n[4/7] Config")
from config import BLACKLIST_KEYWORDS, BLACKLIST_DAYS, SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE
print(f"  BLACKLIST_KEYWORDS: {len(BLACKLIST_KEYWORDS)}")
print(f"  BLACKLIST_DAYS: {BLACKLIST_DAYS}")
print(f"  SENTIMENT_POSITIVE: {len(SENTIMENT_POSITIVE)}")
print(f"  SENTIMENT_NEGATIVE: {len(SENTIMENT_NEGATIVE)}")

# 5. Blacklist test with real data
print("\n[5/7] Blacklist with Real Data")
ann_file = r"d:\claude\yinziwajue\data\announcements.parquet"
if os.path.exists(ann_file):
    ann = pd.read_parquet(ann_file)
    print(f"  Announcements loaded: {len(ann):,}")
    
    from factors.news_sentiment import AnnouncementFilter
    af = AnnouncementFilter()
    
    # Check 002749 specifically
    result = af.check_blacklist("002749", ann)
    print(f"  002749 blacklist check: {result}")
    
    # Count blacklisted stocks
    all_codes = ann["code"].unique()
    blacklisted_count = 0
    for code in all_codes[:100]:  # sample
        r = af.check_blacklist(code, ann)
        if r["is_blacklisted"]:
            blacklisted_count += 1
    print(f"  Blacklisted (sample 100): {blacklisted_count}")
else:
    print("  Announcements file missing")

# 6. Block trade test
print("\n[6/7] Block Trade Data")
block_file = r"d:\claude\yinziwajue\data\block_trades.parquet"
if os.path.exists(block_file):
    block = pd.read_parquet(block_file)
    print(f"  Block trades loaded: {len(block)}")
    print(f"  Columns: {list(block.columns)}")
else:
    print("  Block trades file missing")

# 7. Scheduled tasks
print("\n[7/7] Scheduled Tasks")
import subprocess
for task in ["StockNewsUpdate"]:
    result = subprocess.run(["schtasks", "/query", "/tn", task, "/fo", "LIST"],
                          capture_output=True, text=True)
    if result.returncode == 0:
        print(f"  {task}: REGISTERED")
    else:
        print(f"  {task}: NOT FOUND")

print("\n" + "=" * 60)
print("  VERIFICATION COMPLETE")
print("=" * 60)
