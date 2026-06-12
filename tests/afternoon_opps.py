import sys, json, os
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding='utf-8')
import pandas as pd
import numpy as np

df = pd.read_parquet(r"d:\claude\yinziwajue\data\raw\daily.parquet")
nc = json.load(open(r"d:\claude\yinziwajue\data\cache\stock_names.json", encoding="utf-8"))

dates = sorted(df["trade_date"].unique())
last = dates[-1]
prev = dates[-2]

today = df[df["trade_date"] == last].copy()
yesterday = df[df["trade_date"] == prev].copy()

# 1. 板块分析 - 按代码前缀分
print("=== 【板块强弱】 ===")
today["market"] = today["ts_code"].apply(
    lambda x: "沪主板" if str(x).startswith("6") else "深主板" if str(x).startswith(("0","3")) else "其他"
)
for m in ["沪主板", "深主板"]:
    sub = today[today["market"] == m]
    r = sub["returns"].dropna()
    up = (r > 0).sum()
    dn = (r < 0).sum()
    print(f"  {m}: 涨{up}/跌{dn} 涨幅中位{r.median():.2%} 涨停{(r>=0.095).sum()}")

# 2. 找"上午大跌但因子评分高"的反弹机会
print("\n=== 【超跌反弹机会】 ===")
print("条件: 今日跌3-8% + 昨日涨 + 量能放大")

merged = today.merge(yesterday[["ts_code","returns","vol"]], on="ts_code", suffixes=("","_yest"))
merged = merged.dropna(subset=["returns","returns_yest"])

# 超跌: 今天跌3-8%, 昨天涨
oversold = merged[
    (merged["returns"] < -0.03) & (merged["returns"] > -0.08) &
    (merged["returns_yest"] > 0.01) &
    (merged["vol"] > merged["vol_yest"] * 1.2)  # 量能放大
].copy()

# 排除ST和低价
oversold["code"] = oversold["ts_code"].apply(lambda x: str(x).split(".")[0])
oversold["name"] = oversold["code"].apply(lambda x: nc.get(x, x))
oversold = oversold[~oversold["name"].str.contains("ST", na=False)]
oversold = oversold[oversold["close"] > 3]

oversold = oversold.sort_values("returns", ascending=False).head(10)

for _, row in oversold.iterrows():
    code = row["code"]
    name = row["name"]
    ret = row["returns"]
    close = row["close"]
    vol_ratio = row["vol"] / row["vol_yest"] if row["vol_yest"] > 0 else 0
    print(f"  {code} {name:<10} {ret:+.2%} 收盘{close:.2f} 量比{vol_ratio:.1f}")

# 3. 找"连板强势"机会
print("\n=== 【连板强势股】 ===")
print("条件: 今日涨停 + 昨日也涨停")

zt_today = set(today[today["returns"] >= 0.095]["ts_code"])
zt_yest = set(yesterday[yesterday["returns"] >= 0.095]["ts_code"])
consecutive = zt_today & zt_yest

for ts in list(consecutive)[:10]:
    code = str(ts).split(".")[0]
    name = nc.get(code, code)
    ret = today[today["ts_code"]==ts]["returns"].values[0]
    close = today[today["ts_code"]==ts]["close"].values[0]
    print(f"  {code} {name:<10} {ret:+.2%} 收盘{close:.2f}")

# 4. 候选替换 - 因子Top6-10
print("\n=== 【因子候选 替换300831】 ===")
print("300831今日-2.74%, 如跌破止损线, 替换候选:")
candidates = [
    ("600403", 8.87, 8.05, "大有能源"),
    ("300975", 48.36, 7.67, "商络电子"),
    ("002963", 17.74, 7.48, "002963"),
    ("002472", 45.12, 7.27, "002472"),
]
for code, close, score, name in candidates:
    ts = code + (".SZ" if code.startswith(("0","3")) else ".SH")
    stock = today[today["ts_code"]==ts]
    if len(stock) > 0:
        ret = stock["returns"].values[0]
        print(f"  {code} {name:<10} {ret:+.2%} {close}元 score={score}")

# 5. 现金仓位建议
print(f"\n=== 【现金策略】 ===")
print(f"可用现金: 11,907")
print(f"够买: 1手(100股)以内低价股")
for code, close, score, name in candidates:
    shares = int(11907 / close / 100) * 100
    if shares >= 100:
        print(f"  可买 {code} {name} {shares}股 @ {close} = {shares*close:.0f}")
