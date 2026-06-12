# A股因子交易系统 — 当前状态

> 最后更新: 2026-06-09

## 系统概述

短线因子交易系统，58个因子，双时段自适应执行，模拟盘运行中。

## 核心架构

```
TDX(bulk) → 三源投票修正(腾讯+新浪+东财) → 增量因子(~8min) → 信号生成 → 交易执行 → 复盘
```

## 定时任务链（9个，全部Ready）

| 时间 | 任务 | 内容 |
|------|------|------|
| 09:25 | StockSignalMorning | 用昨天缓存信号 |
| 09:30 | StockTradeMorning | 牛市/反弹→执行 |
| 15:05 | StockDataUpdate | TDX+三源修正close |
| 15:05 | StockNewsUpdate | 公告+大宗+CCTV新闻 |
| 15:10 | StockRebuildCache | 增量因子(~8min) |
| 15:20 | StockSignalAfternoon | 修正后信号 |
| 15:25 | StockTradeAfternoon | 执行交易 |
| 15:35 | StockDailyReview | 复盘 |
| 15:40 | StockFactorAttribution | 因子归因分析 |

## 双时段自适应逻辑

| Regime | 早上执行 | 收盘执行 | 仓位 |
|--------|---------|---------|------|
| 牛市 | ✅ 09:30 | ❌ | 100% |
| 反弹 | ✅ 09:30 | ❌ | 80% |
| 震荡 | ❌ 跳过 | ✈️ 14:50 | 50% |
| 熊市 | ❌ 跳过 | ✈️ 14:50 | 30% |

## 当前持仓（6/8建仓）

| 代码 | 名称 | 股数 | 成本 | 现价 | 盈亏 |
|------|------|------|------|------|------|
| 300831 | 派瑞股份 | 1600 | 20.92 | 20.92 | 0 |
| 000608 | 阳光股份 | 5600 | 6.00 | 5.82 | -1,008 |
| 301528 | 多浦乐 | 300 | 92.15 | 90.11 | -612 |
| 603823 | 百合花 | 1000 | 32.17 | 32.58 | +410 |
| 603078 | 江化微 | 700 | 44.58 | 42.84 | -1,218 |

- 总资产: 170,000
- 现金: 11,907
- 累计盈亏: -2,428

## 关键文件

| 文件 | 用途 |
|------|------|
| `config.py` | 系统配置（因子、风控、黑名单） |
| `generate_signal.py` | 信号生成 |
| `paper_execute.py` | 模拟交易执行 |
| `update_data.py` | 数据更新+三源修正 |
| `rebuild_factor_cache.py` | 增量因子更新 |
| `fix_close_prices.py` | 三源投票收盘价修正 |
| `daily_review.py` | 每日复盘 |
| `factor_attribution.py` | 因子归因分析 |
| `dual_session.py` | 双时段自适应逻辑 |
| `dashboard_data.py` | 仪表盘数据采集 |
| `system_dashboard.py` | Streamlit仪表盘 |
| `paper_account.json` | 模拟账户状态 |
| `reports/latest_signal.json` | 最新信号 |

## 数据文件

| 文件 | 大小 | 说明 |
|------|------|------|
| `data/raw/daily.parquet` | 144MB | 日线行情（三源修正后） |
| `data/cache/daily_full_factors.parquet` | 1720MB | 因子缓存 |
| `data/announcements.parquet` | 2.1MB | 公告数据 |
| `data/block_trades.parquet` | 0.0MB | 大宗交易 |
| `data/raw/news_cctv.parquet` | 17.2MB | CCTV新闻 |

## 仪表盘

- 地址: http://localhost:8502
- 启动: `streamlit run system_dashboard.py --server.port 8502`
- 功能: KPI卡片、测试详情、数据层、定时任务、数据流、模拟账户

## 已完成的优化

1. ✅ 数据管道改造：TDX → 三源投票修正
2. ✅ 增量因子更新：200天窗口，~8分钟
3. ✅ 双时段自适应：根据Regime选择执行时机
4. ✅ 消息面因子：黑名单+情绪+大宗交易
5. ✅ 定时任务清理：删除7个空壳，保留9个有效
6. ✅ 可视化仪表盘：实时盈亏、数据新鲜度、任务状态
7. ✅ 因子归因分析：每天自动输出因子贡献

## 待优化

1. 因子IC衰减监控 — 连续N天IC<0自动降权
2. 组合暴露分析 — 行业集中度、因子暴露分散度
3. 交易日志归因 — 记录每笔买入的因子贡献
4. 东财API修复 — 当前网络不可达，已降级为双源

## 恢复上下文

新对话时说："继续上次的工作，参考 SYSTEM_STATE.md"
