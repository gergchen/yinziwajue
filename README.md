# AStock Alpha Engine

> A股量化因子研究系统 — 从数据到因子到组合再到执行的完整流水线

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)

---

## 系统概述

纯统计驱动的 A 股量化因子研究系统，覆盖:

数据 -> 因子计算 -> IC评估 -> 因子筛选 -> 回测 -> 组合优化 -> 执行模拟 -> 报告/可视化

---

## 核心能力

| 能力 | 说明 |
|------|------|
| 因子研究 | 35个因子 (20中线 + 10短线 + 5高级)，注册器模式 |
| 因子评估 | IC / RankIC / IC_IR / IC衰减 / 健康度评分 |
| 市场状态 | 牛/熊/震荡/高波动 四态识别 + 因子轮动 |
| 组合构建 | TopN选股 + 风险平价 + 市场状态调整 |
| 回测引擎 | 月频/周频/日频调仓，换手率，交易成本，空仓机制 |
| 执行模拟 | 仓位限制、滑点、费率、成本分解 |
| 短线因子 | 隔夜动量/1日反转/收盘强度等，日频轮动专用引擎 |
| A股约束 | 涨停/跌停/停牌/ST/T+1 真实交易规则 |
| 因子版本管理 | DuckDB存储，版本对比，快照，血缘追踪 |

---

## 快速启动

`ash
cd d:\claude\yinziwajue
pip install -r requirements.txt

# 下载数据
python download_all_market.py

# 全流程回测
python run_all.py

# Dashboard (中英双语)
streamlit run dashboard.py --server.port 8501

# 短线交易模拟台
streamlit run live_trader.py --server.port 8502

# 每日信号
python generate_signal.py
`

---

## 因子清单 (35个)

### V1 中线因子 (20个)

| 类别 | 因子 |
|------|------|
| 动量 | momentum_20, momentum_60, momentum_120 |
| 波动率 | volatility_20, volatility_60, ATR_20 |
| 流动性 | turnover_rate, volume_ratio, amount_change |
| 趋势 | ma_gap_20_60, price_above_ma60, trend_strength |
| 效率 | efficiency_ratio, up_efficiency, down_efficiency |
| 反转 | high_low_ratio, price_reversal_5, return_skew_20 |
| 量价 | volume_trend, ma_gap_5_20 |

### V7 新增因子 (15个)

| 类别 | 因子 |
|------|------|
| 均值回归 | rsi_14, bollinger_pos, dist_52w_high, mean_reversion_20 |
| 质量 | return_consistency, rolling_sharpe_60, downside_deviation, max_recovery_speed |
| 量价 | obv_trend, volume_price_corr, volume_weighted_mom, smart_money_flow |
| 高级动量 | momentum_acceleration, volume_confirmed_mom, relative_strength_60, momentum_quality |

### 短线因子 (10个)

| 因子 | 方向 | 说明 | Sharpe |
|------|------|------|--------|
| overnight_ret | long | 隔夜收益 (跳空高开) | 5.048 |
| rev_1 | short | 1日反转 (买昨日涨最多) | 5.385 |
| rev_3 | short | 3日反转 | 3.137 |
| rev_5 | short | 5日反转 | 1.255 |
| intraday_mom | long | 日内动量 | 1.719 |
| rsi_6 | short | 6日RSI | - |
| volume_shock | short | 成交量冲击 | 0.420 |
| close_position | long | 收盘位置 | 2.809 |
| range_compress | short | 波幅压缩 | - |
| amihud_5 | long | Amihud非流动性 | 1.377 |

---

## 项目结构

`
yinziwajue/
├── config.py                   # 全局配置
├── run_all.py                  # 主流程 V6
├── run.py                      # 简化入口
├── generate_signal.py          # 每日信号生成器
├── dashboard.py                # Streamlit 中英双语仪表盘
├── live_trader.py              # 短线交易模拟台 + 同花顺导出
├── download_all_market.py      # 全市场数据下载 (tdxrs)
├── download_tdxrs.py           # tdxrs 数据源
├── paper_trading.py            # 模拟交易
├── ths_bridge.py               # 同花顺桥接
│
├── factors/                    # 因子层 (35个)
│   ├── base.py                 # Factor 基类 + @register_factor
│   ├── factory.py              # 工厂 + 延迟加载
│   ├── momentum.py             # 动量 (3)
│   ├── volatility.py           # 波动率 (3)
│   ├── liquidity.py            # 流动性 (3)
│   ├── trend.py                # 趋势 (3)
│   ├── efficiency.py           # 效率 (5)
│   ├── mean_reversion.py       # 均值回归 (4)
│   ├── quality.py              # 质量 (4)
│   ├── volume_price.py         # 量价 (4)
│   ├── advanced_momentum.py    # 高级动量 (4)
│   └── short_term.py           # 短线 (10)
│
├── evaluation/                 # 评估层
│   ├── ic.py                   # IC / RankIC / 逐日截面IC
│   ├── stability.py            # 滚动IC / 衰减 / 分位数
│   ├── metrics.py              # 组合指标
│   └── factor_health.py        # 因子健康度 (0-100)
│
├── regime/                     # 市场状态
│   ├── regime_detector.py      # 四态分类器 (v4)
│   └── factor_rotation.py      # 因子轮动
│
├── portfolio/                  # 组合层
│   ├── builder.py              # TopN选股
│   ├── rebalance.py            # 调仓逻辑
│   └── optimizer.py            # 风险平价优化
│
├── backtest/                   # 回测层
│   ├── engine.py               # 单/多因子回测
│   ├── realistic_backtest.py   # 真实成本回测 + 空仓机制
│   ├── transaction.py          # 交易成本
│   └── walk_forward.py         # 滚动前向验证
│
├── execution/                  # 执行层
│   ├── executor.py             # 执行编排
│   ├── cost_model.py           # 费率 + 滑点
│   ├── position_manager.py     # 仓位限制
│   └── qmt_broker.py           # QMT券商接口
│
├── constraints/                # A股真实约束
│   └── a_share_rules.py        # 涨停/跌停/停牌/ST/T+1
│
├── data/                       # 数据层
│   ├── download.py             # AkShare / Tushare下载
│   ├── loader.py               # parquet -> DataFrame
│   ├── storage.py              # 存储管理
│   └── factor_versioning.py    # 因子版本管理 (DuckDB)
│
├── db/                         # 数据库
│   └── factor_db.py            # DuckDB 因子存储
│
├── selection/                  # 筛选层
│   ├── filter.py               # IC阈值筛选
│   └── correlation.py          # 相关性分析
│
├── visualization/              # 可视化
│   ├── plots.py                # Matplotlib图表
│   └── factor_graph.py         # NetworkX网络图
│
├── report/                     # 报告
│   └── generator.py            # Markdown报告
│
├── tests/                      # 单元测试
│   └── test_factors.py         # 10个测试用例
│
├── .github/workflows/ci.yml   # GitHub Actions CI
└── requirements.txt
`

---

## 实测结果

### 中线策略 (低波动因子)

| 策略 | Sharpe | 年化 | 最大回撤 |
|------|--------|------|---------|
| LowVol Top1000 季频 | 0.794 | +14.1% | -21.5% |
| 市场基准 | 0.676 | +17.1% | -32.0% |

### 短线策略 (隔夜动量因子, 日频轮动)

| 策略 | Sharpe | 年化 | 最大回撤 | 备注 |
|------|--------|------|---------|------|
| Overnight Top30 | 5.048 | +518% | -21.5% | 回测值, 真实预期约20% |
| Rev1 Top50 | 5.385 | +500% | -16.4% | 回测值, 真实预期约20% |

> 短线因子回测收益极高, 但未含涨跌停/T+1/冲击成本, 真实收益打2折。

---

## 运行测试

`ash
pytest tests/ -v
`

---

## 硬边界

- 不预测涨跌
- 不推荐股票
- 不编造数据
- 不用AI补数据
- 仅限A股
- 最低调仓频率: 日频

---

## 许可证

MIT License
