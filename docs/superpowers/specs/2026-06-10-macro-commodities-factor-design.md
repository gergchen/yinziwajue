# 大宗商品宏观因子模块 设计文档

> 日期: 2026-06-10
> 状态: Draft
> 作者: Codex + 用户

## 1. 背景与目标

当前系统因子全部基于 A 股个股技术面 + 国内新闻情绪 + S&P 500 动量。
缺乏大宗商品/能源/航运等宏观数据，而这些数据对市场大方向至关重要。

**目标**: 新增大宗商品宏观因子模块，作为择时信号叠加到现有系统。

## 2. 数据源

全部使用 AKShare（免费、已安装、无需 API Key）。

| 品种 | 接口 | 符号 | 频率 |
|------|------|------|------|
| WTI 原油 | utures_foreign_hist | CL | 日线 |
| 天然气 | utures_foreign_hist | NG | 日线 |
| COMEX 黄金 | utures_foreign_hist | GC | 日线 |
| COMEX 白银 | utures_foreign_hist | SI | 日线 |
| COMEX 铜 | utures_foreign_hist | HG | 日线 |
| EIA 原油库存 | macro_usa_eia_crude_rate | - | 周频 |
| BDI 航运指数 | macro_shipping_bdi | - | 日线 |
| 中国大宗商品指数 | macro_china_commodity_price_index | - | 日线 |
| 中国能源指数 | macro_china_energy_index | - | 日线 |

数据缓存: data/raw/ 下，每品种一个 parquet 文件。

## 3. 因子设计

### 3.1 价格动量因子 (5个品种 × 3周期 = 15个)

| 因子名 | 计算方式 | 方向 | 说明 |
|--------|---------|------|------|
| {symbol}_mom_5 | close.pct_change(5) | long | 5日动量 |
| {symbol}_mom_20 | close.pct_change(20) | long | 20日动量 |
| {symbol}_mom_60 | close.pct_change(60) | long | 60日动量 |

品种: wti, 
atgas, gold, silver, copper

### 3.2 波动率因子 (5个品种)

| 因子名 | 计算方式 | 方向 | 说明 |
|--------|---------|------|------|
| {symbol}_vol_20 | eturns.rolling(20).std() | short | 20日波动率 |

### 3.3 EIA 库存意外因子 (1个)

| 因子名 | 计算方式 | 方向 | 说明 |
|--------|---------|------|------|
| ia_surprise | (实际值 - 预测值) / abs(预测值) | short | 库存超预期增加=看空油价 |

### 3.4 BDI 航运因子 (2个)

| 因子名 | 计算方式 | 方向 | 说明 |
|--------|---------|------|------|
| di_mom_20 | BDI 20日变化率 | long | 航运需求动量 |
| di_mom_60 | BDI 60日变化率 | long | 中期航运趋势 |

### 3.5 中国商品指数因子 (4个)

| 因子名 | 计算方式 | 方向 | 说明 |
|--------|---------|------|------|
| cn_commodity_mom_20 | 大宗商品指数20日变化率 | long | 国内商品趋势 |
| cn_commodity_mom_60 | 大宗商品指数60日变化率 | long | 中期趋势 |
| cn_energy_mom_20 | 能源指数20日变化率 | long | 能源板块领先 |
| cn_energy_mom_60 | 能源指数60日变化率 | long | 中期能源趋势 |

### 3.6 跨品种信号 (2个)

| 因子名 | 计算方式 | 方向 | 说明 |
|--------|---------|------|------|
| gold_copper_ratio | gold_mom_20 / copper_mom_20 | short | 金铜比↑=避险↑=看空 |
| oil_gold_corr | 60日滚动相关系数 | - | 相关性突变= regime 切换 |

**因子总计: 28个**

## 4. 架构设计

### 4.1 模块结构

`
factors/macro_commodities.py    ← 因子计算主模块
data/download_macro.py          ← 数据下载模块
tests/test_macro_commodities.py ← 单元测试
`

### 4.2 集成方式

遵循 global_alpha.py 的模式（非 factory 注册，因为是宏观因子不是个股因子）：

`
data/download_macro.py::download_macro_data()
  → 下载并缓存 parquet

factors/macro_commodities.py::compute_macro_factors(df)
  → 加载缓存数据 → 计算因子 → 按 trade_date 合并到 A 股 df

factor_calculator.py / config.py
  → 新增 MACRO_COMMODITY_FACTORS 配置
`

### 4.3 数据对齐

- 外盘交易日 ≠ A 股交易日 → 按 trade_date merge + forward-fill
- EIA 周频数据 → 展开为日频（每周数据延续到下周发布前）
- 缺失值 → 不填充（保持 NaN，让因子系统自然处理）

## 5. 配置

`python
# config.py 新增
MACRO_COMMODITY_FACTORS = {
    # 价格动量
    'wti_mom_20':       {'direction': 'long',  'weight': 0.8, 'category': 'macro_energy'},
    'natgas_mom_20':    {'direction': 'long',  'weight': 0.6, 'category': 'macro_energy'},
    'gold_mom_20':      {'direction': 'long',  'weight': 0.7, 'category': 'macro_metals'},
    'copper_mom_20':    {'direction': 'long',  'weight': 0.8, 'category': 'macro_metals'},
    # EIA
    'eia_surprise':     {'direction': 'short', 'weight': 0.7, 'category': 'macro_energy'},
    # BDI
    'bdi_mom_20':       {'direction': 'long',  'weight': 0.6, 'category': 'macro_shipping'},
    # 中国指数
    'cn_commodity_mom_20': {'direction': 'long', 'weight': 0.5, 'category': 'macro_cn'},
    'cn_energy_mom_20':    {'direction': 'long', 'weight': 0.5, 'category': 'macro_cn'},
    # 跨品种
    'gold_copper_ratio':   {'direction': 'short', 'weight': 0.6, 'category': 'macro_cross'},
}
`

## 6. 风险与注意事项

1. **数据延迟**: 外盘数据 T+1，EIA 数据 T+1~T+2，实盘需注意时效
2. **前视偏差**: 严格使用 shift(1) 或 merge_asof 避免未来数据泄露
3. **因子冗余**: 部分品种高度相关（如 gold/silver），后续需做相关性筛选
4. **缓存更新**: 每日运行 download_macro.py 更新数据，失败时不阻塞主流程
