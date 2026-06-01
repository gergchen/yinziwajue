---
---
# AStock Alpha Lab V1  Enhanced Report
============================================================

**运行 ID**: 20260531_212454
**生成时间**: 2026-05-31 21:25:52
**数据范围**: 2023-01-02 -> 2024-11-29
**耗时**: 58.4s
**因子总数**: 20
**通过 |IC|>0.02**: 20

---

## 1. 因子 IC 表现

| 因子 | Mean IC | Std IC | IC_IR | RankIC_IR | |IC|>0.02 | Sharpe |
|------|---------|--------|-------|-----------|---------|--------|
| price_above_ma60 | 0.0380 | 0.0000 | 0.380 | 0.356 | 100.00% | 0.891 |
| ma_gap_20_60 | 0.0346 | 0.0000 | 0.346 | 0.309 | 100.00% | 0.891 |
| efficiency_ratio | -0.0319 | 0.0000 | -0.319 | -0.356 | 100.00% | 0.891 |
| ma_gap_5_20 | 0.0302 | 0.0000 | 0.302 | 0.217 | 100.00% | 0.891 |
| down_efficiency | -0.0253 | 0.0000 | -0.253 | -0.146 | 100.00% | 0.891 |
| up_efficiency | 0.0253 | 0.0000 | 0.253 | 0.146 | 100.00% | 0.891 |
| momentum_120 | -0.0234 | 0.0000 | -0.234 | -0.179 | 100.00% | 0.891 |
| trend_strength | 0.0220 | 0.0000 | 0.220 | 0.261 | 100.00% | 0.891 |
| momentum_20 | 0.0208 | 0.0000 | 0.208 | 0.160 | 100.00% | 0.891 |
| volatility_20 | 0.0146 | 0.0000 | 0.146 | 0.100 | 0.00% | 0.891 |
| turnover_rate | -0.0119 | 0.0000 | -0.119 | -0.069 | 0.00% | 0.891 |
| momentum_60 | 0.0110 | 0.0000 | 0.110 | 0.126 | 0.00% | 0.891 |
| volume_ratio | -0.0088 | 0.0000 | -0.088 | -0.032 | 0.00% | 0.891 |
| volume_trend | -0.0082 | 0.0000 | -0.082 | 0.051 | 0.00% | 0.891 |
| amount_change | 0.0027 | 0.0000 | 0.027 | -0.206 | 0.00% | 0.891 |
| high_low_ratio | -0.0027 | 0.0000 | -0.027 | -0.038 | 0.00% | 0.891 |
| price_reversal_5 | -0.0027 | 0.0000 | -0.027 | -0.010 | 0.00% | 0.891 |
| volatility_60 | -0.0015 | 0.0000 | -0.015 | -0.215 | 0.00% | 0.891 |
| return_skew_20 | 0.0007 | 0.0000 | 0.007 | 0.003 | 0.00% | 0.891 |
| ATR_20 | -0.0002 | 0.0000 | -0.002 | 0.026 | 0.00% | 0.891 |

## 3. 通过筛选的因子

- **ATR_20**  (Mean IC = -0.0002)
- **amount_change**  (Mean IC = 0.0027)
- **down_efficiency**  (Mean IC = -0.0253)
- **efficiency_ratio**  (Mean IC = -0.0319)
- **high_low_ratio**  (Mean IC = -0.0027)
- **ma_gap_20_60**  (Mean IC = 0.0346)
- **ma_gap_5_20**  (Mean IC = 0.0302)
- **momentum_120**  (Mean IC = -0.0234)
- **momentum_20**  (Mean IC = 0.0208)
- **momentum_60**  (Mean IC = 0.0110)
- **price_above_ma60**  (Mean IC = 0.0380)
- **price_reversal_5**  (Mean IC = -0.0027)
- **return_skew_20**  (Mean IC = 0.0007)
- **trend_strength**  (Mean IC = 0.0220)
- **turnover_rate**  (Mean IC = -0.0119)
- **up_efficiency**  (Mean IC = 0.0253)
- **volatility_20**  (Mean IC = 0.0146)
- **volatility_60**  (Mean IC = -0.0015)
- **volume_ratio**  (Mean IC = -0.0088)
- **volume_trend**  (Mean IC = -0.0082)

## 4. 组合表现 (Top30)

| 指标 | 值 |
|------|-----|
| 总收益率 | 30.05% |
| 年化收益 | 14.86% |
| 年化波动 | 18.33% |
| Sharpe | 0.891 |
| 最大回撤 | -14.42% |
| 胜率 | 51.05% |
| Calmar | -1.030 |

## 5. Factor DB

Factor DB (`data/factor_db.duckdb`) 已保存本次运行的因子指标和组合表现。

查询示例:

```python
from data.factor_db import query_factor_metrics, query_portfolios

# 查询因子 IC 历史
df = query_factor_metrics(factor_name='momentum_20')

# 查询组合表现
df = query_portfolios(portfolio_name='top30_composite')
```

---

*本报告由 AStock Alpha Lab V1 自动生成，不构成任何投资建议。*