# 方案A：固定双时段自适应交易

## 目标
根据市场状态（Regime）自动选择早上开盘或收盘前执行交易，牛市追动量，震荡/熊市等确认。

## 核心逻辑

```
9:25  RegimeDetector运行 → 判断今日市场状态
      ├─ 牛市/反弹 → 信号已生成 → 9:30直接下单（追动量）
      └─ 震荡/熊市 → 暂不执行，等收盘

14:30 如果早上没执行 → 重新算信号 → 14:50下单（等确认）
```

## Regime到执行时机映射

| Regime | 早上执行 | 收盘执行 | 仓位系数 |
|--------|---------|---------|---------|
| 牛市   | ✅ 9:30 | ❌      | 100%    |
| 反弹   | ✅ 9:30 | ❌      | 80%     |
| 震荡   | ❌      | ✈️ 14:50 | 50%     |
| 熊市   | ❌      | ✈️ 14:50 | 30%     |

## 需要修改的文件

### 1. `generate_signal.py`
- 加 `--session morning` / `--session afternoon` 参数
- morning模式：用前一天数据计算因子
- afternoon模式：用当天数据计算因子（当前逻辑）
- 两模式都输出 `reports/latest_signal.json`，但标记 session 类型

### 2. `paper_execute.py`
- 加 `--session morning` / `--session afternoon` 参数
- morning模式：读取signal，检查regime，如果regime是牛市/反弹则执行，否则跳过
- afternoon模式：如果今天早上已执行则跳过，否则执行
- 写入 `data/trade_state.json` 记录今日是否已执行

### 3. 定时任务调整

| 时间 | 任务 | 命令 |
|------|------|------|
| 9:25 | StockSignalMorning | `python generate_signal.py --session morning` |
| 9:30 | StockTradeMorning | `python paper_execute.py --session morning --execute` |
| 14:30 | StockSignalAfternoon | `python generate_signal.py --session afternoon` |
| 14:50 | StockTradeAfternoon | `python paper_execute.py --session afternoon --execute` |
| 15:05 | StockDataUpdate | 不变 |
| 15:05 | StockNewsUpdate | 不变 |
| 15:25 | StockDailyReview | 不变 |

### 4. `trade_state.json` 状态文件

```json
{
  "date": "2026-06-09",
  "morning_executed": false,
  "afternoon_executed": false,
  "regime": "bull",
  "session_used": null
}
```

## 验证标准

1. 单元测试：8个测试覆盖 morning/afternoon 两种模式
2. 集成测试：模拟牛市regime确认早上执行、震荡regime确认收盘执行
3. 定时任务：7个任务全部Ready
4. 真实运行：`python paper_execute.py --session morning` 输出regime判断
