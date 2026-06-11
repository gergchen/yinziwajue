# Dashboard Redesign Spec — 轻奢 Editorial + Bento

**Date:** 2026-06-11
**Status:** Approved
**Target:** Streamlit Dashboard (`dashboard/`)

---

## 1. Problem Statement

当前 UI 是典型的"Dashboard-by-numbers"风格：统一圆角、均匀间距、灰白底 + 单一红色点缀、所有 section 视觉权重相同、`st.metric` 默认布局。目标用户是对外展示场景，需要 Editorial 级别的视觉冲击力。

### 反模板清单（来自 design-quality.md）

当前违反：
- ❌ Safe gray-on-white with one decorative accent
- ❌ Dashboard-by-numbers (sidebar + cards + charts)
- ❌ Default card grids, uniform spacing
- ❌ Uniform radius/spacing/shadows
- ❌ Flat layouts, no layering

目标至少满足 4 项：
- ✅ Clear hierarchy through scale contrast (Hero 2.8em vs Caption 0.72em)
- ✅ Intentional rhythm in spacing (非对称 Bento)
- ✅ Depth through layered shadows + 3 card levels
- ✅ Color used semantically (双重编码: 装饰条 + 状态点)
- ✅ Hover states feel designed (Layer-2 阴影过渡, Layer-3 左移)
- ✅ Typography with character (JetBrains Mono + Noto Sans SC + Plus Jakarta Sans 三级)

---

## 2. Color Palette

```
Layer 0 (background)     #f8f7f4    最外层，附 CSS noise 纹理
Layer 1 (card surface)   #f0eeea    卡片底色
Layer 2 (embedded/hover) #e8e5df    嵌入元素、hover 态

Text Primary             #1c1c1c    标题、Hero 数字
Text Body                #4a4742    正文
Text Muted               #9a968d    辅助信息

Accent Up                #c41e3a    涨/买/正收益/强因子（深绯红）
Accent Down              #687a63    跌/卖/负收益（鼠尾绿）
Accent Gold              #b8944e    Highlight / Top Rank（香槟金）
Accent Neutral           #8c8880    中性指标

Border Light             #e8e5df
Border Strong            #d4d0c8

Shadow LG (Level 1)      rgba(0,0,0,.06), 0 4px 12px    悬浮/主卡片
Shadow MD (Level 2)      rgba(0,0,0,.04), 0 2px 8px     次卡片
Shadow SM (Level 3)      rgba(0,0,0,.02), 0 1px 4px     嵌入元素
```

### Plotly Colors

```python
PLOTLY_COLORS = [
    "#c41e3a", "#b8944e", "#687a63", "#8c8880",
    "#d4845a", "#5a7d8c", "#9b6ba6", "#4a4742",
]
```

---

## 3. Typography Scale

| Level | Font | Size / Weight | Use |
|-------|------|---------------|-----|
| Hero | JetBrains Mono | 2.8em / 700 | 总资产、累计盈亏 |
| H1 | Noto Sans SC | 1.25em / 700 | Page section 标题 |
| H2 | Noto Sans SC | 0.95em / 600 | Card 标题 |
| Body | Plus Jakarta Sans | 0.88em / 400 | 正文、表格内容 |
| Caption | JetBrains Mono | 0.72em / 500 | 辅助数据、时间戳 |
| Badge | Noto Sans SC | 0.68em / 600 | Badge 标签 |

Import fonts:
```css
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&family=Noto+Sans+SC:wght@400;500;600;700&display=swap');
```

---

## 4. Layout Architecture

### 4.1 Global Frame

```
┌──────────┬──────────────────────────────────────────┐
│ Brand    │                                          │
│ Bar      │          Content Area                    │
│ 120px    │                                          │
│          │                                          │
│ LOGO     │                                          │
│ 市场状态  │                                          │
│ ○ 牛市   │                                          │
│          │                                          │
│ 导航      │                                          │
│ 首页总览  │                                          │
│ 因子研究  │                                          │
│ ...      │                                          │
│          │                                          │
│ ──────── │                                          │
│ 更新时间  │                                          │
│ 09:32    │                                          │
└──────────┴──────────────────────────────────────────┘
```

Implementation: Use `st.sidebar` with heavy CSS override. Width ~120px (narrower than default). Background = Layer 1 (`#f0eeea`) to separate from content area background.

The brand bar shows:
1. Logo / system name
2. Real-time market regime indicator (colored dot + label)
3. Navigation links (active state: gold left-border accent)
4. Timestamp at bottom

### 4.2 Homepage — Bento Grid

```
┌──────────────────────────────────┬──────────────┐
│                                  │              │
│  总资产                           │  市场状态     │
│  ¥1,234,567 (Hero)               │  ● 强势上涨   │
│  ▲ +2.3%                         │  仓位 60%    │
│                                  │              │
│  col: [3, 2]                     │  col: [2]    │
├────────────────┬─────────────────┤              │
│                │                 │              │
│  累计盈亏       │  胜率            │  持仓        │
│  +¥45,678      │  62% (16/26笔)  │  3/5 只      │
│                │                 │              │
│  col: [2]      │  col: [2]       │  (同上)      │
└────────────────┴─────────────────┴──────────────┘
├──────────────────────────────────────────────────┤
│  最新信号 → 3 只推荐标的 (横向卡片流) → 因子权重条  │
│  col: full width                                 │
├──────────────────────┬───────────────────────────┤
│  系统健康 (5项)       │  最近活动 (10条)           │
│  col: [1, 1]         │  col: [1, 1]              │
└──────────────────────┴───────────────────────────┘
```

Row structure:
1. `st.columns([3, 2])` — Hero Card (总资产) + Market Regime Card
2. `st.columns([2, 2, 2])` — 累计盈亏 / 胜率 / 持仓 (all Level-2 cards)
3. Full width — Signal strip (Level-2 card)
4. `st.columns([1, 1])` — 系统健康 + 最近活动

### 4.3 Sub Pages — Weighted Sections

Each sub page (因子研究, 信号与交易, etc.) follows a section-weight pattern:

- **Section A (Primary):** Full-width or 3/4 width, Level-2 card, prominent chart or table
- **Section B (Secondary):** 2-column, Level-2 cards, smaller typography
- **Section C (Tertiary):** Collapsible or minimal caption-level text

No more uniform 2-column-everywhere. Visual rhythm now has peaks and valleys.

---

## 5. Card Design System (3 Levels)

### Level 1 — Hero Card

```
┌─────────────────────────────────────┐
│ ▎总资产                              │  ← Caption + 4px left accent bar
│                                     │
│ ¥ 1,234,567                         │  ← Hero 2.8em JetBrains Mono Bold
│                                     │
│ ▲ +27,890 (+2.31%)                  │  ← Accent color, 1.1em
│ ─────────────────────               │
│ 已实现 +12,340  未实现 +15,550       │  ← Caption row
└─────────────────────────────────────┘
```

- `border-radius: 20px`
- `box-shadow: shadow_lg`
- Left 4px accent bar (colored by direction: up=accent_up, down=accent_dn)
- Static — no hover animation (emphasizes "weight")

### Level 2 — Data Card

```
┌──────────────────────────┐
│ ● 最新信号         查看 → │  ← H2 title + optional action link
│                          │
│  [content]               │
└──────────────────────────┘
```

- `border-radius: 14px`
- `box-shadow: shadow_md`
- No decoration bar (clean surface)
- Hover: shadow transitions from `shadow_md` → `shadow_lg` over 0.25s ease. NO translateY.

### Level 3 — Row Element

```
● 行情数据加载    09:32:15   正常
```

- `border-radius: 8px`
- `box-shadow: shadow_sm` or none
- Bottom border `1px solid border_light`
- Hover: background shifts `transparent` → `layer_2`, left translate 4px

### Status Badges (Color Semantics)

| Badge | Color | Use |
|-------|-------|-----|
| `.badge-up` | `#c41e3a` bg `#fdf2f2` | 涨/买/正收益/强因子 |
| `.badge-dn` | `#687a63` bg `#f2f5f1` | 跌/卖/负收益 |
| `.badge-gold` | `#b8944e` bg `#faf6ee` | 最佳排名/重点标记 |
| `.badge-neutral` | `#8c8880` bg `#f5f4f2` | 中性/平/系统状态 |

Dual encoding: Badge color + left accent bar (Level-1) or status dot (Level-3) always reinforce the same info.

---

## 6. Page-by-Page Changes

### 6.1 `overview.py` — 首页总览
- Replace 5 equal `st.metric` columns with Bento grid (Section 4.2)
- Signal strip: horizontal card flow instead of selectbox-in-expander
- System health: Level-3 rows with animated status dots
- Activity: Level-3 rows with direction icons

### 6.2 `trading.py` — 信号与交易
- Signal card → Level-2 with embedded mini-table (not selectbox drill-down)
- Trade history → Level-2 card with thin-row table
- Stats row (胜率/盈亏比) → Hero-level numbers in compact form

### 6.3 `factors.py` — 因子研究
- Controls → Level-3 compact bar (not 4 equal columns)
- IC chart → Level-2 full-width
- Distribution pie → Level-2 sidebar position
- Factor drill-down → Level-2 expandable card

### 6.4 `backtest.py` — 回测报告
- Equity curve → Level-2 full-width
- Metrics → Level-1 Hero row (年化收益/Sharpe/最大回撤)
- Trade list → Level-3 rows

### 6.5 `risk.py` — 风险监控
- Risk gauges → Level-2 cards, 3-column
- Exposure breakdown → Level-2 full-width chart
- Alerts → Level-3 rows

### 6.6 `system.py` — 系统运维
- Task status → Level-3 rows
- Logs → Level-2 scrollable card
- Controls → Level-2 compact

---

## 7. Technical Implementation Notes

### 7.1 Files to Modify

| File | Change |
|------|--------|
| `dashboard/theme.py` | Complete rewrite of `COLORS`, `inject_css()`, add `inject_noise_texture()` |
| `dashboard/app.py` | Brand sidebar layout, remove `st.tabs`, use `st.navigation` with custom sidebar |
| `dashboard/_pages/overview.py` | Bento grid layout |
| `dashboard/_pages/trading.py` | Card system refactor |
| `dashboard/_pages/factors.py` | Weighted sections |
| `dashboard/_pages/backtest.py` | Card system refactor |
| `dashboard/_pages/risk.py` | Card system refactor |
| `dashboard/_pages/system.py` | Row-based layout |
| `dashboard/components/kpi.py` | Rewrite `kpi_hero()`, `kpi_data_card()`, `kpi_row_element()` |
| `dashboard/components/charts.py` | Update `PLOTLY_COLORS`, `get_plotly_layout` defaults |
| `dashboard/components/tables.py` | Minor: border color, font size adjustments |
| `dashboard/components/status.py` | Update badge colors |

### 7.2 Implementation Order

1. `theme.py` — Color palette + typography + CSS (foundation)
2. `components/kpi.py` — 3 card-level helpers
3. `components/charts.py` — Plotly palette update
4. `app.py` — Brand sidebar
5. `_pages/overview.py` — Bento grid (most complex, validates the design)
6. Remaining pages — one by one, each ~30min

### 7.3 Constraints

- Streamlit's CSS specificity requires `!important` on some overrides
- `st.metric` will NOT be used for Hero cards — custom HTML divs instead
- `st.navigation()` will replace `st.tabs` to get the custom sidebar
- Background noise texture uses CSS `background-image: url("data:image/svg+xml,...")` (no external asset)

---

## 8. Self-Review Checklist

- [x] No TBDs or placeholders — all sections complete
- [x] Color semantics consistent: accent_up/dn/gold/neutral used throughout
- [x] Card levels consistent: L1/Hero, L2/Data, L3/Row — no mixed usage
- [x] Typography scale has clear hierarchy jumps (2.8 → 1.25 → 0.95 → 0.88 → 0.72)
- [x] Scope bounded: 11 files, no new dependencies, Streamlit-native
- [x] Implementation order respects dependency graph (theme → components → pages)
- [x] Dual encoding principle holds: badges + accent bars + status dots all reinforce
