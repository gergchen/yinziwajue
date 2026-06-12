# 实盘改造最终路线图

## 1. 最终结论

当前项目不适合作为生产交易系统上线。
更准确地说，当前不是"风险偏高的交易系统"，而是"交易执行链路本身还未完整上线"。

结论依据：
- 当前运行进程中没有 `RealtimeMonitor`
- 当前运行进程中没有 `stop_loss_monitor`
- 当前运行进程中没有 `paper_execute`
- 当前系统更接近：API + Bot + Dashboard 在运行，但交易主链路并未稳定接入

因此，任何基于"这个系统已经在跑模拟盘"的后续推断，都需要先区分两件事：
1. 账户文件 `paper_account.json` 中确实记录了交易；
2. 但这些交易并不等于一套稳定、可靠、可复现的执行链路已在工作。

---

## 2. 已确认事实

### 2.1 因子与策略层

- 当前 `reports/latest_signal.json` 的主要驱动因子包括：
  - `mean_reversion_20`
  - `rev_3`
  - `rev_5`
  - `rsi_14`
  - `down_efficiency`
- 因子权重来源存在多源问题：
  - `config.py` 中 `BUY_FACTORS`
  - `reports/dynamic_factor_weights.json`
  - `generate_signal.py` 中动态加载逻辑
- `backtest_results.json` 显示：
  - `new_return = 27.77`
  - `old_return = 243.29`
- 这说明策略演进过程存在显著回归，不适合直接作为实盘升级依据。

### 2.2 执行层

- `paper_execute.py` 使用 `reports/latest_signal.json` 的 `close` 字段作为执行参考价。
- 这意味着：
  - 执行层可能基于过时价格决策
  - 一旦信号日期与执行日期不同，价格错位风险会直接放大
- 同时当前信号缺少强制 TTL 校验，无法自动阻止过期信号进入执行层。

### 2.3 止损层

- `config.py` 定义了 `-5%` 止损和 `+15%` 止盈。
- 但 `paper_trades.jsonl` 显示 `300831` 在亏 `17.93%` 才被执行卖出。
- 这说明：
  - 止损规则存在
  - 但并未在盘中被及时执行
- 另外 `StockStopLoss_0930` 等计划任务确实已经注册，`Next Run Time` 为 `2026/6/10 9:30:00`，但 `Last Run Time` 仍停留在 `1999/11/30 0:00:00`。
- 更关键的是，这些任务的 `LogonType` 是 `InteractiveToken`，在没有交互式登录会话时可能静默不执行。

### 2.4 Regime / 仓位规则

- 信号层和执行层使用了两套不同规则：
  - `config.py` / `generate_signal.py` 使用 `REGIME_RULES`
  - `paper_execute.py` 使用 `dual_session.py` 的 `REGIME_CONFIG`
- 具体表现：
  - `REGIME_RULES` 中存在 `sideways`
  - `REGIME_CONFIG` 中存在 `shock`
  - 两者命名和仓位系数不一致
- 结果是：信号层和执行层可能对同一个市场状态做出不同仓位决策。

### 2.5 服务层

- `auto_start_services.ps1` 启动了四项服务：
  - StockAPI
  - RealtimeMonitor
  - FeishuBot
  - Dashboard
- 但项目根目录不存在 `realtime_monitor.py`。
- 实际文件位于：
  - `archive/old_frontends/realtime_monitor.py`
- 当前看护脚本在持续尝试启动一个错误入口，这是服务层长期不稳定的重要根因。

### 2.6 安全配置

- `feishu_bot.py` 和 `feishu_push.py` 中硬编码了 `MIMO_API_KEY`。
- 这会导致：
  - 密钥泄露风险上升
  - 环境切换困难
  - 凭证轮换成本变高

---

## 3. 被纠正的两处关键表述

### 3.1 第一处

- 原表述：止损从未被 schtasks 调度
- 修正后：止损任务已注册，但截至核验时尚未实际执行；且 `InteractiveToken` 调度方式存在静默跳过风险

### 3.2 第二处

- 原表述：系统是风险偏高的交易系统
- 修正后：当前系统更准确地说是"交易执行链路尚未完整上线"

---

## 4. 核心耦合链路

这不是 6 个独立问题，而是一条阻塞链。

阻塞链如下：

`RealtimeMonitor 路径错误`
  -> `没有稳定实时行情源`
    -> `paper_execute 退化为使用信号中的 close`
      -> `stop_loss_monitor 缺乏稳定执行环境`
        -> `止损 / 执行链路整体失效`

因此，修复顺序不能按"哪个更重要"简单排列，而应按"哪个是后续修复的前置依赖"排列。

结论：
- 如果不先修服务入口与实时行情接入
- 那么后续的 regime 统一、止损升级、压测验证都会失效

---

## 5. 改造优先级（最终版）

## P0：服务入口与实时行情修复

### 目标
让系统先具备"稳定运行 + 可获取实时行情"的能力。

### 范围
- 修改 `auto_start_services.ps1`
- 修正 `RealtimeMonitor` 的启动路径，或暂时移除该服务，避免错误守护持续制造死循环
- 明确 StockAPI 启动失败根因并修复
- 确保系统在交易时段前有真实可用的行情入口

### 验收标准
- `service_watchdog.log` 不再出现 `RealtimeMonitor` / `StockAPI` 每分钟崩溃重启
- 交易时段前有健康检查能明确判断行情入口是否可用

---

## P1：执行层实时化与信号校验

### 目标
让执行层基于真实价格和有效信号运行。

### 范围
- 修改 `paper_execute.py`
- 接入实时价，替代 `signal["close"]`
- 增加信号 TTL 校验
- 增加信号日期与执行日期一致性校验
- 保留明确 fallback 和错误提示，避免静默用错价格

### 验收标准
- 信号过期时自动拒绝执行
- 执行决策不再直接依赖信号中的历史收盘价
- 买卖日志中明确记录所用价格来源

---

## P2：Regime 与仓位规则统一

### 目标
消除信号层和执行层的规则分叉。

### 范围
- 修改 `config.py`
- 修改 `generate_signal.py`
- 修改 `paper_execute.py`
- 统一为一套 `REGIME_RULES`
- 建议废弃 `dual_session.py` 中的独立 `REGIME_CONFIG`，或将其完全映射到统一配置

### 验收标准
- 信号层、执行层、仓位层引用同一配置源
- 同一 regime 名称不会在不同模块产生不同仓位系数
- 相关逻辑可通过单测/回放验证

---

## P3：止损链路升级

### 目标
让止损从"规则存在"变成"可稳定执行"。

### 范围
- 修改 `stop_loss_monitor.py`
- 降低轮询间隔，或改为更高频事件驱动
- 增加止损执行结果监控
- 检查并修复 `StockStopLoss_*` 计划任务的执行前提，避免 `InteractiveToken` 导致静默失败
- 在日志中区分：
  - 未触发
  - 触发成功
  - 触发失败
  - 执行偏差

### 验收标准
- 止损任务能在交易时段稳定执行
- 止损触发与规则阈值的最大偏差可控
- 止损链路独立于调仓链路，但仍共享统一风控参数

---

## 6. 压测准入条件

在进入实盘前，至少需要满足以下条件：

- 连续 20 个交易日稳定运行
- 盘中止损延迟 < 3 分钟
- 止损执行偏差 < 1%
- 无重复下单
- 无过期信号执行
- 单票最大回撤和组合回撤符合预设
- 交易时段内关键服务无高频崩溃
- 信号层、执行层、风控层引用同一规则源

---

## 7. 最终建议

### 7.1 当前阶段定位
当前项目更适合作为：
- 策略研究平台
- 因子实验平台
- 模拟验证平台

而不适合作为：
- 生产交易系统
- 可长期无人值守运行的自动交易系统

### 7.2 工程路径建议
- 先修 P0，再修 P1
- 在 P0/P1 稳定前，不建议推进 P2/P3 的深度优化
- 因为没有稳定行情源和有效执行校验，后续改造无法被真实验证

### 7.3 决策建议
- 如果目标是"继续优化"：可以按 P0 -> P1 -> P2 -> P3 推进
- 如果目标是"尽快实盘"：必须先完成 P0，再进行至少 20 个交易日压测
- 如果目标是"保持研究状态"：当前框架可以继续用于实验，但不宜直接连接实盘账户

---

## 8. 附录：关键证据路径

- 信号与权重相关：
  - `config.py`
  - `generate_signal.py`
  - `reports/latest_signal.json`
  - `reports/dynamic_factor_weights.json`
- 执行链路相关：
  - `paper_execute.py`
  - `dual_session.py`
  - `paper_account.json`
- 止损与调度相关：
  - `stop_loss_monitor.py`
  - `StockStopLoss_*` scheduled tasks
  - `StockTradeMorning` scheduled task
  - `StockSignalMorning` scheduled task
- 服务层相关：
  - `auto_start_services.ps1`
  - `archive/old_frontends/realtime_monitor.py`
  - `logs/service_watchdog.log`
- 安全配置相关：
  - `feishu_bot.py`
  - `feishu_push.py`
