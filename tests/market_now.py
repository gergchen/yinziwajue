import sys, json, os
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding='utf-8')
import pandas as pd

# 从raw数据看市场
df = pd.read_parquet(r"d:\claude\yinziwajue\data\raw\daily.parquet")
dates = sorted(df["trade_date"].unique())
last = dates[-1]
today = df[df["trade_date"] == last]
rets = today["returns"].dropna()
up = (rets > 0).sum()
down = (rets < 0).sum()

print(f"=== 市场快照 ({last.date()}) ===")
print(f"涨: {up} / 跌: {down} = {up/(up+down):.1%}")
print(f"中位收益: {rets.median():.2%}")
print(f"涨停(>9.5%): {(rets>=0.095).sum()}")
print(f"跌停(<-9.5%): {(rets<=-0.095).sum()}")

# 看持仓股票今天表现
held = ["300831","000608","301528","603823","603078"]
print(f"\n=== 持仓股票今日表现 ===")
for code in held:
    ts = code + (".SZ" if code.startswith(("0","3")) else ".SH")
    stock = today[today["ts_code"] == ts]
    if len(stock) > 0:
        r = stock["returns"].values[0]
        close = stock["close"].values[0]
        print(f"  {code}: {r:+.2%} 收盘{close}")
    else:
        print(f"  {code}: 无数据")

# 看Top6-10候选股票
candidates = ["600403","300975","002963","600367","002472"]
print(f"\n=== 候选股票今日表现 ===")
for code in candidates:
    ts = code + (".SZ" if code.startswith(("0","3")) else ".SH")
    stock = today[today["ts_code"] == ts]
    if len(stock) > 0:
        r = stock["returns"].values[0]
        close = stock["close"].values[0]
        vol = stock["vol"].values[0]
        print(f"  {code}: {r:+.2%} 收盘{close} 量{vol:,.0f}")
    else:
        print(f"  {code}: 无数据")
