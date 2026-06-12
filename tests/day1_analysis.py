import sys, json
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding='utf-8')

import pandas as pd
import numpy as np

# 1. 加载数据
from data_pipeline import FactorDataSource
fds = FactorDataSource()
fds.load(window=120)
df = fds.df

last_date = df["trade_date"].max()
latest = df[df["trade_date"] == last_date].copy()
dates = sorted(df["trade_date"].unique())

print("=" * 70)
print(f"  Day 1 选股分析  |  数据截至: {last_date.date()}")
print("=" * 70)

# 2. 市场整体
print("\n【大盘状态】")
rets = latest["returns"].dropna()
up = (rets > 0).sum()
down = (rets < 0).sum()
up_ratio = up / (up + down)
print(f"  涨跌比: {up}涨 / {down}跌 = {up_ratio:.1%}")
print(f"  全市场中位收益: {rets.median():.2%}")
print(f"  涨停(>9.5%): {(rets >= 0.095).sum()}只")
print(f"  跌停(<-9.5%): {(rets <= -0.095).sum()}只")

# 量能
if "vol" in df.columns:
    today_vol = latest["vol"].sum()
    yesterday = df[df["trade_date"] == dates[-2]]
    yest_vol = yesterday["vol"].sum()
    vol_change = (today_vol - yest_vol) / yest_vol if yest_vol > 0 else 0
    print(f"  量能变化: {vol_change:+.1%}")

# 3. 市场状态
from regime.regime_detector import RegimeDetector
df_regime = df[df["trade_date"].isin(dates[-120:])].copy()
df_regime = RegimeDetector().classify(df_regime)
regime = df_regime[df_regime["trade_date"] == last_date]["regime"].mode()[0]
from config import REGIME_RULES
rule = REGIME_RULES[regime]
print(f"\n  市场状态: {rule['cn']} ({regime})")
print(f"  建议仓位: {rule['position']:.0%}")

# 4. 板块分析
print("\n【板块强弱】")
latest_copy = latest.copy()
latest_copy["market"] = latest_copy["ts_code"].apply(
    lambda x: "沪主板" if str(x).startswith("6") else "深主板" if str(x).startswith(("0","3")) else "其他"
)
for mkt in ["沪主板", "深主板"]:
    subset = latest_copy[latest_copy["market"] == mkt]
    if len(subset) > 0:
        m_ret = subset["returns"].median()
        m_up = (subset["returns"] > 0).mean()
        print(f"  {mkt}: 中位收益 {m_ret:.2%}, 涨跌比 {m_up:.0%}")

# 5. 因子Top30 (用更多因子)
from factors.factory import list_factors, get_factor
core = ["overnight_ret","rev_1","rev_3","close_position","intraday_mom",
        "amihud_5","volume_shock","volatility_60","momentum_20","turnover_20"]

from config import BUY_FACTORS

# 计算综合评分
score = pd.Series(0.0, index=latest.index)
for name in core:
    if name not in latest.columns:
        continue
    col = latest[name].dropna()
    if len(col) < 100:
        continue
    z = (col - col.mean()) / (col.std() + 1e-10)
    direction, weight = BUY_FACTORS.get(name, ("long", 0.5))
    sign = 1 if direction == "long" else -1
    score.loc[z.index] += z.fillna(0) * weight * sign

latest["score"] = score.values

# 加载名称缓存
nc = json.load(open(r"d:\claude\yinziwajue\data\cache\stock_names.json", "r", encoding="utf-8"))

# 过滤
ranked = latest[latest["score"] > 0].sort_values("score", ascending=False)

# 排除涨停
prev_rets = df[df["trade_date"] == dates[-2]].set_index("ts_code")["returns"]
exclude = set()
for _, row in ranked.iterrows():
    ts = row["ts_code"]
    pr = prev_rets.get(ts, 0)
    if pd.notna(pr) and pr >= 0.095:
        exclude.add(ts)
    code = str(ts).split(".")[0]
    name = nc.get(code, "")
    if "ST" in name.upper():
        exclude.add(ts)
    if float(row.get("close", 0)) < 2.0:
        exclude.add(ts)

ranked = ranked[~ranked["ts_code"].isin(exclude)]

print(f"\n【因子选股 Top 20】(排除涨停/ST/低价)")
print(f"  {'Rank':<5}{'代码':<9}{'名称':<12}{'收盘价':<9}{'评分':<8}")
print(f"  {'-'*50}")
for i, (_, row) in enumerate(ranked.head(20).iterrows()):
    code = str(row["ts_code"]).split(".")[0]
    name = nc.get(code, code)
    print(f"  {i+1:<5}{code:<9}{name:<12}{row.get('close',0):<9.2f}{row['score']:<8.2f}")

# 保存Top20供后续分析
top20 = []
for i, (_, row) in enumerate(ranked.head(20).iterrows()):
    code = str(row["ts_code"]).split(".")[0]
    name = nc.get(code, code)
    top20.append({"rank": i+1, "code": code, "name": name, 
                  "close": round(float(row.get("close",0)),2), 
                  "score": round(float(row["score"]),4)})

with open(r"d:\claude\yinziwajue\reports\top20_analysis.json", 'w', encoding='utf-8') as f:
    json.dump({"date": str(last_date.date()), "regime": regime, 
               "up_ratio": round(up_ratio,3), "top20": top20}, f, ensure_ascii=False, indent=2)
