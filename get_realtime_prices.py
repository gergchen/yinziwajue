import akshare as ak
import pandas as pd

codes = ["605081","300956","300649","301439","301329","300967","301236","300849","300103","301107"]

print("=" * 60)
print("  Real-time Prices (akshare)")
print("=" * 60)
print(f"\n  {'Code':<8} {'Name':<12} {'Price':<10} {'Change':<10}")
print("  " + "-" * 42)

for code in codes:
    try:
        # akshare realtime quote
        df = ak.stock_zh_a_spot_em()
        row = df[df["代码"] == code]
        if not row.empty:
            name = row.iloc[0]["名称"]
            price = float(row.iloc[0]["最新价"])
            change = float(row.iloc[0]["涨跌幅"])
            print(f"  {code:<8} {name:<12} {price:<10.2f} {change:>+.2f}%")
        else:
            print(f"  {code:<8} NOT FOUND")
    except Exception as e:
        print(f"  {code:<8} ERROR: {e}")
    break  # Only need to fetch once

# Actually, let's fetch all at once
print("\n  Fetching all stocks...")
df = ak.stock_zh_a_spot_em()
for code in codes:
    row = df[df["代码"] == code]
    if not row.empty:
        name = row.iloc[0]["名称"]
        price = float(row.iloc[0]["最新价"])
        change = float(row.iloc[0]["涨跌幅"])
        print(f"  {code:<8} {name:<12} {price:<10.2f} {change:>+.2f}%")
    else:
        print(f"  {code:<8} NOT FOUND")
