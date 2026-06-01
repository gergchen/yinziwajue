# AStock Alpha Engine

> A 股量化因子研究系统 — 从数据到因子到组合再到执行的完整流水线

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)

---

## 目录

1. [系统概述](#1-系统概述)
2. [环境与安装](#2-环境与安装)
3. [数据源配置](#3-数据源配置)
4. [快速启动](#4-快速启动)
5. [一键全流程 run_allpy](#5-一键全流程-run_allpy)
6. [交互式仪表盘 Dashboard](#6-交互式仪表盘-dashboard)
7. [因子清单 20 个](#7-因子清单-20-个)
8. [模块详解](#8-模块详解)
9. [数据流架构](#9-数据流架构)
10. [验证与测试](#10-验证与测试)
11. [查询接口 Factor DB](#11-查询接口-factor-db)
12. [项目文件树](#12-项目文件树)
13. [常见问题](#13-常见问题)
14. [硬边界](#14-硬边界)

---

## 1. 系统概述

AStock Alpha Engine 是一个 **纯统计驱动的 A 股量化因子研究系统**，覆盖从原始数据到执行层的完整研究流水线：

```
数据 → 因子计算 → IC评估 → 因子筛选 → 回测 → 组合优化 → 执行模拟 → 报告/可视化
```

**核心原则：**

- ✅ 只做统计分析，**不做价格预测**
- ✅ 只回溯历史因子表现，**不给出买卖建议**
- ✅ 只使用真实数据，**不 AI 生成或填充数据**
- ✅ 全部可复现、可验证、可扩展

**六大核心能力：**

| 能力 | 说明 |
|------|------|
| 因子研究 | 20 个因子 + 注册器模式，一键批量计算 |
| 因子评估 | IC / RankIC / IC_IR / IC 衰减 / 分位数分析 / 健康度评分 |
| 市场状态 | 牛 / 熊 / 震荡 / 高波动 四态识别 + 因子轮动 |
| 组合构建 | TopN 选股 + 风险平价优化 + 市场状态调整 |
| 回测引擎 | 月度调仓、换手率估算、交易成本扣除、滚动前向验证 |
| 执行模拟 | 仓位限制、滑点、费率、执行成本分解 |

---

## 2. 环境与安装

### 2.1 系统要求

- Python 3.11+
- Windows / Linux / macOS

### 2.2 安装依赖

```bash
cd d:\claude\yinziwajue

# 核心依赖
pip install pandas numpy matplotlib duckdb

# 数据源（按需选装）
pip install akshare          # AkShare 数据源（推荐，无需 token）
pip install tushare           # Tushare Pro 数据源（需 token）

# 可视化仪表盘
pip install streamlit plotly networkx

# 通达信数据源（可选，零配置，速度最快）
pip install tdxrs

# 验证
pip install pytest
```

### 2.3 配置

编辑 `config.py` 中的全局参数：

```python
START_DATE = "20100101"       # 数据起始日期
END_DATE = "20251231"         # 数据截止日期
DATA_SOURCE = "akshare"       # 数据源: "akshare" | "tushare" | "tdxrs"
TOP_N = 30                    # 组合持仓数量
REBALANCE_FREQ = "M"          # 调仓频率: M=月, W=周, D=日
HOLDING_COST = 0.0003         # 单边交易成本 (3bp)
IC_THRESHOLD = 0.02           # 因子筛选 |IC| 阈值
BENCHMARK_INDEX = "000300.SH" # 基准指数
```

如使用 Tushare，需设置环境变量：

```bash
set TUSHARE_TOKEN=your_token_here
```

---

## 3. 数据源配置

系统支持三种数据源，按推荐程度排序。

### 3.1 AkShare（默认，推荐）

```python
# config.py
DATA_SOURCE = "akshare"
```

- 免费、无需 token
- 数据来自东方财富
- 适合日常研究
- 注意：AkShare 上游可能有反爬限制

### 3.2 Tushare Pro

```python
# config.py
DATA_SOURCE = "tushare"
```

- 专业数据，字段更全
- 需注册并获取 token：https://tushare.pro
- 设置环境变量 `TUSHARE_TOKEN`

### 3.3 tdxrs（零配置备用，已验证可用）

```bash
pip install tdxrs
```

通过通达信行情服务器获取数据，零配置无需 token，Rust 实现速度快。

```python
from tdxrs import TdxHqClient
client = TdxHqClient()

# 获取日线 OHLCV（单只股票，最多 500 条/次，支持分页）
df = client.get_security_bars_dataframe(9, 0, "000001", 0, 500)
# 参数: (category=9日线, market=0深圳/1上海, code, start, count)

# 获取实时行情
quotes = client.get_security_quotes_dataframe([
    (0, "000001"), (0, "000858"), (1, "600519")
])
# 返回: price, open, high, low, last_close, vol, amount, s_vol, b_vol ...

# 获取复权因子（全历史）
xdxr = client.get_xdxr_info(0, "000001")
# 返回: list[dict] 含 year/month/day, category(1=除权除息,2=送配股上市),
#       fenhong(分红), peigujia(配股价), songzhuangu(送转股)

# 获取财务数据
fin = client.get_finance_info_dataframe([(0, "000001"), (1, "600519")])
# 返回: zongguben(总股本), liutongguben(流通股本), jingzichan(净资产),
#       jinglirun(净利润), zhuyingshouru(主营收入), meigujingzichan(每股净资产),
#       industry(行业代码), province(省份代码)

# 获取股票列表（需分页）
stocks_sz = client.get_security_list(0)  # 深圳
stocks_sh = client.get_security_list(1)  # 上海
```

已验证能力：

| 接口 | 状态 |
|------|------|
| 日线 OHLCV (get_security_bars_dataframe) | ✅ |
| 实时行情 (get_security_quotes_dataframe) | ✅ 含 13 个字段 |
| 复权因子 (get_xdxr_info) | ✅ 78 条(平安银行)/44 条(茅台) |
| 财务数据 (get_finance_info_dataframe) | ✅ 11 个字段 |
| 股票列表 (get_security_list) | ✅ |
| 历史分页 (start 偏移) | ✅ |
| 数据返回速度 | ~1.3s/500 条/只 |

### 3.4 数据下载命令

```bash
# 下载全市场 A 股日线数据（约 5000 只）
python download_real_data.py

# 下载 50 只代表性股票（快速验证用）
python download_small_real_data.py
```

下载完成后数据缓存在 `data/raw/daily.parquet`。

---

## 4. 快速启动

### 4.1 一键全流程

```bash
python run_all.py
```

自动执行：数据加载 → 因子计算 → IC 评估 → 因子筛选 → 组合回测 → 存 DB → 出图 → 报告。

### 4.2 启动交互式仪表盘

```bash
streamlit run dashboard.py --server.headless true
```

浏览器打开 `http://localhost:8501/`。Dashboard 整合了全部下游模块（因子健康度、市场状态、因子轮动、组合优化、执行模拟），以 6 页交互式界面呈现。

### 4.3 运行验证

```bash
python verify.py
```

验证全部 14 项核心功能是否正常。

---

## 5. 一键全流程 (run_all.py)

### 5.1 用法

```bash
# 完整运行（下载 + 计算 + 报告）
python run_all.py

# 使用已有缓存数据（跳过下载）
python run_all.py --skip-download

# 单因子模式（快速测试）
python run_all.py --factor momentum_20

# 仅查看数据库摘要
python run_all.py --db-only

# 自定义持仓数
python run_all.py --top-n 50
```

### 5.2 流水线步骤

```
[1/7] 数据加载
  → 从 parquet 缓存或 API 加载日线数据
  → 计算收益列 (returns, next_return)

[2/7] 因子计算 + IC 评估
  → 批量计算 20 个因子
  → 计算每个因子的截面 Pearson IC 和 Spearman RankIC
  → 计算 IC 衰减曲线 (lag 1→10)

[3/7] 因子筛选
  → 保留 |IC| > 0.02 的因子
  → 无因子达标时自动取 Top3 |IC| 因子

[4/7] 组合回测
  → 多因子合成 (Z-score 标准化 + 等权)
  → TopN 等权持仓，月度调仓
  → 扣除交易成本，计算净值曲线
  → 输出 Sharpe / 年化 / 回撤 / 胜率

[5/7] 写入 Factor DB
  → 因子日频值 → factor_values 表
  → 因子指标 (IC, RankIC) → factor_metrics 表
  → 组合收益 → portfolio_returns 表

[6/7] 生成可视化
  → IC 柱状对比图 (factor_ic_bar.png)
  → IC 衰减曲线 (ic_decay_simple.png)
  → 净值曲线 (portfolio_equity_simple.png)

[7/7] 生成报告
  → reports/full_report.md （增强版报告含图表引用 + DB 状态）
```

### 5.3 输出产物

| 产物 | 路径 | 说明 |
|------|------|------|
| 数据缓存 | `data/raw/daily.parquet` | 日线 OHLCV 数据 |
| Factor DB | `data/factor_db.duckdb` | 因子值与指标数据库 |
| 图表 | `reports/charts/*.png` | IC 柱状图、衰减曲线、净值曲线 |
| 报告 | `reports/full_report.md` | 增强版全因子研究报告 |

---

## 6. 交互式仪表盘 (Dashboard)

### 6.1 启动

```bash
streamlit run dashboard.py --server.headless true
```

浏览器打开 `http://localhost:8501/`。

### 6.2 页面导航

| 页面 | 中文 | 功能 |
|------|------|------|
| **Dashboard** | 总览 | 市场状态 / 有效因子数 / 股票总数 / 数据范围 四指标卡；因子健康度排名表；市场状态分布饼图；当前状态因子权重 |
| **Factor Research** | 因子研究 | 20 因子全表 (IC/RankIC/健康度/状态)；IC 对比柱状图；健康度评分柱状图 |
| **Regime Detection** | 市场状态 | 当前状态高亮；历史状态时间轴；各状态最佳因子 Top3 |
| **Factor Graph** | 因子关系图 | 可调阈值的因子相关性网络图 (NetworkX)；因子相关矩阵热力图 |
| **Portfolio** | 组合管理 | 因子轮动选因子 → 风险平价权重 → 回测净值曲线 + Sharpe/年化/回撤 |
| **Execution** | 执行层 | 仓位限制调整后权重；执行成本分解条形图；总执行成本指标 |

### 6.3 语言切换

侧边栏 `Language / 语言` 选择器支持中英文一键切换，全部页面文案跟随。

---

## 7. 因子清单 (20 个)

所有因子公式锁定、可复现，纯 pandas/numpy 实现（无 scipy 依赖）。

### 7.1 动量因子 (Momentum)

| 因子名 | 公式 | 逻辑 |
|--------|------|------|
| `momentum_20` | `close.pct_change(20)` | 过去 20 日涨幅 |
| `momentum_60` | `close.pct_change(60)` | 过去 60 日涨幅 |
| `momentum_120` | `close.pct_change(120)` | 过去 120 日涨幅 |

### 7.2 波动率因子 (Volatility)

| 因子名 | 公式 | 逻辑 |
|--------|------|------|
| `volatility_20` | `returns.rolling(20).std()` | 20 日收益波动率 |
| `volatility_60` | `returns.rolling(60).std()` | 60 日收益波动率 |
| `ATR_20` | `TR.rolling(20).mean() / close` | 20 日平均真实波幅比率 |

### 7.3 流动性因子 (Liquidity)

| 因子名 | 公式 | 逻辑 |
|--------|------|------|
| `turnover_rate` | `vol / vol.rolling(20).mean()` | 成交量相对 20 日均值的比率 |
| `volume_ratio` | `vol / vol.rolling(5).mean()` | 成交量相对 5 日均值的比率 |
| `amount_change` | `amount.pct_change(5)` | 成交额 5 日变化率 |

### 7.4 趋势因子 (Trend)

| 因子名 | 公式 | 逻辑 |
|--------|------|------|
| `ma_gap_20_60` | `(MA20 - MA60) / MA60` | 20/60 日均线间距 |
| `price_above_ma60` | `close / MA60 - 1` | 价格相对 60 日均线的偏离度 |
| `trend_strength` | OLS 斜率 / 标准误 | 60 日线性趋势强度（纯 numpy 实现） |

### 7.5 效率因子 (Efficiency)

| 因子名 | 公式 | 逻辑 |
|--------|------|------|
| `efficiency_ratio` | `\|close - close[-20]\| / sum(\|returns\|, 20)` | 20 日价格效率比 |
| `up_efficiency` | `sum(pos_returns, 20) / sum(\|returns\|, 20)` | 20 日上涨效率 |
| `down_efficiency` | `sum(neg_returns, 20) / sum(\|returns\|, 20)` | 20 日下跌效率 |

### 7.6 补充因子 (Supplemental)

| 因子名 | 公式 | 逻辑 |
|--------|------|------|
| `high_low_ratio` | `mean((high-low)/close, 20)` | 20 日平均振幅 |
| `return_skew_20` | `returns.rolling(20).skew()` | 20 日收益偏度 |
| `price_reversal_5` | `-close.pct_change(5)` | 5 日反转（负值 = 反转信号） |
| `volume_trend` | `MA5(vol) / MA20(vol)` | 5/20 日均量比 |
| `ma_gap_5_20` | `(MA5 - MA20) / MA20` | 5/20 日均线间距 |

### 7.7 注册新因子

```python
from factors.base import register_factor, Factor

@register_factor
class MyFactor(Factor):
    name = "my_factor"
    description = "自定义因子"

    def compute(self, df: pd.DataFrame) -> pd.Series:
        # 输入: OHLCV DataFrame (含 ts_code, trade_date, open, high, low, close, vol, amount)
        # 返回: 与 df 索引对齐的因子值 Series
        return df["close"].pct_change(10) / df["vol"].rolling(10).mean()
```

保存后 `run_all.py` 和 `dashboard.py` 会自动发现新因子。

---

## 8. 模块详解

### 8.1 数据层 `data/`

| 文件 | 功能 |
|------|------|
| `download.py` | 从 AkShare / Tushare 下载 A 股日线，计算收益列，保存 parquet |
| `loader.py` | 统一的 parquet 加载接口，支持日期/股票筛选和内存缓存 |
| `storage.py` | 数据生命周期管理：存在性检查、元数据查询、DuckDB 导出 |
| `factor_db.py` | DuckDB 因子数据库（函数式接口，4 张表） |

### 8.2 因子层 `factors/`

| 文件 | 功能 |
|------|------|
| `base.py` | `Factor` 基类 + `@register_factor` 装饰器 + 全局注册表 `_registry` |
| `factory.py` | 延迟加载 + 因子工厂：`list_factors()`、`get_factor()`、`compute_all_factors()`、`factor_summary()` |
| `momentum.py` | 3 个动量因子 |
| `volatility.py` | 3 个波动率因子 |
| `liquidity.py` | 3 个流动性因子 |
| `trend.py` | 3 个趋势因子（纯 numpy OLS，无 scipy） |
| `efficiency.py` | 3 个效率 + 5 个补充因子（纯 pandas） |

### 8.3 评估层 `evaluation/`

| 文件 | 功能 |
|------|------|
| `ic.py` | `calc_ic()` Pearson IC / `calc_rank_ic()` Spearman RankIC / `calc_ic_by_date()` 逐日截面 IC / `calc_ic_summary()` 汇总统计 |
| `stability.py` | `rolling_ic()` 滚动窗口 IC / `ic_decay()` 因子对未来 1~N 日收益的 IC 衰减 / `factor_quantile_returns()` 分位数收益 / `factor_quantile_spread()` 多空收益差 |
| `metrics.py` | `sharpe_ratio()` / `max_drawdown()` / `annualized_return()` / `annualized_volatility()` / `win_rate()` / `calmar_ratio()` / `information_ratio()` / `portfolio_summary()` |
| `factor_health.py` | `FactorHealth` 类：`score()` = 40% 稳定性 + 30% 衰减 + 20% 一致性 + 10% 成本，归一化至 0-100 分 |

### 8.4 筛选层 `selection/`

| 文件 | 功能 |
|------|------|
| `filter.py` | `filter_by_ic()` 按 IC / IC_IR 阈值筛选；`rank_factors_by_ic_ir()` 按 |IC_IR| 排序 |
| `correlation.py` | `factor_correlation()` 计算相关矩阵；`find_highly_correlated_pairs()` 检测高相关对；`suggest_prune()` 基于 IC 排名的去冗余建议 |

### 8.5 组合层 `portfolio/`

| 文件 | 功能 |
|------|------|
| `builder.py` | `build_top_n()` 按因子排名选 TopN（等权）；`build_top_n_weighted()` 因子加权 |
| `rebalance.py` | `get_rebalance_dates()` 按 M/W/D 生成调仓日；`rebalance_portfolio()` 仅在调仓日执行选股 |
| `optimizer.py` | `PortfolioEngine` 类：`expected_returns()` 从 |IC| 推导预期收益；`covariance_matrix()` 协方差矩阵；`risk_parity()` 波动率倒数加权；`regime_adjust()` 按状态缩放权重；`build_portfolio()` 完整流程 |

### 8.6 回测层 `backtest/`

| 文件 | 功能 |
|------|------|
| `engine.py` | `run_backtest()` 单因子回测 / `run_multifactor_backtest()` 多因子合成回测，返回 equity/returns/holdings/summary/turnover |
| `transaction.py` | `apply_costs()` 扣除双向交易成本；`set_cost_rate()` 计算综合费率 |
| `walk_forward.py` | `WalkForwardEngine` 类：滑动窗口分割训练/测试集，计算 ic_train / ic_test / top30_return，检测 IC 漂移 |

### 8.7 市场状态 `regime/`

| 文件 | 功能 |
|------|------|
| `regime_detector.py` | `RegimeDetector.classify(df)` → 为每行分配 `bull` / `bear` / `sideways` / `high_vol`，基于 MA20/MA120 比值 + 波动率分位数 |
| `factor_rotation.py` | `FactorRotation.select_factors(current_state)` → 按当前状态选择适配因子类别（牛市→动量趋势，熊市→波动反转等），按 |IC| 分配权重 |

**状态识别逻辑：**

```
MA20 / MA120 > 1.02 且 20日收益 > 0  → bull (牛市)
MA20 / MA120 < 0.98 且 20日收益 < 0  → bear (熊市)
20日波动率 > 80% 分位数               → high_vol (高波动)
其他                                  → sideways (震荡)
```

**因子轮动策略：**

| 市场状态 | 偏好因子类别 |
|----------|-------------|
| 牛市 | 动量、趋势 |
| 熊市 | 波动、反转 |
| 震荡 | 效率、均值回复 |
| 高波动 | 流动性、风险 |

### 8.8 执行层 `execution/`

| 文件 | 功能 |
|------|------|
| `executor.py` | `Executor.execute(weights, last_prices)` 执行模拟编排，返回 `{weights, exec_prices, costs, total_cost}` |
| `cost_model.py` | `CostModel`：费率 0.1% + 滑点 0.1%，`adjust_price()` 买卖方向调整，`cost()` 单笔成本 |
| `position_manager.py` | `PositionManager.enforce_limits(weights)`：单只 max_weight=20%，截断后重新归一化 |

### 8.9 可视化 `visualization/`

| 文件 | 功能 |
|------|------|
| `plots.py` | 6 个高级函数：`plot_ic_heatmap()` / `plot_rolling_ic()` / `plot_decay_curve()` / `plot_equity_curve()` / `plot_correlation_heatmap()` / `generate_all_charts()` + 4 个简洁版供 run_all.py 调用 |
| `factor_graph.py` | `FactorGraph` 类：`build_graph()` 构建 NetworkX 图（节点按 |IC| 缩放，边按 |corr| 着色），`plot_graph()` 渲染保存 |

### 8.10 报告 `report/generator.py`

| 函数 | 输出 |
|------|------|
| `generate_factor_report()` | 单因子研究报告 `reports/factor_{name}.md` |
| `generate_full_report()` | 全因子对比报告 `reports/full_report.md` |
| `generate_simple_report()` | run_all.py 用简易版报告 |
| `generate_enhanced_report()` | 增强版报告（含图表引用路径 + Factor DB 信息 + 运行耗时） |

### 8.11 数据库 `db/factor_db.py`

DuckDB 封装的类式接口，3 张表：

| 方法 | 功能 |
|------|------|
| `FactorDB()` | 连接数据库（自动创建目录和表） |
| `save_factor_values(df, name)` | 存储因子日频值 (date, ticker, value) |
| `save_factor_metrics(dict)` | 存储因子指标 (ic, rank_ic, sharpe, max_dd) |
| `save_portfolio_returns(df, name)` | 存储组合日收益 (daily_return, cum_return) |
| `query_factor(name)` | 按因子名查历史值 |
| `query_factor_metrics(name)` | 按因子名查指标 |
| `query_portfolio(name)` | 按组合名查收益 |
| `get_table_stats()` | 各表行数统计 |
| `close()` | 关闭连接 |

---

## 9. 数据流架构

```
 ┌────────────────────────────────────────────────────────────┐
 │                    数据层 (data/)                            │
 │  download.py ──→ loader.py ──→ storage.py                   │
 │  (AkShare/Tushare/tdxrs)    (parquet缓存)    (DuckDB)      │
 └──────────────────────┬─────────────────────────────────────┘
                        ↓
 ┌────────────────────────────────────────────────────────────┐
 │                    因子层 (factors/)                         │
 │  base.py → _registry → factory.py → 20个因子列追加到 df     │
 │  每个因子: factor.compute(df) → pd.Series                   │
 └──────────────────────┬─────────────────────────────────────┘
                        ↓
 ┌────────────────────────────────────────────────────────────┐
 │                    评估层 (evaluation/)                      │
 │  ic.py: Pearson IC / Spearman RankIC / 逐日IC              │
 │  stability.py: 滚动IC / IC衰减 / 分位数收益 / 多空差        │
 │  factor_health.py: 健康度评分 (40%稳定+30%衰减+20%一致+10%成本)│
 │  metrics.py: Sharpe / 回撤 / 年化 / 胜率 / Calmar / 信息比  │
 └──────────────────────┬─────────────────────────────────────┘
                        ↓
 ┌────────────────────────────────────────────────────────────┐
 │                    市场状态 (regime/)                        │
 │  regime_detector.py: MA20/MA120 + 波动率 → 四态分类         │
 │  factor_rotation.py: 按状态选因子类别 + 按|IC|分配权重       │
 └──────────────────────┬─────────────────────────────────────┘
                        ↓
 ┌────────────────────────────────────────────────────────────┐
 │                    组合层 (portfolio/)                       │
 │  builder.py: TopN 等权/因子加权选股                          │
 │  optimizer.py: 风险平价 + 状态调整 (牛x1.2/熊x0.8/高波x0.7) │
 │  rebalance.py: 月度调仓日期 + 调仓执行                       │
 └──────────────────────┬─────────────────────────────────────┘
                        ↓
 ┌────────────────────────────────────────────────────────────┐
 │                    回测层 (backtest/)                        │
 │  engine.py: 调仓→持仓→收益→成本→净值→摘要                  │
 │  transaction.py: returns - turnover × cost_rate × 2         │
 │  walk_forward.py: 滚动窗口 ic_train/ic_test 漂移检测         │
 └──────────────────────┬─────────────────────────────────────┘
                        ↓
 ┌────────────────────────────────────────────────────────────┐
 │                    执行层 (execution/)                       │
 │  position_manager.py: max_weight=20% 截断+重归一化          │
 │  cost_model.py: 费率0.1% + 滑点0.1%                         │
 │  executor.py: 整合成本+仓位 → 输出执行计划                   │
 └──────────────────────┬─────────────────────────────────────┘
                        ↓
            ┌──────────────────────────┐
            │       输出层               │
            │  report/generator.py      │
            │  visualization/plots.py   │
            │  db/factor_db.py          │
            │  dashboard.py             │
            └──────────────────────────┘
```

---

## 10. 验证与测试

### 10.1 快速验证

```bash
python verify.py
```

14 项合成数据测试覆盖：

| 编号 | 测试项 | 说明 |
|------|--------|------|
| 01 | 模块导入 | 所有核心模块可正常导入 |
| 02 | 因子注册 | 20 个因子全部注册到注册表 |
| 03 | IC 计算 | 截面 Pearson IC 正常计算 |
| 04 | RankIC 计算 | Spearman Rank IC 正常计算 |
| 05 | IC 衰减 | 1-10 日衰减曲线输出 |
| 06 | 分位数收益 | 5 组分位数分组正常 |
| 07 | 回测引擎 | TopN 回测返回净值/持仓/指标 |
| 08 | 因子筛选 | |IC|>0.02 阈值筛选正常 |
| 09 | 多因子回测 | Z-score 多因子合成正常 |
| 10 | 报告生成 | Markdown 报告输出 |
| 11 | 因子相关性 | 相关矩阵计算正常 |
| 12 | 指标计算 | Sharpe/回撤/年化/胜率/Calmar 全部正常 |
| 13 | Factor DB | DuckDB 表创建 + 读写正常 |
| 14 | IC 汇总 | IC 均值/标准差/IC_IR/正收益占比正常 |

### 10.2 验证通过标准

全部 14 项测试无报错即通过。

---

## 11. 查询接口 (Factor DB)

```python
from db.factor_db import FactorDB

# 连接数据库
db = FactorDB()

# 查询因子日频值
df = db.query_factor("momentum_20")
# → DataFrame(date, ticker, factor_name, value)

# 查询因子指标
metrics = db.query_factor_metrics()
# → DataFrame(factor_name, ic, rank_ic, sharpe, max_dd, turnover, created_at)

# 查询单个因子
m = db.query_factor_metrics("momentum_20")

# 查询组合收益
pr = db.query_portfolio("top30_composite")
# → DataFrame(date, portfolio_name, daily_return, cum_return, created_at)

# 数据库统计
stats = db.get_table_stats()
# → {"factor_values": N, "factor_metrics": N, "portfolio_returns": N}

db.close()

# 或使用上下文管理器
with FactorDB() as db:
    df = db.query_factor("momentum_20")
```

---

## 12. 项目文件树

```
d:\claude\yinziwajue\
├── config.py                   # 全局配置
├── dashboard.py                # Streamlit 仪表盘 (6 页)
├── run_all.py                  # 一键全流程流水线 (7 步)
├── verify.py                   # 综合验证脚本 (14 项)
├── download_real_data.py       # 全市场数据下载
├── download_small_real_data.py # 50只股票快速下载
├── README.md                   # 本文件
│
├── data/                       # 数据层
│   ├── download.py             # AkShare / Tushare 下载
│   ├── loader.py               # parquet → DataFrame
│   ├── storage.py              # 存储管理
│   └── factor_db.py            # DuckDB (函数式接口)
│
├── factors/                    # 因子层 (20 个)
│   ├── base.py                 # Factor 基类 + @register_factor
│   ├── factory.py              # 工厂 + 延迟加载
│   ├── momentum.py             # 3 个动量
│   ├── volatility.py           # 3 个波动率
│   ├── liquidity.py            # 3 个流动性
│   ├── trend.py                # 3 个趋势 (纯 numpy)
│   └── efficiency.py           # 3 个效率 + 5 个补充 (纯 pandas)
│
├── evaluation/                 # 评估层
│   ├── ic.py                   # IC / RankIC 计算
│   ├── stability.py            # 滚动IC / 衰减 / 分位数
│   ├── metrics.py              # 组合指标
│   └── factor_health.py        # 因子健康度评分 (0-100)
│
├── selection/                  # 筛选层
│   ├── filter.py               # IC 阈值筛选
│   └── correlation.py          # 相关性分析 + 去冗余
│
├── portfolio/                  # 组合层
│   ├── builder.py              # TopN 选股
│   ├── rebalance.py            # 调仓逻辑
│   └── optimizer.py            # 风险平价优化
│
├── backtest/                   # 回测层
│   ├── engine.py               # 单/多因子回测引擎
│   ├── transaction.py          # 交易成本 (佣金 + 滑点)
│   └── walk_forward.py         # 滚动前向验证
│
├── regime/                     # 市场状态
│   ├── regime_detector.py      # 四态分类器
│   └── factor_rotation.py      # 因子轮动
│
├── execution/                  # 执行层
│   ├── executor.py             # 执行编排
│   ├── cost_model.py           # 费率 + 滑点
│   └── position_manager.py     # 仓位限制
│
├── visualization/              # 可视化
│   ├── plots.py                # Matplotlib 图表 (6 类)
│   └── factor_graph.py         # NetworkX 网络图
│
├── report/                     # 报告
│   └── generator.py            # Markdown 报告
│
└── db/                         # 数据库
    └── factor_db.py            # DuckDB 类式接口 (3 表)
```

---

## 13. 常见问题

### Q: 运行 `run_all.py` 报错 `No module named 'akshare'`

```bash
pip install akshare
```

或在 `config.py` 中将 `DATA_SOURCE` 改为 `"tushare"`。

### Q: Streamlit Dashboard 启动报错

```bash
pip install streamlit plotly networkx
streamlit run dashboard.py --server.headless true
```

### Q: 数据下载很慢

- 首次下载全市场约 5000 只股票，耗时较长是正常现象
- 之后用 `--skip-download` 复用缓存即可
- 使用 `download_small_real_data.py` 只下载 50 只代表性股票快速测试
- 使用 tdxrs 数据源无需下载（直接从通达信实时获取）

### Q: 因子值为 NaN

- 因子计算需要足够的历史窗口（momentum_120 需要 120 个交易日）
- 新股上市初期因子值为 NaN 是正常现象
- 系统会自动 dropna

### Q: 如何添加新因子？

```python
from factors.base import register_factor, Factor

@register_factor
class MyFactor(Factor):
    name = "my_new_factor"
    description = "我的新因子"

    def compute(self, df):
        return df["close"].pct_change(10)
```

保存到 `factors/` 下的任意 `.py` 文件中。`run_all.py` 和 `dashboard.py` 会自动发现。

### Q: 因子健康度评分范围？

0-100 分。60 分以上视为"有效"因子，60 分以下视为"无效"。

---

## 14. 硬边界

### ❌ 严格禁止

- **预测涨跌** — 本系统不输出任何涨跌预测
- **推荐股票** — 本系统不提供个股推荐
- **编造数据** — 所有数据来源于 AkShare / Tushare / tdxrs
- **AI 补数据** — 不允许 AI 猜测 / 填充缺失行情
- **使用新闻情绪直接交易** — V1 仅使用量价数据
- **多市场扩展** — V1 仅限于 A 股
- **高频交易** — 最低调仓频率为日频

### ✅ 允许 AI 做的事

- 因子公式生成（必须可回测）
- 因子解释（基于 IC 结果）
- 代码生成（Pandas / Python）
- 因子结构优化建议

### AI 输出强制约束

```
所有 AI 输出必须满足: 可计算 + 可回测 + 有数据依赖
```

---

## 许可证

MIT License

---

*本报告由 AStock Alpha Engine 自动生成，不构成任何投资建议。因子历史表现不代表未来收益。*
