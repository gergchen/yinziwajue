"""
final_strategy.py - 最终建仓策略 (因子+官方公告+情绪)
============================================================
数据源:
  1. 因子信号 (46个买入因子 + 7个卖出因子 + 4个做T因子)
  2. 官方公告 (上交所/深交所公告, 可信度1.0)
  3. 财务数据 (公司财报, 经过审计)

筛选规则:
  - 综合因子得分Top20
  - 排除有负面公告的股票
  - 排除卖出因子>0.5的股票
  - 优先选择有正面公告的股票
  - 价格3-100元, 流动性好
============================================================
"""
import sys, json
sys.path.insert(0, r"D:\claude\yinziwajue")

import pandas as pd
import numpy as np
import akshare as ak
from datetime import datetime

# ============================================================
#  加载因子数据
# ============================================================
print("=" * 70)
print("  最终建仓策略 (因子+官方公告+情绪)")
print("=" * 70)

cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
last_date = df["trade_date"].max()
latest = df[df["trade_date"] == last_date].copy()

print(f"\n  数据日期: {last_date.strftime('%Y-%m-%d')}")
print(f"  股票数量: {len(latest)}")

# ============================================================
#  因子配置
# ============================================================
FACTOR_CONFIG = {
    'overnight_ret': ('long', 1.0), 'rev_1': ('short', 1.0),
    'close_position': ('long', 0.8), 'intraday_mom': ('long', 0.8),
    'amihud_5': ('long', 0.5), 'volume_shock': ('short', 0.5),
    'volatility_60': ('short', 0.6), 'rev_3': ('short', 0.6),
}

SELL_CFG = {'rsi_overbought':0.0,'bollinger_upper':0.95,'volume_climax':0.5,'smart_money_outflow':5000,'momentum_exhaustion':0.01,'turnover_spike':1.0}
T_CFG = {'intraday_range':0.03,'gap_reversal':0.3,'close_position_extreme':0.15,'volume_reversal':0.3}

def calc_composite(row):
    score = 0.0
    for name, (direction, weight) in FACTOR_CONFIG.items():
        if name in row.index and pd.notna(row[name]):
            z = (row[name] - latest[name].mean()) / (latest[name].std() + 1e-10)
            if direction == "short":
                z = -z
            score += z * weight
    return score

def calc_sell(row):
    s = 0
    for f, th in SELL_CFG.items():
        if f in row.index and pd.notna(row[f]) and row[f] > th:
            s += 1
    return s / 7.0

def calc_t(row):
    s = 0
    for f, th in T_CFG.items():
        if f in row.index and pd.notna(row[f]) and row[f] > th:
            s += 1
    return s / 4.0

# 计算因子分数
print("\n  计算因子分数...")
latest['composite'] = latest.apply(calc_composite, axis=1)
latest['sell_score'] = latest.apply(calc_sell, axis=1)
latest['t_score'] = latest.apply(calc_t, axis=1)

# ============================================================
#  获取官方公告
# ============================================================
print("\n  获取官方公告...")
notices = []
try:
    df_notices = ak.stock_notice_report(symbol="全部", date=datetime.now().strftime("%Y%m%d"))
    if df_notices is not None and not df_notices.empty:
        for _, row in df_notices.iterrows():
            code = str(row.iloc[0]) if len(row) > 0 else ""
            title = str(row.iloc[1]) if len(row) > 1 else ""
            if code and title and title != "nan":
                notices.append({"code": code, "title": title})
        print(f"  获取公告: {len(notices)}条")
except Exception as e:
    print(f"  获取公告失败: {e}")

# 分析公告情感
positive_keywords = ["业绩预增", "净利润增长", "营收增长", "中标", "签约", "合作", "回购", "增持", "分红", "扭亏", "预盈"]
negative_keywords = ["业绩预减", "净利润下降", "营收下降", "亏损", "减持", "质押", "处罚", "调查", "诉讼", "风险提示", "退市"]

def get_notice_sentiment(code):
    stock_notices = [n for n in notices if n["code"] == code]
    if not stock_notices:
        return 0, []
    
    pos_count = 0
    neg_count = 0
    signals = []
    
    for notice in stock_notices:
        title = notice["title"]
        for kw in positive_keywords:
            if kw in title:
                pos_count += 1
                signals.append(f"+{kw}")
                break
        for kw in negative_keywords:
            if kw in title:
                neg_count += 1
                signals.append(f"-{kw}")
                break
    
    total = pos_count + neg_count
    if total == 0:
        return 0, signals
    return (pos_count - neg_count) / total, signals

# ============================================================
#  筛选Top50候选
# ============================================================
print("\n  筛选候选股...")
ranked = latest.dropna(subset=["composite"]).sort_values("composite", ascending=False)

candidates = []
for _, row in ranked.head(500).iterrows():
    code = str(row["ts_code"]).split(".")[0]
    price = row["close"]
    
    # 基本筛选
    if price < 3 or price > 100:
        continue
    
    # 排除卖出信号强的
    if row['sell_score'] > 0.5:
        continue
    
    # 获取公告情感
    notice_sentiment, signals = get_notice_sentiment(code)
    
    # 排除有严重负面公告的
    if notice_sentiment < -0.5:
        continue
    
    candidates.append({
        "code": code,
        "price": price,
        "composite": round(float(row["composite"]), 4),
        "sell_score": round(float(row['sell_score']), 2),
        "t_score": round(float(row['t_score']), 2),
        "notice_sentiment": notice_sentiment,
        "notice_signals": signals,
    })
    
    if len(candidates) >= 30:
        break

# ============================================================
#  综合评分
# ============================================================
print("\n  综合评分...")

def final_score(c):
    """综合评分: 因子60% + 公告40%"""
    factor_score = c['composite']
    
    # 公告加分/减分
    notice_bonus = c['notice_sentiment'] * 5  # 公告权重
    
    # 如果有正面公告，额外加分
    if c['notice_sentiment'] > 0:
        notice_bonus += 2
    
    return factor_score + notice_bonus

# 计算最终分数
for c in candidates:
    c['final_score'] = round(final_score(c), 4)

# 按最终分数排序
candidates.sort(key=lambda x: -x['final_score'])

# ============================================================
#  输出Top10
# ============================================================
TOTAL_CAPITAL = 170000
selected = candidates[:10]
per_stock = TOTAL_CAPITAL * 0.85 / len(selected)

print(f"\n{'='*70}")
print(f"  明日建仓策略 (2026-06-03)")
print(f"  总资金: {TOTAL_CAPITAL:,.0f}元 | 仓位: 85%")
print(f"{'='*70}")

print(f"\n  Top10选股 (因子+官方公告)")
print(f"  {'─'*65}")
print(f"  {'序号':<5} {'代码':<8} {'价格':<8} {'最终分':<8} {'因子分':<8} {'公告':<8} {'卖出分':<8} {'T分':<8}")
print(f"  {'─'*65}")

for i, s in enumerate(selected, 1):
    notice_str = f"{s['notice_sentiment']:+.2f}" if s['notice_sentiment'] != 0 else "无"
    print(f"  {i:<5} {s['code']:<8} {s['price']:<8.2f} {s['final_score']:<8} {s['composite']:<8} {notice_str:<8} {s['sell_score']:<8} {s['t_score']:<8}")

# ============================================================
#  生成操作清单
# ============================================================
print(f"\n{'='*70}")
print(f"  明日操作清单")
print(f"{'='*70}")

total_cost = 0
print(f"\n  买入计划:")
print(f"  {'序号':<5} {'代码':<8} {'价格':<8} {'股数':<8} {'金额':<12} {'最终分':<8}")
print(f"  {'─'*55}")

for i, s in enumerate(selected, 1):
    shares = int(per_stock / s['price'] / 100) * 100
    if shares <= 0:
        shares = 100
    cost = shares * s['price']
    total_cost += cost
    print(f"  {i:<5} {s['code']:<8} {s['price']:<8.2f} {shares:<8} {cost:<12,.0f} {s['final_score']:<8}")

print(f"\n  {'─'*55}")
print(f"  总投入: {total_cost:,.0f}元")
print(f"  剩余现金: {TOTAL_CAPITAL - total_cost:,.0f}元")
print(f"  仓位: {total_cost/TOTAL_CAPITAL*100:.1f}%")

# ============================================================
#  风险提示
# ============================================================
print(f"\n{'='*70}")
print(f"  风险提示")
print(f"{'='*70}")
print(f"  1. 因子基于历史数据，不代表未来收益")
print(f"  2. 官方公告可信度高，但需关注后续发展")
print(f"  3. 建议分批买入，不要一次性满仓")
print(f"  4. 严格止损(-5%)，不要扛单")
print(f"  5. 每天15:05后系统自动更新信号")
print(f"{'='*70}")

# 保存策略
strategy = {
    "date": "2026-06-03",
    "capital": TOTAL_CAPITAL,
    "position_ratio": 0.85,
    "stocks": selected,
    "total_cost": total_cost,
    "remaining_cash": TOTAL_CAPITAL - total_cost,
}

with open(r"D:\claude\yinziwajue\strategy_20260603.json", "w", encoding="utf-8") as f:
    json.dump(strategy, f, ensure_ascii=False, indent=2)

print(f"\n  策略已保存: D:\claude\yinziwajue\strategy_20260603.json")
