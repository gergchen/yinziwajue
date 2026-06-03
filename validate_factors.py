import requests

API = "http://localhost:8005"

# 6月1日策略 (因子分数)
strategy = [
    {"rank": 1, "code": "605081", "close_601": 5.03, "shares": 2800, "score": 20.96},
    {"rank": 2, "code": "300956", "close_601": 16.94, "shares": 800, "score": 15.24},
    {"rank": 3, "code": "300649", "close_601": 25.26, "shares": 500, "score": 13.53},
    {"rank": 4, "code": "300849", "close_601": 25.36, "shares": 500, "score": 10.63},
    {"rank": 5, "code": "301236", "close_601": 39.65, "shares": 300, "score": 10.38},
    {"rank": 6, "code": "300103", "close_601": 9.58, "shares": 1500, "score": 9.84},
    {"rank": 7, "code": "603890", "close_601": 27.29, "shares": 500, "score": 9.70},
    {"rank": 8, "code": "301107", "close_601": 22.82, "shares": 600, "score": 9.28},
    {"rank": 9, "code": "603011", "close_601": 27.41, "shares": 500, "score": 8.77},
    {"rank": 10, "code": "600367", "close_601": 35.30, "shares": 400, "score": 8.65},
]

# 获取实时价格
def get_realtime(code):
    try:
        r = requests.post(f"{API}/api/stock/realtime", json={"symbol": code}, timeout=10)
        d = r.json()
        return {
            "price": float(d.get("\u6700\u65b0\u4ef7", 0)),
            "name": d.get("\u540d\u79f0", ""),
            "change": float(d.get("\u6da8\u8dcc\u5e45", 0)),
        }
    except:
        return None

print("=" * 70)
print("  因子预测验证 (6月1日因子 -> 6月2日实际)")
print("=" * 70)

print(f"\n  {'排名':<5} {'代码':<8} {'名称':<10} {'6/1收盘':<10} {'6/2实时':<10} {'涨跌幅':<10} {'因子分':<10} {'预测':<8}")
print(f"  {'─'*75}")

results = []
for s in strategy:
    rt = get_realtime(s["code"])
    if not rt or rt["price"] <= 0:
        continue
    
    price_602 = rt["price"]
    name = rt["name"]
    change = ((price_602 - s["close_601"]) / s["close_601"]) * 100
    
    # 判断预测是否准确
    # 高分股应该涨，低分股应该跌
    if s["score"] > 10:
        prediction = "涨"
        correct = change > 0
    elif s["score"] > 8:
        prediction = "平"
        correct = abs(change) < 3
    else:
        prediction = "跌"
        correct = change < 0
    
    status = "正确" if correct else "错误"
    
    results.append({
        "code": s["code"],
        "name": name,
        "score": s["score"],
        "change": change,
        "prediction": prediction,
        "correct": correct,
    })
    
    print(f"  {s['rank']:<5} {s['code']:<8} {name:<10} {s['close_601']:<10.2f} {price_602:<10.2f} {change:<+10.2f} {s['score']:<10} {prediction:<8} {status}")

# 统计准确率
correct_count = sum(1 for r in results if r["correct"])
total_count = len(results)
accuracy = correct_count / total_count * 100 if total_count > 0 else 0

print(f"\n  {'─'*75}")
print(f"  因子预测准确率: {correct_count}/{total_count} = {accuracy:.1f}%")

# 按分数分组分析
high_score = [r for r in results if r["score"] > 10]
mid_score = [r for r in results if 8 < r["score"] <= 10]
low_score = [r for r in results if r["score"] <= 8]

print(f"\n  分组分析:")
print(f"  {'─'*50}")

if high_score:
    avg_change = sum(r["change"] for r in high_score) / len(high_score)
    print(f"  高分组 (>10分): {len(high_score)}只, 平均涨跌幅: {avg_change:+.2f}%")

if mid_score:
    avg_change = sum(r["change"] for r in mid_score) / len(mid_score)
    print(f"  中分组 (8-10分): {len(mid_score)}只, 平均涨跌幅: {avg_change:+.2f}%")

if low_score:
    avg_change = sum(r["change"] for r in low_score) / len(low_score)
    print(f"  低分组 (<8分): {len(low_score)}只, 平均涨跌幅: {avg_change:+.2f}%")

# 最佳和最差
best = max(results, key=lambda x: x["change"])
worst = min(results, key=lambda x: x["change"])

print(f"\n  最佳表现: {best['code']} {best['name']} {best['change']:+.2f}% (因子分: {best['score']})")
print(f"  最差表现: {worst['code']} {worst['name']} {worst['change']:+.2f}% (因子分: {worst['score']})")

# 因子有效性分析
print(f"\n{'='*70}")
print(f"  因子有效性分析")
print(f"{'='*70}")

# 计算因子分数与涨跌幅的相关性
import numpy as np
scores = np.array([r["score"] for r in results])
changes = np.array([r["change"] for r in results])

if len(scores) > 2:
    correlation = np.corrcoef(scores, changes)[0, 1]
    print(f"\n  因子分数与涨跌幅相关性: {correlation:.3f}")
    
    if correlation > 0.3:
        print(f"  结论: 因子有效，高分股确实涨得更好")
    elif correlation > 0:
        print(f"  结论: 因子有一定效果，但不强")
    elif correlation > -0.3:
        print(f"  结论: 因子效果不明显，需要优化")
    else:
        print(f"  结论: 因子反向，高分股反而跌得更多，需要重新调整")

# 计算收益
print(f"\n  模拟收益 (按策略买入):")
print(f"  {'─'*50}")

total_cost = 0
total_value = 0
for s in strategy:
    rt = get_realtime(s["code"])
    if rt and rt["price"] > 0:
        cost = s["close_601"] * s["shares"]
        value = rt["price"] * s["shares"]
        total_cost += cost
        total_value += value

profit = total_value - total_cost
profit_pct = (profit / total_cost) * 100 if total_cost > 0 else 0

print(f"  总投入: {total_cost:,.0f}元")
print(f"  当前市值: {total_value:,.0f}元")
print(f"  盈亏: {profit:+,.0f}元 ({profit_pct:+.2f}%)")

print(f"\n{'='*70}")
if profit_pct > 0 and correlation > 0:
    print(f"  结论: 因子系统有效，可以继续使用")
elif profit_pct > 0:
    print(f"  结论: 整体盈利，但因子预测能力有限，建议优化")
else:
    print(f"  结论: 因子系统需要优化，建议调整因子权重或新增因子")
print(f"{'='*70}")
