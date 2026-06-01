"""
因子可视化模块
============================================================
提供 4 类核心图表:
  1. IC 热力图 (IC Heatmap)      — 多因子截面 IC 矩阵
  2. 滚动 IC 曲线 (Rolling IC)    — 因子 IC 时序稳定性
  3. IC 衰减曲线 (Decay Curve)    — 因子预测衰减速度
  4. TopN 组合净值曲线 (Equity)   — 多空 / TopN 收益

所有图表保存为 PNG，返回路径列表供报告引用。
============================================================
"""
import logging
from pathlib import Path
from typing import List, Optional, Dict

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")  # 非交互后端，兼容无 GUI 环境
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

from config import REPORT_DIR

logger = logging.getLogger(__name__)

# 图表输出目录
CHART_DIR = REPORT_DIR / "charts"

# ---- 全局样式 ----
plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.grid": True,
    "grid.alpha": 0.3,
    "axes.unicode_minus": False,
})
COLORS = plt.rcParams["axes.prop_cycle"].by_key()["color"]


def _ensure_chart_dir():
    CHART_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
#  1. IC 热力图
# ============================================================

def plot_ic_heatmap(
    daily_ic_dict: Dict[str, pd.DataFrame],
    title: str = "Factor IC Heatmap",
    save_name: str = "ic_heatmap.png",
    figsize=(10, max(6, 4)),
) -> str:
    """
    多因子 IC 热力图（横轴=时间，纵轴=因子）。

    参数
    ----------
    daily_ic_dict : {factor_name: DataFrame(trade_date, ic)}
    title         : 图表标题
    save_name     : 文件名

    返回
    -------
    str 图片路径
    """
    _ensure_chart_dir()

    # 构建 IC 矩阵
    ic_matrix = []
    dates = None
    for fname, dic_df in sorted(daily_ic_dict.items()):
        if dic_df.empty:
            continue
        ser = dic_df.set_index("trade_date")["ic"]
        if dates is None:
            dates = ser.index
        # 对齐到统一日期轴
        ic_matrix.append(ser.reindex(dates).values)

    if not ic_matrix:
        logger.warning("无 IC 数据用于热力图")
        return ""

    ic_arr = np.array(ic_matrix)
    factor_names = sorted(daily_ic_dict.keys())

    fig, ax = plt.subplots(figsize=figsize)
    im = ax.imshow(ic_arr, aspect="auto", cmap="RdBu_r", vmin=-0.1, vmax=0.1)

    ax.set_yticks(range(len(factor_names)))
    ax.set_yticklabels(factor_names, fontsize=8)
    ax.set_xlabel("Trading Day")
    ax.set_title(title, fontsize=12, fontweight="bold")

    plt.colorbar(im, ax=ax, label="IC", shrink=0.6)

    path = CHART_DIR / save_name
    plt.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("IC 热力图已保存 -> %s", path)
    return str(path)


# ============================================================
#  2. 滚动 IC 曲线
# ============================================================

def plot_rolling_ic(
    rolling_ic_dict: Dict[str, pd.Series],
    title: str = "Rolling IC (60-day)",
    save_name: str = "rolling_ic.png",
    figsize=(14, 5),
) -> str:
    """
    滚动 IC 曲线（多因子叠加）。

    参数
    ----------
    rolling_ic_dict : {factor_name: Series(date -> rolling_ic)}
    title, save_name, figsize

    返回
    -------
    str 图片路径
    """
    _ensure_chart_dir()
    fig, ax = plt.subplots(figsize=figsize)

    for i, (fname, series) in enumerate(sorted(rolling_ic_dict.items())):
        if series.empty:
            continue
        color = COLORS[i % len(COLORS)]
        ax.plot(series.index, series.values, label=fname, color=color, linewidth=0.8, alpha=0.8)

    ax.axhline(y=0, color="gray", linestyle="--", linewidth=0.5)
    ax.set_xlabel("Date")
    ax.set_ylabel("Rolling IC")
    ax.set_title(title, fontsize=12, fontweight="bold")
    ax.legend(fontsize=7, loc="best", ncol=2)
    ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.2f"))

    path = CHART_DIR / save_name
    plt.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("Rolling IC 已保存 -> %s", path)
    return str(path)


# ============================================================
#  3. IC 衰减曲线
# ============================================================

def plot_decay_curve(
    decay_dict: Dict[str, pd.Series],
    title: str = "IC Decay Curve",
    save_name: str = "ic_decay.png",
    figsize=(10, 5),
) -> str:
    """
    IC 衰减曲线：因子对未来 1~N 日收益的预测能力衰减。

    参数
    ----------
    decay_dict : {factor_name: Series(lag -> ic_value)}

    返回
    -------
    str 图片路径
    """
    _ensure_chart_dir()
    fig, ax = plt.subplots(figsize=figsize)

    for i, (fname, series) in enumerate(sorted(decay_dict.items())):
        if series.empty:
            continue
        color = COLORS[i % len(COLORS)]
        ax.plot(series.index, series.values, marker="o", label=fname,
                color=color, linewidth=1.2, markersize=4, alpha=0.8)

    ax.axhline(y=0, color="gray", linestyle="--", linewidth=0.5)
    ax.set_xlabel("Lag (Trading Days)")
    ax.set_ylabel("IC")
    ax.set_title(title, fontsize=12, fontweight="bold")
    ax.legend(fontsize=8, loc="best")
    ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.3f"))

    path = CHART_DIR / save_name
    plt.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("IC Decay 已保存 -> %s", path)
    return str(path)


# ============================================================
#  4. TopN 组合净值曲线
# ============================================================

def plot_equity_curve(
    equity_dict: Dict[str, pd.Series],
    benchmark: Optional[pd.Series] = None,
    title: str = "Portfolio Equity Curve",
    save_name: str = "portfolio_equity.png",
    figsize=(14, 6),
) -> str:
    """
    组合净值曲线（多组合对比 + 可选基准）。

    参数
    ----------
    equity_dict : {portfolio_name: Series(date -> cum_return)}
    benchmark   : 基准净值 Series (optional)

    返回
    -------
    str 图片路径
    """
    _ensure_chart_dir()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=figsize, gridspec_kw={"height_ratios": [3, 1]})

    # 净值曲线
    for i, (name, eq) in enumerate(sorted(equity_dict.items())):
        if eq.empty:
            continue
        color = COLORS[i % len(COLORS)]
        ax1.plot(eq.index, eq.values, label=name, color=color, linewidth=1.0)

    if benchmark is not None and not benchmark.empty:
        ax1.plot(benchmark.index, benchmark.values, label="Benchmark",
                 color="gray", linewidth=0.8, linestyle="--", alpha=0.7)

    ax1.set_ylabel("Cumulative Return")
    ax1.set_title(title, fontsize=12, fontweight="bold")
    ax1.legend(fontsize=8, loc="upper left")
    ax1.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.2f"))
    ax1.axhline(y=1, color="gray", linestyle=":", linewidth=0.5)

    # 回撤曲线（取第一个组合）
    if equity_dict:
        first_eq = list(equity_dict.values())[0]
        if not first_eq.empty:
            rolling_max = first_eq.expanding().max()
            dd = (first_eq - rolling_max) / rolling_max
            ax2.fill_between(dd.index, dd.values, 0, color="red", alpha=0.3)
            ax2.plot(dd.index, dd.values, color="red", linewidth=0.8)
            ax2.set_ylabel("Drawdown")
            ax2.set_xlabel("Date")
            ax2.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.0f%%"))
            ax2.set_ylim(min(dd.min() - 0.05, -0.05), 0.05)

    path = CHART_DIR / save_name
    plt.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("净值曲线已保存 -> %s", path)
    return str(path)


# ============================================================
#  5. 因子相关矩阵热力图
# ============================================================

def plot_correlation_heatmap(
    corr_matrix: pd.DataFrame,
    title: str = "Factor Correlation Matrix",
    save_name: str = "factor_correlation.png",
    figsize=(10, 8),
) -> str:
    """
    因子相关系数矩阵热力图。
    """
    _ensure_chart_dir()
    fig, ax = plt.subplots(figsize=figsize)

    im = ax.imshow(corr_matrix.values, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto")

    ax.set_xticks(range(len(corr_matrix.columns)))
    ax.set_yticks(range(len(corr_matrix.index)))
    ax.set_xticklabels(corr_matrix.columns, fontsize=7, rotation=45, ha="right")
    ax.set_yticklabels(corr_matrix.index, fontsize=7)
    ax.set_title(title, fontsize=12, fontweight="bold")

    # 格内数值
    for i in range(len(corr_matrix.index)):
        for j in range(len(corr_matrix.columns)):
            val = corr_matrix.iloc[i, j]
            color = "white" if abs(val) > 0.5 else "black"
            ax.text(j, i, f"{val:.2f}", ha="center", va="center",
                    fontsize=6, color=color)

    plt.colorbar(im, ax=ax, label="Correlation", shrink=0.6)

    path = CHART_DIR / save_name
    plt.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("相关矩阵热力图已保存 -> %s", path)
    return str(path)


# ============================================================
#  6. 批量生成全部图表
# ============================================================

def generate_all_charts(
    daily_ic_dict: Dict[str, pd.DataFrame],
    rolling_ic_dict: Dict[str, pd.Series],
    decay_dict: Dict[str, pd.Series],
    equity_dict: Dict[str, pd.Series],
    corr_matrix: Optional[pd.DataFrame] = None,
) -> Dict[str, str]:
    """
    批量生成 4~5 张核心图表。

    返回
    -------
    {chart_name: file_path}
    """
    paths = {}

    if daily_ic_dict:
        p = plot_ic_heatmap(daily_ic_dict)
        if p:
            paths["ic_heatmap"] = p

    if rolling_ic_dict:
        p = plot_rolling_ic(rolling_ic_dict)
        if p:
            paths["rolling_ic"] = p

    if decay_dict:
        p = plot_decay_curve(decay_dict)
        if p:
            paths["ic_decay"] = p

    if equity_dict:
        p = plot_equity_curve(equity_dict)
        if p:
            paths["portfolio_equity"] = p

    if corr_matrix is not None and not corr_matrix.empty:
        p = plot_correlation_heatmap(corr_matrix)
        if p:
            paths["factor_correlation"] = p

    return paths


# ============================================================
#  简洁版图表（供 run_all.py 快速调用）
# ============================================================

def plot_rolling_ic_simple(factor_name: str, dates, values):
    """
    简洁版 Rolling IC 曲线（直接显示/保存）。
    """
    _ensure_chart_dir()
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(dates, values)
    ax.set_title(f"Rolling IC - {factor_name}")
    ax.set_xlabel("Date")
    ax.set_ylabel("IC")
    ax.grid(True)
    path = CHART_DIR / f"rolling_ic_{factor_name}.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return str(path)


def plot_factor_ic_bar(metrics_df, save_name="factor_ic_bar.png"):
    """
    因子 IC 横向柱状对比图。
    """
    _ensure_chart_dir()
    df = metrics_df.sort_values("ic") if "ic" in metrics_df.columns else metrics_df
    fig, ax = plt.subplots(figsize=(10, max(5, len(df) * 0.3)))
    ax.barh(df["factor_name"], df["ic"])
    ax.set_title("Factor IC Comparison")
    ax.axvline(x=0, color="gray", linestyle="-", linewidth=0.5)
    ax.grid(True, axis="x")
    path = CHART_DIR / save_name
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return str(path)


def plot_equity_curve_simple(equity, save_name="portfolio_equity_simple.png"):
    """
    简洁版净值曲线。
    """
    _ensure_chart_dir()
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(equity.index, equity.values)
    ax.set_title("TopN Portfolio Equity Curve")
    ax.grid(True)
    path = CHART_DIR / save_name
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return str(path)


def plot_decay_simple(decay_series, factor_name="", save_name="ic_decay_simple.png"):
    """
    简洁版 IC 衰减曲线。
    """
    _ensure_chart_dir()
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(decay_series.index, decay_series.values, marker="o")
    ax.set_title(f"IC Decay Curve{f' - {factor_name}' if factor_name else ''}")
    ax.set_xlabel("Lag (Days)")
    ax.set_ylabel("IC")
    ax.grid(True)
    path = CHART_DIR / save_name
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return str(path)
