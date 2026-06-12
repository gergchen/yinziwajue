# 自动因子生成 + 动量追涨策略 设计文档

> 日期: 2026-06-09
> 状态: Draft
> 作者: Codex + 用户

## 1. 背景与目标

当前系统是纯手工因子工程（29个因子模块，数百个因子），缺乏自动发现能力。
参考 AlphaGPT 的思路，分两步增强：

1. **自动因子生成** — 用 gplearn 搜索新因子公式，增强现有选股系统
2. **独立动量追涨策略** — 新数据源（龙虎榜/资金流向/板块轮动），独立于均值回归体系
3. **混合仓位管理** — 80-90% 均值回归 + 10-20% 动量追涨

## 2. 模块一：自动因子生成（gplearn）

### 2.1 核心流程

```
OHLCV 数据 → gplearn SymbolicTransformer 搜索公式
  → Rank IC 评估 → 去重（相关性>0.9只留最高IC）
  → 筛选（|IC|>0.03）→ 包装成 Factor 类 → 注册到 factory
  → 输出 auto_factor_ranking.json
```

### 2.2 算子集合（第一阶段：简单组合）

| 类别 | 算子 | 说明 |
|------|------|------|
| 四则 | add, sub, mul, div | 基础运算 |
| 时序 | ts_mean, ts_std, ts_max, ts_min | Rolling 统计（窗口5/10/20/60） |
| 时序 | ts_delay, ts_delta, ts_rank | 滞后/差分/排名 |
| 时序 | ts_corr | 滚动相关性 |

### 2.3 输入特征

`open, high, low, close, vol, amount, returns`（来自现有数据管线）

### 2.4 评估函数

Rank IC：因子值与下期收益的 Spearman 相关系数。
使用现有 `evaluation/` 模块的 IC 计算逻辑。

### 2.5 输出

- `reports/auto_factor_ranking.json` — 生成因子的 IC 排名
- 自动注册到 `factors/factory.py` 的全局注册表

### 2.6 文件

| 文件 | 职责 |
|------|------|
| `factors/auto_generator.py` | gplearn 搜索引擎 + IC scorer |
| `factors/auto_factors.py` | 表达式 → Factor 类的包装器 |
| `tests/test_auto_generator.py` | 单元测试 |

## 3. 模块二：独立动量追涨策略

### 3.1 数据源（AkShare，免费）

| 数据 | 接口 | 更新频率 |
|------|------|---------|
| 个股资金流向 | `stock_individual_fund_flow` | 日级 |
| 资金流向排名 | `stock_individual_fund_flow_rank` | 日级 |
| 龙虎榜详情 | `stock_lhb_detail_em` | 日级 |
| 龙虎榜统计 | `stock_lhb_stock_statistic_em` | 日级 |
| 板块资金流向 | `stock_sector_fund_flow_rank` | 日级 |
| 行业板块历史 | `stock_board_industry_hist_em` | 日级 |
| 概念板块列表 | `stock_board_concept_name_em` | 日级 |

### 3.2 三路信号加权打分

| 信号 | 权重 | 因子 |
|------|------|------|
| 资金驱动 | 40% | 主力资金连续流入天数、净流入金额、龙虎榜机构买入金额 |
| 技术突破 | 35% | 价格突破N日高点、成交量放大倍数、突破确认天数 |
| 板块轮动 | 25% | 所属板块资金流入排名、板块涨幅排名、板块连涨天数 |

### 3.3 信号输出

- 综合得分 0-100
- Top 10 动量股池
- 输出到 `reports/momentum_signal.json`

### 3.4 风控规则

| 规则 | 阈值 |
|------|------|
| 单只最大仓位 | 动量资金的 20% |
| 止损 | -5% |
| 止盈 | +15% 或 3天无新高 |
| 连续涨停不追 | 2个涨停以上不入 |
| ST/退市风险股排除 | 自动过滤 |

### 3.5 文件

| 文件 | 职责 |
|------|------|
| `momentum/__init__.py` | 模块初始化 |
| `momentum/capital_flow.py` | 资金流向因子（AkShare） |
| `momentum/dragon_tiger.py` | 龙虎榜因子 |
| `momentum/sector_rotation.py` | 板块轮动因子 |
| `momentum/momentum_scorer.py` | 三路信号加权打分 |
| `momentum/risk_control.py` | 动量策略风控 |
| `tests/test_momentum.py` | 单元测试 |

## 4. 模块三：混合仓位管理

### 4.1 基础分配

| 市场状态 | 均值回归 | 动量追涨 |
|---------|---------|---------|
| 牛市（regime=bull） | 70% | 30% |
| 震荡（regime=neutral） | 85% | 15% |
| 熊市（regime=bear） | 95% | 5% |

### 4.2 动态调整逻辑

- 读取 `regime/regime_detector.py` 的市场状态
- 动量策略连续3天亏损 → 降低动量比例至最低5%
- 动量策略连续3天盈利 → 可提升至上限30%

### 4.3 文件

| 文件 | 职责 |
|------|------|
| `portfolio/hybrid_allocator.py` | 混合仓位分配器 |
| `tests/test_hybrid_allocator.py` | 单元测试 |

## 5. 实施顺序

1. **Phase 1**: 自动因子生成（gplearn）— 验证自动生成因子的价值
2. **Phase 2**: 动量追涨策略 — 独立开发，不干扰现有系统
3. **Phase 3**: 混合仓位管理 — 连接两个系统

## 6. 成功标准

- Phase 1: 自动生成因子中至少3个因子的 |IC| > 0.03，且与现有因子相关性 < 0.9
- Phase 2: 动量策略在回测中年化收益 > 15%，最大回撤 < 20%
- Phase 3: 混合策略夏普比率 > 单独均值回归策略
