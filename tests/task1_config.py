import sys
sys.stdout.reconfigure(encoding="utf-8")

# 读取现有config.py
path = r"d:\claude\yinziwajue\config.py"
with open(path, "r", encoding="utf-8") as f:
    content = f.read()

# 检查是否已存在
if "BLACKLIST_KEYWORDS" in content:
    print("BLACKLIST_KEYWORDS already exists, skip")
else:
    # 在文件末尾追加
    append = '''
# ============================================================
# NEWS SENTIMENT - Blacklist keywords
# ============================================================
BLACKLIST_KEYWORDS = [
    "减持", "质押", "违规", "立案", "退市", "风险警示",
    "被ST", "暂停上市", "终止上市", "立案调查",
    "行政处罚", "公开谴责", "通报批评",
]
BLACKLIST_DAYS = 30

SENTIMENT_POSITIVE = [
    "预增", "增长", "净利润增长", "中标", "签约", "合作",
    "回购", "增持", "超预期", "分红", "送转",
]
SENTIMENT_NEGATIVE = [
    "预减", "亏损", "净利润下降", "减持", "质押", "处罚",
    "退市", "被ST", "立案", "违规",
]
'''
    with open(path, "a", encoding="utf-8") as f:
        f.write(append)
    print("BLACKLIST_KEYWORDS added to config.py")

# 验证
from config import BLACKLIST_KEYWORDS, BLACKLIST_DAYS, SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE
print(f"BLACKLIST_KEYWORDS: {len(BLACKLIST_KEYWORDS)} items")
print(f"BLACKLIST_DAYS: {BLACKLIST_DAYS}")
print(f"SENTIMENT_POSITIVE: {len(SENTIMENT_POSITIVE)} items")
print(f"SENTIMENT_NEGATIVE: {len(SENTIMENT_NEGATIVE)} items")
