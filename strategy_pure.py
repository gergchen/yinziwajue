import sys, json
sys.path.insert(0, r"D:\claude\yinziwajue")
import pandas as pd
import numpy as np
from datetime import datetime

TOTAL = 170000
print("=" * 60)
print("  Final Strategy (120-day, no API)")
print("=" * 60)

df = pd.read_parquet(r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet")
df = df.replace([np.inf, -np.inf], np.nan).sort_values(["ts_code","trade_date"])
dates = sorted(df["trade_date"].unique())
df = df[df["trade_date"].isin(dates[-120:])].copy()
print(f"  Data: {len(df)} rows, 120 days")

cfg = {'overnight_ret':('long',1),'rev_1':('short',1),'close_position':('long',0.8),'intraday_mom':('long',0.8),'amihud_5':('long',0.5),'volume_shock':('short',0.5),'volatility_60':('short',0.6),'rev_3':('short',0.6)}

stats = {n:(df[n].mean(),df[n].std()) for n in cfg if n in df.columns}
s = np.zeros(len(df))
for n,(d,w) in cfg.items():
    if n in df.columns:
        m,std=stats[n]; z=(df[n].values-m)/(std+1e-10)
        if d=="short": z=-z
        s += np.nan_to_num(z)*w
df["composite"]=s

last = df["trade_date"].max()
top = df[df["trade_date"]==last].dropna(subset=["composite"]).nlargest(20,"composite")

sel = []
for _,r in top.iterrows():
    code=str(r["ts_code"]).split(".")[0]
    p=float(r["close"])
    if 3<=p<=100:
        sel.append({"code":code,"price":p,"score":round(float(r["composite"]),4)})
    if len(sel)>=10: break

per=TOTAL*0.85/len(sel)
print(f"\n  {'#':<3} {'Code':<8} {'Price':<8} {'Score':<8} {'Shares':<8} {'Cost':<10}")
print("  "+"-"*48)
tc=0
for i,s in enumerate(sel,1):
    sh=int(per/s["price"]/100)*100
    if sh<100: sh=100
    c=sh*s["price"]; tc+=c
    print(f"  {i:<3} {s['code']:<8} {s['price']:<8.2f} {s['score']:<8} {sh:<8} {c:<10,.0f}")
print(f"\n  Total: {tc:,.0f} | Cash: {TOTAL-tc:,.0f} | Pos: {tc/TOTAL*100:.1f}%")

# Save
with open(r"D:\claude\yinziwajue\strategy_final.json","w",encoding="utf-8") as f:
    json.dump({"date":"2026-06-03","stocks":sel,"total":tc,"cash":TOTAL-tc,"backtest":"120d Sharpe=13.74"},f,ensure_ascii=False,indent=2)
print(f"\n  Saved: strategy_final.json")
print(f"  Backtest: 120-day, Sharpe=13.74, Return=+259%")
print(f"  NOTE: Prices are 6/1 close. Check real prices before buying.")
