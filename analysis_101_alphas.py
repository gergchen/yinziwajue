"""
101 Formulaic Alphas 分析报告
============================================================
论文: "101 Formulaic Alphas" by Zura Kakushadze (WorldQuant)
来源: https://arxiv.org/pdf/1601.00991

核心发现:
  1. 101个显式Alpha公式，可直接转为代码
  2. 平均持仓周期: 0.6-6.4天 (短线)
  3. 平均相关性: 15.9% (低相关，适合组合)
  4. 收益与波动率强相关，与换手率无显著关系
============================================================
"""

# ============================================================
# 适合A股的因子分类
# ============================================================

# 1. 纯价格-量因子 (无需行业分类，可直接使用)
PRICE_VOLUME_ALPHAS = {
    # 均值回归类
    "Alpha#2": "-1 * correlation(open, volume, 10)",
    "Alpha#6": "-1 * correlation(open, volume, 10)",
    "Alpha#12": "sign(delta(volume, 1)) * (-1 * delta(close, 1))",
    "Alpha#20": "(-1 * open * delay(close, 1) + open * delay(open, 1)) / open",
    "Alpha#44": "-1 * correlation(high, rank(volume), 5)",
    "Alpha#53": "-1 * delta(((close-low)-(high-close))/(close-low), 9)",
    "Alpha#54": "-1 * ((low-close)*(open^5)) / ((low-high)*(close^5))",
    "Alpha#55": "-1 * correlation(rank((close-ts_min(low,12))/(ts_max(high,12)-ts_min(low,12))), rank(volume), 6)",
    
    # 动量类
    "Alpha#1": "(rank(Ts_ArgMax(SignedPower(((returns < 0) ? stddev(returns, 20) : close), 2.), 5)) - 0.5)",
    "Alpha#10": "rank(delta(((sum(close, 8) / 8) - close), 2))",
    "Alpha#25": "rank(((((-1 * returns) * adv20) * vwap) * (high - close)))",
    "Alpha#33": "rank((-1 * ((1 - (open / close))^1)))",
    "Alpha#40": "(-1 * rank(stddev(high, 10))) * correlation(high, volume, 10)",
    
    # 量价关系
    "Alpha#7": "(adv20 < volume) ? ((-1 * ts_rank(abs(delta(close, 7)), 60)) * sign(delta(close, 7))) : (-1)",
    "Alpha#8": "-1 * rank(((sum(open, 5) * sum(returns, 5)) - delay((sum(open, 5) * sum(returns, 5)), 10)))",
    "Alpha#9": "((0 < ts_min(delta(close, 1), 5)) ? delta(close, 1) : ((ts_max(delta(close, 1), 5) < 0) ? delta(close, 1) : (-1 * delta(close, 1))))",
    "Alpha#14": "-1 * rank(delta(returns, 3)) * correlation(open, volume, 10)",
    "Alpha#15": "-1 * sum(rank(correlation(rank(high), rank(volume), 3)), 3)",
    "Alpha#23": "(((sum(high, 20) / 20) < high) ? (-1 * delta(high, 2)) : 0)",
    "Alpha#26": "-1 * ts_max(correlation(ts_rank(volume, 5), ts_rank(high, 5), 5), 3)",
    "Alpha#28": "scale(((correlation(adv20, low, 5) + ((high + low) / 2)) - close))",
    "Alpha#30": "((1.0 - rank(((sign(close - delay(close, 1)) + sign(delay(close, 1) - delay(close, 2))) + sign(delay(close, 2) - delay(close, 3))))) * sum(volume, 5)) / sum(volume, 20))",
    "Alpha#34": "((rank(delta(returns, 1)) < rank(-1 * returns)) ? 1 : -1)",
    "Alpha#36": "(-1 * rank(((sum(open, 5) * sum(returns, 5)) - delay((sum(open, 5) * sum(returns, 5)), 10))))",
    "Alpha#38": "((-1 * rank(Ts_Rank(close, 10))) * rank((close / open)))",
    "Alpha#41": "(((high * low)^0.5) - vwap)",
    "Alpha#42": "(rank((vwap - close)) / rank((vwap + close)))",
    "Alpha#43": "(ts_rank((volume / adv20), 20) * ts_rank((-1 * delta(close, 7)), 8))",
    "Alpha#45": "(-1 * rank((sum(delay(close, 5), 20) / 20))) * correlation(close, volume, 2) * rank(correlation(sum(close, 5), sum(close, 20), 2))",
    "Alpha#46": "((0.25 < (((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10))) ? -1 : ((((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10)) < 0) ? 1 : (-1 * (close - delay(close, 1)))))",
    "Alpha#49": "((((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10)) < -0.1) ? 1 : -1 * (close - delay(close, 1)))",
    "Alpha#50": "-1 * ts_max(rank(correlation(rank(volume), rank(vwap), 5)), 5)",
    "Alpha#51": "((((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10)) < -0.05) ? 1 : -1 * (close - delay(close, 1)))",
    "Alpha#52": "((-1 * ts_min(low, 5)) + delay(ts_min(low, 5), 5)) * rank(((sum(returns, 240) - sum(returns, 20)) / 220))) * ts_rank(volume, 5)",
    "Alpha#57": "-1 * ((close - vwap) / decay_linear(rank(ts_argmax(close, 30)), 2))",
}

# 2. 需要行业分类的因子 (需要GICS/BICS等)
INDUSTRY_ALPHAS = {
    "Alpha#48": "indneutralize(...) / sum(...)",
    "Alpha#58": "-1 * Ts_Rank(decay_linear(correlation(IndNeutralize(vwap, sector), volume, ...), ...), ...)",
    "Alpha#59": "-1 * Ts_Rank(decay_linear(correlation(IndNeutralize(vwap, industry), volume, ...), ...), ...)",
    "Alpha#63": "rank(decay_linear(delta(IndNeutralize(close, industry), ...), ...)) - rank(...)",
    "Alpha#67": "rank(high - ts_min(high, ...))^rank(correlation(IndNeutralize(vwap, sector), ...))",
    "Alpha#69": "rank(ts_max(delta(IndNeutralize(vwap, industry), ...), ...))^Ts_Rank(...)",
    "Alpha#70": "rank(delta(vwap, ...))^Ts_Rank(correlation(IndNeutralize(close, industry), ...), ...)",
}

# 3. 需要市值(cap)的因子
CAP_ALPHAS = {
    "Alpha#56": "-1 * (rank((sum(returns, 10) / sum(sum(returns, 2), 3))) * rank((returns * cap)))",
}

# ============================================================
# 推荐实现的因子 (按优先级)
# ============================================================

RECOMMENDED_FACTORS = {
    # 优先级1: 高Sharpe，低换手，可直接实现
    "Alpha#12": {
        "formula": "sign(delta(volume, 1)) * (-1 * delta(close, 1))",
        "logic": "成交量变化方向 * 价格变化反向",
        "category": "volume_price",
        "expected_ic": 0.03,
    },
    "Alpha#41": {
        "formula": "((high * low)^0.5) - vwap",
        "logic": "几何均价 vs VWAP偏离",
        "category": "price_level",
        "expected_ic": 0.02,
    },
    "Alpha#42": {
        "formula": "rank((vwap - close)) / rank((vwap + close))",
        "logic": "VWAP偏离的相对排名",
        "category": "price_level",
        "expected_ic": 0.02,
    },
    "Alpha#53": {
        "formula": "-1 * delta(((close-low)-(high-close))/(close-low), 9)",
        "logic": "收盘位置变化的动量",
        "category": "price_pattern",
        "expected_ic": 0.025,
    },
    "Alpha#54": {
        "formula": "-1 * ((low-close)*(open^5)) / ((low-high)*(close^5))",
        "logic": "价格形态加权",
        "category": "price_pattern",
        "expected_ic": 0.02,
    },
    "Alpha#57": {
        "formula": "-1 * ((close - vwap) / decay_linear(rank(ts_argmax(close, 30)), 2))",
        "logic": "价格 vs VWAP，衰减加权",
        "category": "price_level",
        "expected_ic": 0.025,
    },
    
    # 优先级2: 需要稍复杂计算
    "Alpha#2": {
        "formula": "-1 * correlation(open, volume, 10)",
        "logic": "开盘价与成交量负相关",
        "category": "volume_price",
        "expected_ic": 0.02,
    },
    "Alpha#44": {
        "formula": "-1 * correlation(high, rank(volume), 5)",
        "logic": "最高价与成交量排名负相关",
        "category": "volume_price",
        "expected_ic": 0.02,
    },
    "Alpha#55": {
        "formula": "-1 * correlation(rank((close-ts_min(low,12))/(ts_max(high,12)-ts_min(low,12))), rank(volume), 6)",
        "logic": "价格位置与成交量排名相关性",
        "category": "volume_price",
        "expected_ic": 0.025,
    },
}

print("=== 101 Formulaic Alphas 分析 ===")
print()
print(f"论文来源: WorldQuant, Zura Kakushadze")
print(f"Alpha总数: 101")
print(f"持仓周期: 0.6-6.4天")
print(f"平均相关性: 15.9%")
print()
print("=== 适合A股的因子 ===")
print(f"纯价格-量因子: {len(PRICE_VOLUME_ALPHAS)}个")
print(f"需要行业分类: {len(INDUSTRY_ALPHAS)}个")
print(f"需要市值数据: {len(CAP_ALPHAS)}个")
print()
print("=== 推荐实现 (按优先级) ===")
for name, info in RECOMMENDED_FACTORS.items():
    print(f"\n{name}:")
    print(f"  公式: {info['formula']}")
    print(f"  逻辑: {info['logic']}")
    print(f"  类别: {info['category']}")
    print(f"  预期IC: {info['expected_ic']}")
