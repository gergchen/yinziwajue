import sys
sys.stdout.reconfigure(encoding="utf-8")

# === factors/news_sentiment.py ===
news_sentiment = """# -*- coding: utf-8 -*-
\"\"\"News sentiment factor: blacklist filter + sentiment scoring\"\"\"
import pandas as pd
from datetime import datetime, timedelta
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import BLACKLIST_KEYWORDS, BLACKLIST_DAYS, SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE


class AnnouncementFilter:
    \"\"\"P0: Announcement blacklist filter\"\"\"

    def check_blacklist(self, code, announcements, today=None):
        if today is None:
            today = datetime.now()

        stock_ann = announcements[announcements["code"] == code]
        if stock_ann.empty:
            return {"is_blacklisted": False, "reason": ""}

        for _, row in stock_ann.iterrows():
            title = str(row["title"])
            ann_date = pd.to_datetime(row["date"])
            days_ago = (today - ann_date).days

            if days_ago > BLACKLIST_DAYS:
                continue

            for kw in BLACKLIST_KEYWORDS:
                if kw in title:
                    return {
                        "is_blacklisted": True,
                        "reason": f"{kw} announcement ({ann_date.date()}, {days_ago}d ago)",
                    }

        return {"is_blacklisted": False, "reason": ""}

    def filter_stocks(self, stock_codes, announcements, today=None):
        safe = []
        blacklisted = []
        for code in stock_codes:
            result = self.check_blacklist(code, announcements, today)
            if result["is_blacklisted"]:
                blacklisted.append((code, result["reason"]))
            else:
                safe.append(code)
        return safe, blacklisted


class NewsSentimentFactor:
    \"\"\"P1: News sentiment factor\"\"\"

    def compute(self, code, announcements, today=None):
        if today is None:
            today = datetime.now()

        stock_ann = announcements[announcements["code"] == code]
        if stock_ann.empty:
            return 0.0

        score = 0.0
        count = 0
        for _, row in stock_ann.iterrows():
            title = str(row["title"])
            ann_date = pd.to_datetime(row["date"])
            days_ago = (today - ann_date).days

            if days_ago > 30:
                continue

            pos = sum(1 for kw in SENTIMENT_POSITIVE if kw in title)
            neg = sum(1 for kw in SENTIMENT_NEGATIVE if kw in title)
            score += (pos - neg)
            count += 1

        if count == 0:
            return 0.0

        return max(-1.0, min(1.0, score / count))
"""

with open(r"d:\claude\yinziwajue\factors\news_sentiment.py", "w", encoding="utf-8") as f:
    f.write(news_sentiment)
print("Created factors/news_sentiment.py")

# === factors/block_trade.py ===
block_trade = """# -*- coding: utf-8 -*-
\"\"\"P2: Block trade signal factor\"\"\"
import pandas as pd


class BlockTradeFactor:
    \"\"\"Block trade signal factor\"\"\"

    def compute(self, code, block_trades):
        stock_trades = block_trades[block_trades["code"] == code]
        if stock_trades.empty:
            return 0.0

        signals = []
        for _, row in stock_trades.iterrows():
            premium = float(row.get("premium_pct", 0))
            if premium < -5:
                signals.append(-0.5)
            elif premium < -2:
                signals.append(-0.2)
            elif premium > 2:
                signals.append(0.5)
            else:
                signals.append(0.0)

        return max(-1.0, min(1.0, sum(signals) / len(signals)))
"""

with open(r"d:\claude\yinziwajue\factors\block_trade.py", "w", encoding="utf-8") as f:
    f.write(block_trade)
print("Created factors/block_trade.py")
