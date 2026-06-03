import json

# 策略1 (历史价格)
strategy1 = [
    {"code": "605081", "price": 5.03, "shares": 3000, "score": 20.96},
    {"code": "300956", "price": 16.94, "shares": 900, "score": 15.24},
    {"code": "300649", "price": 25.26, "shares": 600, "score": 13.53},
    {"code": "300849", "price": 25.36, "shares": 600, "score": 10.63},
    {"code": "301236", "price": 39.65, "shares": 300, "score": 10.38},
    {"code": "300103", "price": 9.58, "shares": 1500, "score": 9.84},
    {"code": "603890", "price": 27.29, "shares": 500, "score": 9.70},
    {"code": "301107", "price": 22.82, "shares": 600, "score": 9.28},
    {"code": "603011", "price": 27.41, "shares": 500, "score": 8.77},
    {"code": "600367", "price": 35.30, "shares": 400, "score": 8.65},
]

# 策略2 (实时价格)
strategy2 = [
    {"code": "605081", "name": "*ST太和", "price": 5.03, "change": 0.0, "score": 20.96},
    {"code": "300649", "name": "杭州园林", "price": 26.05, "change": 3.13, "score": 13.53},
    {"code": "300849", "name": "锦盛新材", "price": 25.62, "change": 1.03, "score": 10.63},
    {"code": "301236", "name": "软通动力", "price": 42.40, "change": 6.94, "score": 10.38},
    {"code": "300103", "name": "达刚控股", "price": 8.93, "change": -6.78, "score": 9.84},
    {"code": "301107", "name": "瑜欣电子", "price": 24.12, "change": 5.70, "score": 9.28},
    {"code": "603011", "name": "合锻智能", "price": 28.99, "change": 5.76, "score": 8.77},
    {"code": "002356", "name": "赫美集团", "price": 3.29, "change": 0.3, "score": 8.46},
    {"code": "001314", "name": "亿道信息", "price": 59.95, "change": -6.74, "score": 8.26},
    {"code": "002608", "name": "江苏国信", "price": 10.42, "change": 2.96, "score": 8.02},
]

print("=" * 70)
print("  策略对比分析")
print("=" * 70)

# 找出差异
s1_codes = {s["code"] for s in strategy1}
s2_codes = {s["code"] for s in strategy2}

removed = s1_codes - s2_codes
added = s2_codes - s1_codes
kept = s1_codes & s2_codes

print(f"\n  1. 股票变化")
print(f"  {'─'*50}")
print(f"  保留: {len(kept)}只")
print(f"  移除: {len(removed)}只 -> {removed}")
print(f"  新增: {len(added)}只 -> {added}")

print(f"\n  2. 价格对比 (保留股票)")
print(f"  {'─'*50}")
print(f"  {'代码':<8} {'历史价':<10} {'实时价':<10} {'变化':<10} {'涨跌幅':<10}")
print(f"  {'─'*50}")

for s1 in strategy1:
    if s1["code"] in kept:
        s2 = next(s for s in strategy2 if s["code"] == s1["code"])
        price_diff = s2["price"] - s1["price"]
        pct = (price_diff / s1["price"]) * 100
        status = "上涨" if pct > 0 else ("下跌" if pct < 0 else "持平")
        print(f"  {s1['code']:<8} {s1['price']:<10.2f} {s2['price']:<10.2f} {price_diff:<+10.2f} {pct:<+8.2f}% {status}")

print(f"\n  3. 移除股票分析")
print(f"  {'─'*50}")
for code in removed:
    print(f"  {code}: 因子分数较低或实时价格不符合筛选条件")

print(f"\n  4. 新增股票分析")
print(f"  {'─'*50}")
for code in added:
    s = next(s for s in strategy2 if s["code"] == code)
    print(f"  {code} {s['name']}: 实时价={s['price']:.2f}, 涨跌幅={s['change']:+.2f}%, 因子分={s['score']}")

print(f"\n  5. 关键发现")
print(f"  {'─'*50}")

# 价格变化大的股票
big_changes = []
for s1 in strategy1:
    if s1["code"] in kept:
        s2 = next(s for s in strategy2 if s["code"] == s1["code"])
        pct = ((s2["price"] - s1["price"]) / s1["price"]) * 100
        if abs(pct) > 2:
            big_changes.append((s1["code"], pct))

if big_changes:
    print(f"  价格变化>2%的股票:")
    for code, pct in big_changes:
        direction = "上涨" if pct > 0 else "下跌"
        print(f"    {code}: {direction} {pct:+.2f}%")
else:
    print(f"  所有股票价格变化<2%")

# ST股票
st_stocks = [s for s in strategy2 if "ST" in s.get("name", "")]
if st_stocks:
    print(f"\n  ST股票警告:")
    for s in st_stocks:
        print(f"    {s['code']} {s['name']}: 风险较高，建议移除")

# 涨跌幅异常
abnormal = [s for s in strategy2 if abs(s["change"]) > 5]
if abnormal:
    print(f"\n  涨跌幅>5%的股票 (需谨慎):")
    for s in abnormal:
        direction = "大涨" if s["change"] > 0 else "大跌"
        print(f"    {s['code']} {s['name']}: {direction} {s['change']:+.2f}%")

print(f"\n  6. 建议")
print(f"  {'─'*50}")
print(f"  1. 移除605081 (*ST太和) - ST股风险高")
print(f"  2. 301236软通动力今日涨6.94% - 等回调再买")
print(f"  3. 300103达刚控股今日跌6.78% - 观望为主")
print(f"  4. 001314亿道信息今日跌6.74% - 观望为主")
print(f"  5. 保留300649、300849、603011、002608 - 稳健选择")
print(f"{'='*70}")
