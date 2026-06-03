import sys
sys.path.insert(0, r'D:\claude\yinziwajue')
import pandas as pd
import numpy as np
from datetime import datetime
from tdx_data import get_realtime_quotes
import socket
socket.setdefaulttimeout(10)

print("=" * 70)
print(f"  Official Data Scanner - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print("=" * 70)
print("Data Sources: Exchange Announcements + Financial Reports + Price/Volume")

# ============================================================
# 1. Get Official Announcements (上交所/深交所公告)
# ============================================================
print("\n[1] Fetching Official Announcements...")

notices = []
try:
    import akshare as ak
    
    # Get today's notices
    date_str = datetime.now().strftime("%Y%m%d")
    df_notice = ak.stock_notice_report(symbol="全部", date=date_str)
    
    if df_notice is not None and not df_notice.empty:
        for _, row in df_notice.head(50).iterrows():
            code = str(row.iloc[0]) if len(row) > 0 else ""
            title = str(row.iloc[1]) if len(row) > 1 else ""
            notice_type = str(row.iloc[2]) if len(row) > 2 else ""
            
            if code and title and title != "nan":
                notices.append({
                    "code": code.strip(),
                    "title": title.strip(),
                    "type": notice_type.strip() if notice_type != "nan" else "",
                })
        print(f"  Got {len(notices)} official announcements")
    else:
        print("  No announcements today")
except Exception as e:
    print(f"  Announcement fetch failed: {e}")

# Analyze announcements for positive/negative signals
positive_announcements = []
negative_announcements = []

POSITIVE_KEYWORDS = ["业绩预增", "净利润增长", "营收增长", "中标", "签约", "合作", 
                     "回购", "增持", "超预期", "分红", "派息", "利好"]
NEGATIVE_KEYWORDS = ["业绩预减", "净利润下降", "亏损", "减持", "质押", "处罚", 
                     "调查", "退市", "风险", "被ST", "立案"]

for notice in notices:
    text = notice["title"]
    pos = sum(1 for kw in POSITIVE_KEYWORDS if kw in text)
    neg = sum(1 for kw in NEGATIVE_KEYWORDS if kw in text)
    
    if pos > neg:
        positive_announcements.append(notice)
    elif neg > pos:
        negative_announcements.append(notice)

if positive_announcements:
    print(f"\n  [Positive Announcements]")
    for n in positive_announcements[:5]:
        print(f"    + {n['code']}: {n['title'][:40]}")

if negative_announcements:
    print(f"\n  [Negative Announcements]")
    for n in negative_announcements[:5]:
        print(f"    - {n['code']}: {n['title'][:40]}")

# ============================================================
# 2. Factor Analysis (价量数据)
# ============================================================
print("\n[2] Factor Analysis (Price/Volume)...")

cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
df = df.sort_values(["ts_code", "trade_date"])

BUY_FACTORS = {
    'overnight_ret': ('long', 1.0), 'rev_1': ('short', 1.0),
    'close_position': ('long', 0.8), 'intraday_mom': ('long', 0.8),
    'amihud_5': ('long', 0.5), 'volume_shock': ('short', 0.5),
    'volatility_60': ('short', 0.6), 'rev_3': ('short', 0.6),
}

SELL_FACTORS = ['rsi_overbought', 'bollinger_upper', 'volume_climax', 
                'smart_money_outflow', 'momentum_exhaustion', 'turnover_spike']

last_date = df['trade_date'].max()
latest = df[df['trade_date'] == last_date].copy()

# Compute scores
stats = {}
for name in BUY_FACTORS.keys():
    if name in df.columns:
        stats[name] = (df[name].mean(), df[name].std())

score = np.zeros(len(latest))
for name, (direction, weight) in BUY_FACTORS.items():
    if name in latest.columns:
        mean, std = stats.get(name, (0, 1))
        z = (latest[name].values - mean) / (std + 1e-10)
        if direction == "short":
            z = -z
        score += np.nan_to_num(z) * weight

latest = latest.copy()
latest["composite"] = score

# Sell signals
sell_count = np.zeros(len(latest))
for factor in SELL_FACTORS:
    if factor in latest.columns:
        sell_count += (latest[factor] > 0).astype(int)
latest["sell_signals"] = sell_count

# Get top candidates
ranked = latest.dropna(subset=["composite"]).sort_values("composite", ascending=False)
candidates = ranked[(ranked["sell_signals"] == 0)].head(50)  # Only 0 sell signals

print(f"  Found {len(candidates)} stocks with strong buy signals and no sell signals")

# ============================================================
# 3. Combine: Official + Factor
# ============================================================
print("\n[3] Combining Official + Factor Data...")

# Get stocks with positive announcements
positive_codes = set(n["code"][:6] for n in positive_announcements if len(n["code"]) >= 6)

# Check if any factor candidates have positive announcements
combined = []
for _, row in candidates.iterrows():
    code = str(row["ts_code"]).split(".")[0]
    
    # Boost score if has positive announcement
    announcement_boost = 2.0 if code in positive_codes else 0.0
    
    combined.append({
        "code": code,
        "factor_score": row["composite"],
        "sell_signals": row["sell_signals"],
        "announcement_boost": announcement_boost,
        "total_score": row["composite"] + announcement_boost,
    })

# Sort by total score
combined.sort(key=lambda x: x["total_score"], reverse=True)

# Get realtime prices for top 20
top_codes = [c["code"] for c in combined[:20]]
quotes = get_realtime_quotes(top_codes)

# Match prices
price_map = {q["code"]: q for q in quotes}

print(f"\n{'='*70}")
print(f"  TOP STOCKS (Official Data + Factor Score)")
print(f"{'='*70}")
print(f"\n{'Rank':<5} {'Code':<10} {'Price':>8} {'Change':>8} {'Factor':>8} {'Announce':>8}")
print("-" * 55)

rank = 0
for c in combined[:15]:
    if c["code"] in price_map:
        rank += 1
        q = price_map[c["code"]]
        sign = "+" if q["change"] >= 0 else ""
        ann = "+2.0" if c["announcement_boost"] > 0 else "0"
        print(f"{rank:<5} {c['code']:<10} {q['price']:>8.2f} {sign}{q['change']:>6.2f}% {c['factor_score']:>8.3f} {ann:>8}")

# ============================================================
# 4. Final Recommendation
# ============================================================
print(f"\n{'='*70}")
print(f"  RECOMMENDATION (Official Data Only)")
print(f"{'='*70}")

# Find stocks with both good factor and positive news
final_buy = []
for c in combined[:10]:
    if c["code"] in price_map:
        q = price_map[c["code"]]
        if q["change"] > -1:  # Not dropping much
            final_buy.append({
                "code": c["code"],
                "price": q["price"],
                "change": q["change"],
                "factor": c["factor_score"],
                "has_news": c["announcement_boost"] > 0,
            })

if final_buy:
    print(f"\n[BUY CANDIDATES]")
    for s in final_buy[:5]:
        news_tag = " [+News]" if s["has_news"] else ""
        print(f"  {s['code']}: {s['price']:.2f} ({s['change']:+.2f}%) Factor={s['factor']:.3f}{news_tag}")
else:
    print(f"\n[NO BUY SIGNALS] Market weak, wait for better entry")

print(f"\n[AVOID]")
for n in negative_announcements[:3]:
    print(f"  {n['code']}: {n['title'][:40]}")

print(f"\n[RISK MANAGEMENT]")
print(f"  - Stop loss: -5%")
print(f"  - Take profit: +15%")
print(f"  - T+1: Buy today, sell tomorrow")
print(f"  - Position: 5-10% per stock")
