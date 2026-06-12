import sys
sys.stdout.reconfigure(encoding="utf-8")

spec = """# 消息面因子系统设计

> 日期: 2026-06-08
> 状态: 已批准 (A+B+C全链路)
> 作者: Codex + 用户

## 1. 目标

为A股短线因子交易系统添加消息面因子，解决三个问题:
- A: 减持/ST/退市/违规公告的股票自动排除（黑名单）
- B: 利好/利空公告影响选股权重（情感评分）
- C: 大宗交易异动作为机构动向信号

## 2. 架构

### 2.1 数据层

| 数据源 | 接口 | 更新频率 | 存储 |
|--------|------|---------|------|
| 全市场公告 | akshare stock_notice_report | 每日 | data/announcements.parquet |
| 大宗交易 | akshare stock_dzjy_mrtj | 每日 | data/block_trades.parquet |
| CCTV宏观新闻 | 已有 news_cctv.parquet | 已有 | data/raw/news_cctv.parquet |

### 2.2 因子层

#### P0: announcement_filter (黑名单因子)
- 类型: 二元过滤因子 (0=安全, 1=风险)
- 数据: stock_notice_report
- 规则:
  - 关键词匹配: 减持/质押/违规/立案/退市/风险警示/ST
  - 时间窗口: 公告后30天内有效
  - 输出: 风险标记 + 公告类型
- 集成: 选股前预过滤，黑名单股票不进入因子评分

#### P1: news_sentiment (情感因子)
- 类型: 连续因子 (-1到+1)
- 数据: stock_notice_report + news_cctv.parquet
- 规则:
  - 利好关键词: 预增/增长/中标/签约/回购/增持/分红/超预期
  - 利空关键词: 预减/亏损/减持/质押/处罚/退市/被ST
  - 个股公告权重: 1.0
  - 宏观新闻权重: 0.3 (行业相关时)
- 输出: sentiment_score per stock per day

#### P2: block_trade_signal (大宗交易因子)
- 类型: 连续因子 (-1到+1)
- 数据: stock_dzjy_mrtj
- 规则:
  - 折价率 > 5% → 卖压信号 (-)
  - 溢价率 > 2% → 买方看好 (+)
  - 成交额/流通市值 > 1% → 异动信号
  - 连续3天大宗交易 → 机构建仓 (+)
- 输出: block_signal per stock per day

### 2.3 集成层

选股流程修改:
1. 加载数据 (含公告/大宗交易)
2. 计算所有因子 (含消息面因子)
3. 黑名单过滤 (announcement_filter=1 的股票排除)
4. 情感权重调整 (news_sentiment 影响 composite_score)
5. 大宗交易信号 (block_trade_signal 纳入评分)
6. 输出TopN

## 3. 文件结构

```
factors/
  news_sentiment.py       # P1: 情感因子 + P0: 黑名单
  block_trade.py          # P2: 大宗交易因子
data_pipeline.py          # 新增: 公告数据下载 + 大宗交易下载
generate_signal.py        # 修改: 加入黑名单过滤
auto_ths_trade.py         # 修改: 加入黑名单过滤
config.py                 # 新增: 黑名单关键词配置
```

## 4. 测试策略

### P0 黑名单测试
- 输入: 包含减持公告的股票 → 输出: 被排除
- 输入: 无风险公告的股票 → 输出: 正常通过
- 边界: 公告30天后自动解除

### P1 情感因子测试
- 输入: 预增公告 → 输出: sentiment > 0
- 输入: 减持公告 → 输出: sentiment < 0
- 输入: 无公告 → 输出: sentiment = 0

### P2 大宗交易测试
- 输入: 折价8%大宗交易 → 输出: block_signal < 0
- 输入: 溢价3%大宗交易 → 输出: block_signal > 0

## 5. 验收标准

- [ ] 减持公告股票自动排除 (002749不再入选)
- [ ] 情感因子IC > 0.01 (30天滚动)
- [ ] 大宗交易因子IC > 0.005
- [ ] 全链路端到端测试通过
- [ ] 计划任务每天自动更新公告数据
"""

path = r"d:\claude\yinziwajue\docs\superpowers\specs\2026-06-08-news-sentiment-factor-design.md"
with open(path, "w", encoding="utf-8") as f:
    f.write(spec)
print(f"Design spec written: {path}")
