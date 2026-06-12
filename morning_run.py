"""
morning_run.py - 开盘前运行，获取实时价格并更新策略
============================================================
用法: python morning_run.py
时间: 每天9:20-9:25运行
============================================================
"""
import sys, json
sys.path.insert(0, r"D:\claude\yinziwajue")
import pandas as pd
import numpy as np
import akshare as ak
from datetime import datetime

TOTAL = 170000

print("=" * 60)
print(f"  Morning Run - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print("=" * 60)

# 1. 加载120天因子数据
print("\n  [1] Loading factor data...")
df = pd.read_parquet(r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet")
df = df.replace([np.inf, -np.inf], np.nan).sort_values(["ts_code","trade_date"])
dates = sorted(df["trade_date"].unique())
df = df[df["trade_date"].isin(dates[-120:])].copy()

# 2. 计算因子分数
print("  [2] Computing scores...")
cfg = {'overnight_ret':('long',1),'rev_1':('short',1),'close_position':('long',0.8),'intraday_mom':('long',0.8),'amihud_5':('long',0.5),'volume_shock':('short',0.5),'volatility_60':('short',0.6),'rev_3':('short',0.6)}
stats = {n:(df[n].mean(),df[n].std()) for n in cfg if n in df.columns}
s = np.zeros(len(df))
for n,(d,w) in cfg.items():
    if n in df.columns:
        m,std=stats[n]; z=(df[n].values-m)/(std+1e-10)
        if d=="short": z=-z
        s += np.nan_to_num(z)*w
df["composite"]=s

# 2b. 宏观因子概览
print("  [2b] Macro commodity factors...")
macro_cols = [col for col in df.columns if col.startswith(('wti_','natgas_','gold_','silver_','copper_','bdi_','cn_','eia_'))]
if macro_cols:
    latest_day = df[df["trade_date"]==df["trade_date"].max()]
    macro_vals = latest_day[macro_cols].iloc[0]
    print("  Macro signals (latest day):")
    for col in sorted(macro_cols):
        val = macro_vals[col]
        if pd.notna(val):
            print(f"    {col}: {val:+.4f}")
    # Compute macro score
    from config import MACRO_COMMODITY_FACTORS
    macro_score = 0
    for factor, info in MACRO_COMMODITY_FACTORS.items():
        if factor in latest_day.columns:
            val = latest_day[factor].iloc[0]
            if pd.notna(val):
                direction = info.get('direction', 'long')
                weight = info.get('weight', 1.0)
                if direction == 'short':
                    val = -val
                macro_score += val * weight
    print(f"  Macro composite score: {macro_score:+.4f}")
    # Position sizing recommendation
    from config import MACRO_TIMING
    if MACRO_TIMING.get('enabled', False):
        t = MACRO_TIMING['thresholds']
        p = MACRO_TIMING['positions']
        if macro_score < -0.5:
            pos = p['defensive']
            sig = 'BEARISH'
        elif macro_score < 0:
            pos = p['reduced']
            sig = 'CAUTIOUS'
        else:
            pos = p['full']
            sig = 'BULLISH'
        print(f"  Macro signal: {sig}")
        print(f"  Recommended position: {pos*100:.0f}%")
        print(f"  (Config: defensive={p['defensive']*100:.0f}%, reduced={p['reduced']*100:.0f}%, full={p['full']*100:.0f}%)")
    else:
        if macro_score > 0.01:
            print(f"  Macro signal: BULLISH")
        elif macro_score < -0.01:
            print(f"  Macro signal: BEARISH")
        else:
            print(f"  Macro signal: NEUTRAL")
else:
    print("  [WARN] No macro factors found in cache. Run rebuild_factor_cache.py first.")

# 3. 获取实时价格
print("  [3] Fetching realtime prices...")
try:
    spot = ak.stock_zh_a_spot_em()
    print(f"  Got {len(spot)} stocks realtime data")
except Exception as e:
    print(f"  ERROR: {e}")
    print("  Falling back to close prices")
    spot = None

# 4. 生成策略
last = df["trade_date"].max()
top = df[df["trade_date"]==last].dropna(subset=["composite"]).nlargest(50,"composite")

sel = []
for _,r in top.iterrows():
    code = str(r["ts_code"]).split(".")[0]
    close = float(r["close"])
    
    # 获取实时价格
    price = close
    name = ""
    change = 0
    if spot is not None:
        row = spot[spot["代码"] == code]
        if not row.empty:
            price = float(row.iloc[0]["最新价"])
            name = str(row.iloc[0]["名称"])
            change = float(row.iloc[0]["涨跌幅"])
    
    # 过滤
    if price < 3 or price > 100:
        continue
    if "ST" in name.upper():
        continue
    if change >= 9.5 or change <= -5:
        continue
    
    sel.append({"code":code,"name":name,"price":price,"change":change,"score":round(float(r["composite"]),4)})
    if len(sel) >= 10:
        break

# 5. 输出策略
per = TOTAL * 0.85 / len(sel)
print(f"\n{'='*60}")
print(f"  Today Strategy ({datetime.now().strftime('%Y-%m-%d')})")
print(f"  Capital: {TOTAL:,.0f} RMB | Position: 85%")
print(f"{'='*60}")

print(f"\n  {'#':<3} {'Code':<8} {'Name':<10} {'Price':<8} {'Change':<8} {'Score':<8} {'Shares':<8} {'Cost':<10}")
print("  " + "-" * 65)

tc = 0
for i,s in enumerate(sel,1):
    sh = int(per/s["price"]/100)*100
    if sh < 100: sh = 100
    c = sh*s["price"]
    tc += c
    print(f"  {i:<3} {s['code']:<8} {s['name']:<10} {s['price']:<8.2f} {s['change']:>+6.2f}%  {s['score']:<8} {sh:<8} {c:<10,.0f}")

print(f"\n  " + "-" * 65)
print(f"  Total: {tc:,.0f} | Cash: {TOTAL-tc:,.0f} | Pos: {tc/TOTAL*100:.1f}%")

# 6. 保存
with open(r"D:\claude\yinziwajue\today_strategy.json","w",encoding="utf-8") as f:
    json.dump({"date":datetime.now().strftime("%Y-%m-%d"),"stocks":sel,"total":tc,"cash":TOTAL-tc},f,ensure_ascii=False,indent=2)
print(f"\n  Saved: today_strategy.json")
print(f"  Ready to trade!")
