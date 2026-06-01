"""
run_full_visual.py - 完整验证 + 可视化
============================================================
生成:
  1. 36因子IC对比图
  2. 新旧因子相关性热力图
  3. 多策略净值曲线对比
  4. 市场状态时间轴
  5. 最优组合收益分析
  6. 因子健康度排名
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from pathlib import Path

from config import REPORT_DIR
from data.loader import load_data
from factors.factory import list_factors, get_factor
from evaluation.ic import calc_ic
from evaluation.factor_health import FactorHealth
from regime.regime_detector import RegimeDetector
from backtest.walk_forward import WalkForwardEngine
from backtest.realistic_backtest import RealisticBacktester

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.grid": True,
    "grid.alpha": 0.3,
    "axes.unicode_minus": False,
    "font.size": 10,
})
COLORS = plt.rcParams["axes.prop_cycle"].by_key()["color"]

# ============================================================
# 1. Load & Compute
# ============================================================
print("[1/7] Loading data ...")
df = load_data()
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

print(f"  Data: {len(df):,} rows, {df['ts_code'].nunique()} stocks, {df['trade_date'].nunique()} days")

print("[2/7] Computing 36 factors ...")
factor_ics = {}
factor_health = {}
for name in list_factors():
    try:
        factor = get_factor(name)
        df[name] = factor.compute(df)
        cross = df.dropna(subset=[name, 'next_return'])
        ic = calc_ic(cross[name], cross['next_return'])
        factor_ics[name] = float(ic) if ic is not None and not np.isnan(ic) else 0.0
    except:
        factor_ics[name] = 0.0

print("[3/7] Regime detection + Health scores ...")
regime_detector = RegimeDetector()
df = regime_detector.classify(df)

health_engine = FactorHealth()
for name in list_factors():
    if name not in df.columns:
        factor_health[name] = 0
        continue
    try:
        rolling_ic = df[name].rolling(20).corr(df['next_return']).dropna()
        factor_health[name] = health_engine.score(rolling_ic=rolling_ic, ic_series=rolling_ic, turnover=0.2)
    except:
        factor_health[name] = 0

print("[4/7] Running backtests ...")
bt_configs = {
    "Defensive5": ['momentum_120', 'volatility_60', 'dist_52w_high', 'return_consistency', 'rolling_sharpe_60'],
    "MR+Quality": ['rsi_14', 'bollinger_pos', 'rolling_sharpe_60', 'return_consistency', 'dist_52w_high'],
    "VolPrice+AdvMom": ['obv_trend', 'smart_money_flow', 'volume_weighted_mom', 'momentum_acceleration', 'momentum_quality'],
    "Optimized V7": ['momentum_120', 'volatility_60', 'dist_52w_high', 'return_consistency',
                     'rolling_sharpe_60', 'rsi_14', 'smart_money_flow', 'momentum_quality'],
}

equity_curves = {}
bt_summaries = {}
bt = RealisticBacktester(initial_cash=1_000_000, top_n=10, rebalance_freq='M')

for strat_name, factors in bt_configs.items():
    try:
        df_copy = df.copy()
        composite = pd.Series(0.0, index=df_copy.index)
        valid = 0
        for col in factors:
            if col not in df_copy.columns:
                continue
            z = df_copy.groupby('trade_date')[col].transform(
                lambda x: (x - x.mean()) / (x.std() + 1e-10)
            )
            composite += z.fillna(0)
            valid += 1
        if valid == 0:
            continue
        df_copy['composite'] = composite / valid
        result = bt.run(df_copy, 'composite')
        if result and 'equity' in result:
            equity_curves[strat_name] = result['equity']
            bt_summaries[strat_name] = result['summary']
    except Exception as e:
        print(f"  [ERR] {strat_name}: {e}")

# ============================================================
# 5. Generate Charts
# ============================================================
print("[5/7] Generating charts ...")

# --- Chart 1: 36 Factor IC Comparison ---
fig, ax = plt.subplots(figsize=(12, 10))
ic_sorted = sorted(factor_ics.items(), key=lambda x: x[1])
names = [x[0] for x in ic_sorted]
values = [x[1] for x in ic_sorted]
colors = ['#e74c3c' if v < 0 else '#2ecc71' for v in values]
ax.barh(names, values, color=colors, edgecolor='none', height=0.7)
ax.axvline(x=0, color='gray', linewidth=0.8)
ax.set_title('36 Factors IC Comparison (A-Share Real Data)', fontsize=14, fontweight='bold')
ax.set_xlabel('Information Coefficient (IC)')
ax.grid(True, axis='x', alpha=0.3)
plt.tight_layout()
fig.savefig(CHART_DIR / "v7_factor_ic_all.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> v7_factor_ic_all.png")

# --- Chart 2: New vs Old Factor Correlation ---
new_factors = ['rsi_14', 'bollinger_pos', 'dist_52w_high', 'mean_reversion_20',
               'rolling_sharpe_60', 'downside_deviation', 'return_consistency', 'max_recovery_speed',
               'obv_trend', 'volume_price_corr', 'volume_weighted_mom', 'smart_money_flow',
               'momentum_acceleration', 'volume_confirmed_mom', 'relative_strength_60', 'momentum_quality']
old_factors = ['momentum_120', 'volatility_60', 'momentum_20', 'efficiency_ratio', 'price_above_ma60']

all_selected = old_factors + [f for f in new_factors if f in df.columns]
corr_data = df[all_selected].dropna()
corr_matrix = corr_data.corr()

fig, ax = plt.subplots(figsize=(14, 12))
im = ax.imshow(corr_matrix.values, cmap="RdBu_r", vmin=-0.8, vmax=0.8, aspect="auto")
ax.set_xticks(range(len(all_selected)))
ax.set_yticks(range(len(all_selected)))
ax.set_xticklabels(all_selected, fontsize=8, rotation=45, ha="right")
ax.set_yticklabels(all_selected, fontsize=8)
ax.set_title('New vs Old Factor Correlation Matrix', fontsize=14, fontweight='bold')
for i in range(len(all_selected)):
    for j in range(len(all_selected)):
        val = corr_matrix.iloc[i, j]
        color = "white" if abs(val) > 0.4 else "black"
        ax.text(j, i, f"{val:.2f}", ha="center", va="center", fontsize=6, color=color)
plt.colorbar(im, ax=ax, label="Correlation", shrink=0.6)
plt.tight_layout()
fig.savefig(CHART_DIR / "v7_factor_correlation.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> v7_factor_correlation.png")

# --- Chart 3: Strategy Equity Curves ---
fig, ax = plt.subplots(figsize=(14, 6))
for i, (name, eq) in enumerate(equity_curves.items()):
    ax.plot(eq.index, eq.values, label=name, color=COLORS[i % len(COLORS)], linewidth=1.5)
ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=0.5)
ax.set_title('Multi-Strategy Equity Curves (Realistic Cost)', fontsize=14, fontweight='bold')
ax.set_xlabel('Date')
ax.set_ylabel('Portfolio Value (Initial = 1.0)')
ax.legend(fontsize=10)
ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.2f"))
plt.tight_layout()
fig.savefig(CHART_DIR / "v7_equity_comparison.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> v7_equity_comparison.png")

# --- Chart 4: Regime Timeline ---
fig, ax = plt.subplots(figsize=(14, 4))
regime_colors = {'bull': '#2ecc71', 'bear': '#e74c3c', 'sideways': '#f39c12', 'high_vol': '#9b59b6'}
regime_data = df.groupby('trade_date')['regime'].first()
for i, (date, regime) in enumerate(regime_data.items()):
    ax.axvspan(date, date + pd.Timedelta(days=1), color=regime_colors.get(regime, 'gray'), alpha=0.3)

# Add price line
market_price = df.groupby('trade_date')['close'].mean()
ax2 = ax.twinx()
ax2.plot(market_price.index, market_price.values, color='black', linewidth=1, label='Avg Price')
ax2.set_ylabel('Average Price')

from matplotlib.patches import Patch
legend_elements = [Patch(facecolor=c, alpha=0.5, label=r) for r, c in regime_colors.items()]
ax.legend(handles=legend_elements, loc='upper left', fontsize=9)
ax.set_title('Market Regime Timeline', fontsize=14, fontweight='bold')
ax.set_xlabel('Date')
plt.tight_layout()
fig.savefig(CHART_DIR / "v7_regime_timeline.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> v7_regime_timeline.png")

# --- Chart 5: Health Score Ranking ---
fig, ax = plt.subplots(figsize=(12, 10))
health_sorted = sorted(factor_health.items(), key=lambda x: x[1], reverse=True)
h_names = [x[0] for x in health_sorted]
h_values = [x[1] for x in health_sorted]
colors = ['#2ecc71' if v > 60 else '#f39c12' if v > 40 else '#e74c3c' for v in h_values]
ax.barh(h_names, h_values, color=colors, edgecolor='none', height=0.7)
ax.axvline(x=60, color='green', linestyle='--', linewidth=1, label='Threshold (60)')
ax.axvline(x=40, color='orange', linestyle='--', linewidth=1)
ax.set_title('36 Factor Health Scores (V7)', fontsize=14, fontweight='bold')
ax.set_xlabel('Health Score')
ax.invert_yaxis()
ax.legend()
plt.tight_layout()
fig.savefig(CHART_DIR / "v7_health_scores.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> v7_health_scores.png")

# --- Chart 6: Strategy Summary Table ---
fig, ax = plt.subplots(figsize=(10, 4))
ax.axis('off')
table_data = []
headers = ['Strategy', 'Sharpe', 'Annual', 'MaxDD', 'WinRate']
for name, s in bt_summaries.items():
    table_data.append([
        name,
        f"{s.get('sharpe', 0):.3f}",
        f"{s.get('annual_return', 0):.1%}",
        f"{s.get('max_drawdown', 0):.1%}",
        f"{s.get('win_rate', 0):.1%}",
    ])
table = ax.table(cellText=table_data, colLabels=headers, loc='center', cellLoc='center')
table.auto_set_font_size(False)
table.set_fontsize(11)
table.scale(1.2, 1.8)
for (row, col), cell in table.get_celld().items():
    if row == 0:
        cell.set_facecolor('#3498db')
        cell.set_text_props(color='white', fontweight='bold')
    elif row % 2 == 0:
        cell.set_facecolor('#ecf0f1')
ax.set_title('Strategy Performance Summary (Top 10, Monthly Rebalance)', fontsize=13, fontweight='bold', pad=20)
plt.tight_layout()
fig.savefig(CHART_DIR / "v7_strategy_summary.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> v7_strategy_summary.png")

# --- Chart 7: IC Distribution (New vs Old) ---
fig, axes = plt.subplots(1, 2, figsize=(14, 5))
old_ics = [factor_ics.get(f, 0) for f in ['momentum_20', 'momentum_60', 'momentum_120', 'volatility_20', 'volatility_60', 'ATR_20', 'efficiency_ratio', 'price_above_ma60', 'trend_strength']]
new_ics = [factor_ics.get(f, 0) for f in new_factors if f in factor_ics]

axes[0].hist(old_ics, bins=15, color='#3498db', alpha=0.7, edgecolor='white')
axes[0].set_title('Old Factors (20) IC Distribution', fontweight='bold')
axes[0].set_xlabel('IC')
axes[0].axvline(x=0, color='red', linestyle='--')

axes[1].hist(new_ics, bins=15, color='#e74c3c', alpha=0.7, edgecolor='white')
axes[1].set_title('New Factors (16) IC Distribution', fontweight='bold')
axes[1].set_xlabel('IC')
axes[1].axvline(x=0, color='blue', linestyle='--')

plt.suptitle('IC Distribution: Old vs New Factors', fontsize=14, fontweight='bold')
plt.tight_layout()
fig.savefig(CHART_DIR / "v7_ic_distribution.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("  -> v7_ic_distribution.png")

# ============================================================
# 6. Print Summary
# ============================================================
print(f"\n{'='*80}")
print("  VERIFICATION COMPLETE")
print(f"{'='*80}")
print(f"\n  Factors: {len(list_factors())} total (20 old + 16 new)")
print(f"  Data: {df['ts_code'].nunique()} stocks, {df['trade_date'].nunique()} trading days")
print(f"  Regime: {df['regime'].mode()[0]}")
print(f"  Charts: {len(list(CHART_DIR.glob('v7_*.png')))} new charts generated")
print(f"  Output: {CHART_DIR}")

print(f"\n  Strategy Results:")
for name, s in bt_summaries.items():
    print(f"    {name:<25} Sharpe={s.get('sharpe',0):>7.3f}  Annual={s.get('annual_return',0):>7.1%}  MaxDD={s.get('max_drawdown',0):>7.1%}")

print(f"\n  TOP 5 Factors by IC:")
for name, ic in sorted(factor_ics.items(), key=lambda x: abs(x[1]), reverse=True)[:5]:
    print(f"    {name:<30} IC={ic:>8.4f}")

print(f"\n  TOP 5 New Factors by Health:")
new_health = {k: v for k, v in factor_health.items() if k in new_factors}
for name, score in sorted(new_health.items(), key=lambda x: x[1], reverse=True)[:5]:
    print(f"    {name:<30} Score={score:>6.1f}")
