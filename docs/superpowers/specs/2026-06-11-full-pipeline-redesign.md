# 全链路重构设计文档

> 日期: 2026-06-11
> 作者: Codex + 哈基米
> 状态: Draft v3（新增前端实时监控面板）
> 方案: 增量改造（保留现有因子系统，叠加新模块）

---

## 1. 背景与问题

### 当前系统
- 32个因子，因子排名打分，纸盘模拟交易，飞书推送
- 前端: Next.js 14 + React 18 + Tailwind + lightweight-charts
- 后端: FastAPI + WebSocket (port 8005)
- 项目路径: D:\claude\yinziwajue (策略) + D:\astock (前后端)

### 核心问题
| 问题 | 现状 | 目标 |
|------|------|------|
| 弱信号入场 | composite > 0 即可 | composite > 0.5 |
| 震荡市反复止损 | 70%仓位硬扛 | 30%仓位或空仓 |
| 止损太紧 | -5% | -12%（适应波段） |
| 无冷却期 | 止损后立即重买同一股 | 冷却3天 |
| 无仓位管理 | 均分仓位 | 动态分配 |
| 无做T机制 | 持仓被动等待 | 日内高抛低吸降低成本 |
| 无实时可视化 | 只有飞书消息 | 前端实时监控面板 |

### 约束条件
- 交易风格: 波段（3-10天）+ 日内做T
- 风险偏好: 激进（最大回撤25%，单只止损-12%，可满仓）
- 资金: ~152,000元
- 保留现有因子系统不动
- 当前阶段: 纸盘模拟，免费API

---

## 2. 架构设计

### 整体管道（7层 + 前端）

`
[现有] data/loader.py → 加载日线数据
         ↓
[现有] factors/ → 32个因子计算
         ↓
[现有] generate_signal.py → 因子打分 + 排名
         ↓
═══════════════════════════════════════════
[新增] L1 信号质量门控 signal_quality_gate.py
         ↓ 过滤 composite < 0.5 的弱信号
[新增] L2 趋势确认层 trend_confirmation.py
         ↓ 日线趋势 + 市场环境确认
[新增] L3 风控层 risk_controller.py
         ↓ 冷却期、黑名单、回撤控制
[新增] L4 智能仓位 position_sizer.py
         ↓ 动态仓位分配
[新增] L5 实时监控 real_time_monitor.py
         ↓ 盘中价格跟踪、做T信号识别
[新增] L6 做T执行 t_trading_engine.py
         ↓ RSI+量能+VWAP信号执行
═══════════════════════════════════════════
[新增] L7 前端监控面板 /monitor (Next.js)
         ↓ WebSocket 实时推送
[改进] paper_account.py → 执行交易决策
[改进] feishu_bot.py → 智能推送
`

### 数据流

`
real_time_monitor.py (每10秒)
    ↓ 写入 data/realtime_state.json
    ↓ 推送 WebSocket /ws/monitor
    ↓
前端 /monitor 页面 (实时渲染)
    - 持仓盈亏实时更新
    - 做T信号高亮提示
    - RSI/VWAP/量能图表
    - 风控状态仪表盘
`

### 交易时间线

`
09:25  集合竞价结束 → L1-L4 生成今日操作计划
09:30  开盘 → L5 启动实时监控 → 前端 /monitor 自动刷新
09:30-11:30  L6 盘中做T（上午盘）→ 前端实时显示信号
11:30-13:00  午休（暂停监控，前端显示"午休中"）
13:00-15:00  L6 盘中做T（下午盘）→ 前端实时显示信号
15:00  收盘 → 生成日报推送飞书 + 前端显示日终总结
`

---

## 3. 各层详细设计

### 3.1 L1 信号质量门控 signal_quality_gate.py

**职责**: 过滤弱信号，只放行高质量候选股

**信号分级**:
| 级别 | composite 范围 | 行为 |
|------|---------------|------|
| Strong | > 0.7 | 可满仓操作 |
| Medium | 0.5 - 0.7 | 轻仓试探（≤30%） |
| Weak | < 0.5 | 完全过滤，不操作 |

### 3.2 L2 趋势确认层 	rend_confirmation.py

**确认条件**（全部满足才放行）:
1. 日线趋势: MA5 > MA20
2. 中期趋势: MA20 > MA60 或正在上穿
3. 市场环境: regime 不是 bear
4. 量能确认: 成交量 > 20日均量的 80%

**震荡市**: 只允许 Strong 信号，最大仓位 50%

### 3.3 L3 风控层 isk_controller.py

| 规则 | 参数 | 说明 |
|------|------|------|
| 单只止损 | -12% | 跌破成本价12%强制卖出 |
| 移动止盈 | 最高点回落8% | 盈利后回落8%止盈 |
| 冷却期 | 3天 | 止损后同一股3天内不再买入 |
| 最大回撤 | -25% | 账户总回撤超25%强制降仓至30% |
| 黑名单 | ST/退市 | 自动过滤 |
| 单日亏损限制 | -5% | 单日账户亏损超5%停止交易 |

### 3.4 L4 智能仓位 position_sizer.py

| 信号级别 | 系数 | 市场环境 | 最大总仓位 |
|---------|------|---------|-----------|
| Strong | 1.0 | bull | 100% |
| Medium | 0.5 | sideways | 50% |
| - | - | high_vol | 30% |
| - | - | bear | 0% |

单只上限: 30%

### 3.5 L5 实时监控 eal_time_monitor.py

**数据源**: 腾讯财经 API (qt.gtimg.cn)，免费，延迟 5-15 秒

**监控内容**:
| 数据 | 来源 | 更新频率 | 用途 |
|------|------|---------|------|
| 实时价格 | qt.gtimg.cn | 10秒 | 做T触发 |
| 日内最高/最低 | 累计计算 | 10秒 | 振幅判断 |
| VWAP | 成交额/成交量 | 10秒 | 偏离度判断 |
| 5分钟K线 | sina API | 5分钟 | RSI计算 |
| 实时成交量 | qt.gtimg.cn | 10秒 | 量能突变检测 |

**输出**:
1. 写入 data/realtime_state.json（持久化）
2. 推送 WebSocket /ws/monitor（前端实时）

**WebSocket 数据格式**:
`json
{
  "type": "monitor_update",
  "timestamp": "2026-06-11 10:30:15",
  "positions": [
    {
      "code": "001221", "name": "悍高集团",
      "qty": 500, "cost": 42.95,
      "price": 42.08, "change_pct": -2.23,
      "pnl": -435, "pnl_pct": -2.00,
      "day_high": 42.50, "day_low": 41.80,
      "vwap": 42.15, "vwap_dev": -0.17,
      "rsi_5m": 35.2, "vol_ratio": 1.2,
      "t_signal": null,
      "max_price": 43.10
    }
  ],
  "account": {
    "cash": 83819, "total_equity": 152447,
    "day_pnl": -553, "day_pnl_pct": -0.36,
    "drawdown_pct": -1.67
  },
  "risk_status": {
    "regime": "sideways",
    "cooldowns": [],
    "can_trade": true,
    "max_position_pct": 50
  },
  "t_signals": []
}
`

### 3.6 L6 做T引擎 	_trading_engine.py

**买入信号（低吸）** - 3满足2:
1. RSI(14) < 30（5分钟K线）
2. 价格 < VWAP × 0.98（低于均价2%）
3. 当前5分钟量 > 前20根均量 × 2

**卖出信号（高抛）** - 3满足2:
1. RSI(14) > 70
2. 价格 > VWAP × 1.02
3. 当前5分钟量 > 前20根均量 × 2

**仓位控制**:
| 规则 | 参数 |
|------|------|
| 做T仓位上限 | 持仓的50% |
| 单次做T量 | 持仓的20-25% |
| 日内做T次数 | ≤3次/股 |
| 最小振幅 | 1.5% |
| 做T止盈 | 1.5-2% |
| 做T止损 | -1% |

### 3.7 L7 前端监控面板 /monitor [新增页面]

**技术栈**: Next.js + React + Tailwind + lightweight-charts + WebSocket

**页面布局**:

`
┌─────────────────────────────────────────────────┐
│  A股实时监控面板          2026-06-11 10:30:15    │
├─────────────────────────────────────────────────┤
│  账户概览                                        │
│  ┌──────────┬──────────┬──────────┬──────────┐  │
│  │ 总资产    │ 今日盈亏  │ 持仓比例  │ 最大回撤  │  │
│  │ 152,447  │ -553     │ 45%      │ -1.67%   │  │
│  │          │ -0.36%   │          │          │  │
│  └──────────┴──────────┴──────────┴──────────┘  │
├─────────────────────────────────────────────────┤
│  持仓监控                                        │
│  ┌──────────────────────────────────────────┐   │
│  │ 代码   名称    现价   涨跌   盈亏   RSI  │   │
│  │ 001221 悍高集团 42.08 -2.23% -435  35.2 │   │
│  │ 300404 博济医药 8.18  -3.54% -1015 28.1 │   │
│  │ 000876 新希望   6.64  -3.35% -1008 42.5 │   │
│  └──────────────────────────────────────────┘   │
├─────────────────────────────────────────────────┤
│  做T信号                    [无信号 / 信号高亮]   │
│  ┌──────────────────────────────────────────┐   │
│  │ 10:25  300404 博济医药 T_BUY RSI=28 量↑  │   │
│  │ 10:30  001221 悍高集团 T_SELL RSI=72 量↑ │   │
│  └──────────────────────────────────────────┘   │
├─────────────────────────────────────────────────┤
│  风控状态                                        │
│  ┌──────────┬──────────┬──────────┐             │
│  │ 市场状态  │ 冷却期    │ 今日操作  │             │
│  │ 震荡     │ 0只      │ 0次      │             │
│  └──────────┴──────────┴──────────┘             │
├─────────────────────────────────────────────────┤
│  [价格图表]          [RSI图表]          [量能图]  │
│   lightweight-charts  内联RSI曲线     柱状图      │
└─────────────────────────────────────────────────┘
`

**前端文件结构**:
`
D:\astock\frontend\
├── app/
│   └── monitor/
│       └── page.tsx          [新增] 监控面板主页面
├── components/
│   ├── monitor/
│   │   ├── AccountSummary.tsx [新增] 账户概览卡片
│   │   ├── PositionTable.tsx  [新增] 持仓实时表格
│   │   ├── TSignalPanel.tsx   [新增] 做T信号面板
│   │   ├── RiskStatus.tsx     [新增] 风控状态仪表盘
│   │   ├── PriceChart.tsx     [新增] 实时价格图表
│   │   └── RSIGauge.tsx       [新增] RSI仪表盘
│   └── AppHeader.tsx          [改进] 添加"监控"导航
└── lib/
    └── ws-monitor.ts          [新增] WebSocket 连接管理
`

**WebSocket 连接管理**:
`	ypescript
// lib/ws-monitor.ts
export function connectMonitor(onUpdate: (data: MonitorData) => void) {
  const ws = new WebSocket(ws://:8005/ws/monitor)
  ws.onmessage = (e) => onUpdate(JSON.parse(e.data))
  ws.onclose = () => setTimeout(() => connectMonitor(onUpdate), 3000) // 自动重连
  return ws
}
`

**后端 WebSocket 路由**:
`python
# D:\astock\backend\routers\ws.py 新增
@router.websocket("/ws/monitor")
async def ws_monitor(websocket: WebSocket):
    await websocket.accept()
    _subscribers.setdefault("monitor", set()).add(websocket)
    try:
        while True:
            await websocket.receive_text()  # keep alive
    except WebSocketDisconnect:
        _subscribers["monitor"].discard(websocket)
`

---

## 4. 文件结构

`
D:\claude\yinziwajue\
├── signal_quality_gate.py    [新增] L1 信号质量门控
├── trend_confirmation.py     [新增] L2 趋势确认层
├── risk_controller.py        [新增] L3 风控层
├── position_sizer.py         [新增] L4 智能仓位
├── real_time_monitor.py      [新增] L5 实时监控
├── t_trading_engine.py       [新增] L6 做T执行引擎
├── generate_signal.py        [改进] 集成L1-L4
├── paper_account.py          [改进] 集成风控+仓位+做T
├── feishu_bot.py             [改进] 推送规则
├── data/
│   ├── risk_state.json       [新增] 风控状态
│   ├── t_signals.json        [新增] 做T信号缓存
│   └── realtime_state.json   [新增] 实时状态（给前端）
├── config.py                 [改进] 新增风控/做T参数

D:\astock\
├── backend\routers\ws.py     [改进] 新增 /ws/monitor 频道
├── frontend\app\monitor\     [新增] 监控面板页面
├── frontend\components\monitor\ [新增] 监控组件
└── frontend\lib\ws-monitor.ts [新增] WebSocket 管理
`

---

## 5. 实施顺序

| 阶段 | 内容 | 预计耗时 | 依赖 |
|------|------|---------|------|
| 1 | L1 signal_quality_gate.py | 2h | 无 |
| 2 | L2 	rend_confirmation.py | 3h | 阶段1 |
| 3 | L3 isk_controller.py | 4h | 无 |
| 4 | L4 position_sizer.py | 3h | 阶段3 |
| 5 | 集成 L1-L4 到 generate_signal.py | 2h | 阶段1-4 |
| 6 | L5 eal_time_monitor.py + WebSocket | 4h | 无 |
| 7 | L6 	_trading_engine.py | 3h | 阶段6 |
| 8 | 集成做T到 paper_account.py | 2h | 阶段5,7 |
| 9 | L7 前端监控面板 /monitor | 4h | 阶段6 |
| 10 | 改进 eishu_bot.py | 2h | 阶段8 |
| 11 | 端到端测试 + 回测 | 4h | 阶段10 |

**总计**: ~33小时（约5个工作日）

---

## 6. 验证标准

| 验证项 | 标准 | 方法 |
|--------|------|------|
| L1 信号过滤 | Weak信号被正确过滤 | 单元测试 |
| L2 趋势确认 | 下跌趋势中不开仓 | 回测验证 |
| L3 止损 | -12%正确触发 | 模拟交易 |
| L3 冷却期 | 止损后3天不重买 | 单元测试 |
| L4 仓位分配 | 单只≤30% | 集成测试 |
| L5 实时监控 | 交易时间每10秒更新 | 运行监控 |
| L5 WebSocket | 前端实时收到数据 | 浏览器验证 |
| L6 做T信号 | RSI+VWAP+量能正确 | 回测验证 |
| L6 做T收益 | 降低成本≥0.5%/周 | 模拟验证 |
| L7 前端 | 页面正常渲染+实时刷新 | 手动验证 |
| 端到端 | 收益 > 当前系统 | 回测对比 |

---

## 7. 风险与缓解

| 风险 | 影响 | 缓解措施 |
|------|------|---------|
| 趋势确认过严 | 错过机会 | 允许MA20上穿时放宽 |
| 做T方向做反 | 加大亏损 | 做T止损-1%，严控 |
| 免费API延迟 | 做T时机不准 | 降低频率，放宽条件 |
| WebSocket断连 | 前端数据中断 | 自动重连机制 |
| 做T过度交易 | 手续费吃利润 | 限≤3次/股/天 |
| 前端性能 | 大量数据渲染卡顿 | 虚拟列表+节流 |
