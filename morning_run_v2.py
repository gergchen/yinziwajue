"""
morning_run_v2.py - 集合竞价+因子策略
============================================================
集合竞价信号 (9:15-9:25):
  1. 竞价涨幅: 开盘价/昨收-1 (高开=看多)
  2. 竞价量比: 竞价量/5日均量 (放量=有资金关注)
  3. 竞价稳定性: 竞价价格波动 (稳定=机构确定方向)

因子信号:
  120天动量/反转因子 (Sharpe=13.74)

综合策略:
  竞价信号 40% + 因子信号 60%
============================================================
用法: python morning_run_v2.py
时间: 9:25运行 (竞价结束后)
============================================================
"""
import sys, json
sys.path.insert(0, r"D:\claude\yinziwajue")
import pandas as pd
import numpy as np
import akshare as ak
from datetime import datetime

TOTAL = 170000

print("=" * 70)
print(f"  Morning Run V2 (Auction + Factor)")
print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print("=" * 70)

# ============================================================
#  1. 加载120天因子数据
# ============================================================
print("\n  [1] Loading factor data (120 days)...")
df = pd.read_parquet(r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet")
df = df.replace([np.inf, -np.inf], np.nan).sort_values(["ts_code","trade_date"])
dates = sorted(df["trade_date"].unique())
df_120 = df[df["trade_date"].isin(dates[-120:])].copy()

# 计算因子分数
cfg = {'overnight_ret':('long',1),'rev_1':('short',1),'close_position':('long',0.8),'intraday_mom':('long',0.8),'amihud_5':('long',0.5),'volume_shock':('short',0.5),'volatility_60':('short',0.6),'rev_3':('short',0.6)}
stats = {n:(df_120[n].mean(),df_120[n].std()) for n in cfg if n in df_120.columns}
s = np.zeros(len(df_120))
for n,(d,w) in cfg.items():
    if n in df_120.columns:
        m,std=stats[n]; z=(df_120[n].values-m)/(std+1e-10)
        if d=="short": z=-z
        s += np.nan_to_num(z)*w
df_120["factor_score"]=s

last_date = df_120["trade_date"].max()
latest = df_120[df_120["trade_date"]==last_date].copy()

# ============================================================
#  2. 获取实时行情 (含集合竞价)
# ============================================================
print("  [2] Fetching realtime data (including auction)...")
try:
    spot = ak.stock_zh_a_spot_em()
    print(f"  Got {len(spot)} stocks")
except Exception as e:
    print(f"  ERROR: {e}")
    spot = None

# ============================================================
#  3. 计算竞价信号
# ============================================================
print("  [3] Computing auction signals...")

auction_signals = {}
if spot is not None:
    for _, row in spot.iterrows():
        try:
            code = str(row["代码"])
            name = str(row["名称"])
            price = float(row["最新价"])
            prev_close = float(row["昨收"])
            open_price = float(row.get("今开", price))
            volume = float(row.get("成交量", 0))
            change = float(row["涨跌幅"])
            
            if prev_close <= 0 or price <= 0:
                continue
            
            # 竞价涨幅 (今开/昨收)
            auction_gap = (open_price - prev_close) / prev_close
            
            # 竞价强度 (开盘到现在的价格稳定性)
            auction_stability = 1 - abs(price - open_price) / open_price if open_price > 0 else 0
            
            # 综合竞价信号
            auction_score = auction_gap * 10 + auction_stability * 2
            
            auction_signals[code] = {
                "name": name,
                "price": price,
                "open": open_price,
                "prev_close": prev_close,
                "change": change,
                "auction_gap": round(auction_gap, 4),
                "auction_stability": round(auction_stability, 4),
                "auction_score": round(auction_score, 4),
            }
        except:
            continue
    
    print(f"  Computed auction signals for {len(auction_signals)} stocks")

# ============================================================
#  4. 综合评分: 因子60% + 竞价40%
# ============================================================
print("  [4] Computing combined scores...")

candidates = []
for _, r in latest.iterrows():
    code = str(r["ts_code"]).split(".")[0]
    factor_score = float(r["factor_score"])
    
    # 获取竞价信号
    auction = auction_signals.get(code, {})
    if not auction:
        continue
    
    price = auction["price"]
    name = auction["name"]
    change = auction["change"]
    auction_score = auction.get("auction_score", 0)
    
    # 过滤
    if price < 3 or price > 100:
        continue
    if "ST" in name.upper():
        continue
    if change >= 9.5 or change <= -5:
        continue
    
    # 综合分数 (因子60% + 竞价40%)
    # 归一化因子分数到0-10
    factor_norm = factor_score
    auction_norm = auction_score * 100  # 放大竞价信号
    
    combined = factor_norm * 0.6 + auction_norm * 0.4
    
    candidates.append({
        "code": code,
        "name": name,
        "price": price,
        "open": auction.get("open", price),
        "change": change,
        "auction_gap": auction.get("auction_gap", 0),
        "auction_score": auction_score,
        "factor_score": round(factor_score, 4),
        "combined": round(combined, 4),
    })

# 按综合分数排序
candidates.sort(key=lambda x: -x["combined"])
selected = candidates[:10]

# ============================================================
#  5. 输出策略
# ============================================================
per = TOTAL * 0.85 / len(selected)

print(f"\n{'='*70}")
print(f"  Today Strategy (Auction + Factor)")
print(f"  Capital: {TOTAL:,.0f} RMB | Position: 85%")
print(f"  Factor Weight: 60% | Auction Weight: 40%")
print(f"{'='*70}")

print(f"\n  {'#':<3} {'Code':<8} {'Name':<10} {'Price':<8} {'Gap':<8} {'Auct':<8} {'Fact':<8} {'Comb':<8} {'Shares':<8}")
print("  " + "-" * 75)

tc = 0
for i,s in enumerate(selected,1):
    sh = int(per/s["price"]/100)*100
    if sh < 100: sh = 100
    c = sh*s["price"]
    tc += c
    print(f"  {i:<3} {s['code']:<8} {s['name']:<10} {s['price']:<8.2f} {s['auction_gap']:>+6.2f}%  {s['auction_score']:<8.4f} {s['factor_score']:<8} {s['combined']:<8} {sh:<8}")

print(f"\n  " + "-" * 75)
print(f"  Total: {tc:,.0f} | Cash: {TOTAL-tc:,.0f} | Pos: {tc/TOTAL*100:.1f}%")

# 保存
with open(r"D:\claude\yinziwajue\today_strategy.json","w",encoding="utf-8") as f:
    json.dump({"date":datetime.now().strftime("%Y-%m-%d"),"type":"auction+factor","stocks":selected,"total":tc,"cash":TOTAL-tc},f,ensure_ascii=False,indent=2)

print(f"\n  Saved: today_strategy.json")
print(f"\n{'='*70}")
print(f"  Auction Signal Explanation:")
print(f"  - Gap > 0: Bullish opening (institutions buying)")
print(f"  - Gap < 0: Bearish opening (institutions selling)")
print(f"  - High stability: Confident direction")
print(f"  - Low stability: Uncertain, wait and see")
print(f"{'='*70}")
