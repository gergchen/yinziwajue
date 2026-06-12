import sys, json, os
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd
from datetime import datetime

print("=" * 70)
print(f"  FULL SYSTEM VERIFICATION  |  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print("=" * 70)

errors = []

# === 1. Unit Tests ===
print("\n[1/8] Unit Tests (test_news_factors.py)")
import subprocess
r = subprocess.run(["python", "tests/test_news_factors.py"], capture_output=True, text=True, cwd=r"d:\claude\yinziwajue")
lines = r.stdout.strip().split("\n")
passed = sum(1 for l in lines if l.startswith("PASS"))
failed = sum(1 for l in lines if l.startswith("FAIL"))
total = passed + failed
print(f"  Result: {passed}/{total} passed")
if failed > 0:
    errors.append(f"Unit tests: {failed} failures")
    for l in lines:
        if l.startswith("FAIL"):
            print(f"  FAIL: {l}")

# === 2. Data Freshness ===
print("\n[2/8] Data Freshness")
raw = pd.read_parquet(r"d:\claude\yinziwajue\data\raw\daily.parquet")
print(f"  raw/daily.parquet: latest={raw['trade_date'].max().date()}, rows={len(raw):,}")

ann_file = r"d:\claude\yinziwajue\data\announcements.parquet"
if os.path.exists(ann_file):
    ann = pd.read_parquet(ann_file)
    print(f"  announcements.parquet: {len(ann):,} records, latest={ann['date'].max().date()}")
else:
    errors.append("announcements.parquet missing")
    print(f"  announcements.parquet: MISSING")

block_file = r"d:\claude\yinziwajue\data\block_trades.parquet"
if os.path.exists(block_file):
    block = pd.read_parquet(block_file)
    print(f"  block_trades.parquet: {len(block)} records")
else:
    errors.append("block_trades.parquet missing")
    print(f"  block_trades.parquet: MISSING")

# === 3. Factor Modules ===
print("\n[3/8] Factor Modules")
for mod in ["factors/news_sentiment.py", "factors/block_trade.py"]:
    path = os.path.join(r"d:\claude\yinziwajue", mod)
    if os.path.exists(path):
        size = os.path.getsize(path)
        print(f"  {mod}: {size} bytes")
    else:
        errors.append(f"{mod} missing")
        print(f"  {mod}: MISSING")

# === 4. Config Validation ===
print("\n[4/8] Config Validation")
from config import BLACKLIST_KEYWORDS, BLACKLIST_DAYS, SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE
print(f"  BLACKLIST_KEYWORDS: {BLACKLIST_KEYWORDS}")
print(f"  BLACKLIST_DAYS: {BLACKLIST_DAYS}")
print(f"  SENTIMENT_POSITIVE: {SENTIMENT_POSITIVE}")
print(f"  SENTIMENT_NEGATIVE: {SENTIMENT_NEGATIVE}")
if len(BLACKLIST_KEYWORDS) < 5:
    errors.append("BLACKLIST_KEYWORDS too few")

# === 5. Blacklist Real Test ===
print("\n[5/8] Blacklist Real Test (002749)")
from factors.news_sentiment import AnnouncementFilter
af = AnnouncementFilter()
result = af.check_blacklist("002749", ann)
print(f"  002749: {result}")
if not result["is_blacklisted"]:
    errors.append("002749 should be blacklisted but is not")
    print(f"  FAIL: 002749 should be blacklisted")
else:
    print(f"  PASS: correctly blacklisted")

# Test safe stock
result_safe = af.check_blacklist("600519", ann)
print(f"  600519 (Moutai): {result_safe}")

# === 6. Sentiment Real Test ===
print("\n[6/8] Sentiment Factor Real Test")
from factors.news_sentiment import NewsSentimentFactor
nsf = NewsSentimentFactor()

# Test with real data
test_codes = ["002749", "300831", "600519"]
for code in test_codes:
    score = nsf.compute(code, ann)
    print(f"  {code}: sentiment={score:.4f}")

# === 7. Block Trade Real Test ===
print("\n[7/8] Block Trade Factor Real Test")
from factors.block_trade import BlockTradeFactor
btf = BlockTradeFactor()

# Get stocks with block trades
if len(block) > 0:
    sample_codes = block["code"].unique()[:5]
    for code in sample_codes:
        sig = btf.compute(code, block)
        row = block[block["code"] == code].iloc[0]
        print(f"  {code}: signal={sig:.4f} (premium={row.get("premium_pct", 'N/A')})")

# === 8. Daily Review Test ===
print("\n[8/10] Daily Review Module")
import subprocess as sp
r_review = sp.run(["python", "tests/test_daily_review.py"], capture_output=True, encoding="utf-8", errors="replace", cwd=r"d:\claude\yinziwajue")
review_lines = r_review.stdout.strip().split("\n")
review_passed = sum(1 for l in review_lines if l.startswith("PASS"))
review_failed = sum(1 for l in review_lines if l.startswith("FAIL"))
review_total = review_passed + review_failed
print(f"  Result: {review_passed}/{review_total} passed")
if review_failed > 0:
    errors.append(f"Daily review tests: {review_failed} failures")

# === 9. Review Script Real Test ===
print("\n[9/10] Review Script Real Test")
r_run = sp.run(["python", "daily_review.py", "--json"], capture_output=True, encoding="utf-8", errors="replace", cwd=r"d:\claude\yinziwajue")
if r_run.returncode == 0:
    try:
        review_data = json.loads(r_run.stdout.split("\n")[-1]) if r_run.stdout and (r_run.stdout or "").strip() else {}
    except:
        review_data = {}
    if review_data.get("portfolio"):
        print(f"  Review generated: {review_data.get('date')}, assets={review_data['portfolio'].get('total_assets', 0):,.0f}")
    else:
        stdout_text = r_run.stdout or "no output"
        print(f"  Review output: {stdout_text[:200]}")
else:
    errors.append(f"Review script failed: {r_run.stderr[:200]}")
    print(f"  FAIL: {r_run.stderr[:200]}")

# === 10. Scheduled Tasks ===
print("\n[8/8] Scheduled Tasks")
for task in ["StockDataUpdate", "StockSignalMorning", "StockTradeMorning", "StockSignalAfternoon", "StockTradeAfternoon", "StockNewsUpdate", "StockDailyReview"]:
    r = subprocess.run(["schtasks", "/query", "/tn", task, "/fo", "LIST"], capture_output=True, text=True)
    if r.returncode == 0:
        status_line = [l for l in r.stdout.split("\n") if "Status" in l]
        status = status_line[0].split(":")[-1].strip() if status_line else "?"
        print(f"  {task}: {status}")
    else:
        errors.append(f"Task {task} not found")
        print(f"  {task}: NOT FOUND")

# === Summary ===
print("\n" + "=" * 70)
if errors:
    print(f"  VERIFICATION FAILED: {len(errors)} errors")
    for e in errors:
        print(f"  - {e}")
else:
    print(f"  VERIFICATION PASSED: 10/10 checks OK")
print("=" * 70)
