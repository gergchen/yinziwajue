import sys, json
sys.stdout.reconfigure(encoding='utf-8')

# 1. 验证账户状态
acct = json.load(open(r"d:\claude\yinziwajue\paper_account.json", encoding="utf-8"))
print("=== 账户状态 ===")
print(f"现金: {acct['cash']:,.0f}")
pos = acct.get("positions", {})
active = {k:v for k,v in pos.items() if v.get("qty",0) > 0}
print(f"持仓数: {len(active)}")
for code, p in active.items():
    print(f"  {code} {p.get('name','')} {p['qty']}股 @ {p['cost_price']}")

# 2. 查看最新信号
sig = json.load(open(r"d:\claude\yinziwajue\reports\latest_signal.json", encoding="utf-8"))
print(f"\n=== 最新信号 ===")
print(f"日期: {sig['date']}")
print(f"状态: {sig['regime_cn']} ({sig['regime']})")
print(f"仓位: {sig['position_ratio']}")
print(f"Top10:")
for i, s in enumerate(sig.get("top_stocks", [])[:10], 1):
    print(f"  {i}. {s['code']} {s.get('name',s['code'])} {s['close']}元 score={s['score']}")

# 3. 查看当前市场数据
import pandas as pd
from data_pipeline import FactorDataSource
fds = FactorDataSource()
fds.load(window=5)
df = fds.df
last = df["trade_date"].max()
today = df[df["trade_date"] == last]
rets = today["returns"].dropna()
up = (rets > 0).sum()
down = (rets < 0).sum()
print(f"\n=== 市场快照 ({last.date()}) ===")
print(f"涨: {up} / 跌: {down} = {up/(up+down):.1%}")
print(f"中位收益: {rets.median():.2%}")
print(f"涨停(>9.5%): {(rets>=0.095).sum()}")
print(f"跌停(<-9.5%): {(rets<=-0.095).sum()}")
