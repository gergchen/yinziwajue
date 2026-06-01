"""
因子报告生成器
============================================================
职责: 将因子 IC、稳定性、回测结果输出为可读的 Markdown 报告。
============================================================
"""
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd
import numpy as np

from config import REPORT_DIR

logger = logging.getLogger(__name__)


def generate_factor_report(
    factor_name: str,
    ic_summary: dict,
    decay_series: Optional[pd.Series] = None,
    backtest_result: Optional[dict] = None,
    save: bool = True,
) -> str:
    """
    生成单个因子的 Markdown 研究报告。

    参数
    ----------
    factor_name      : 因子名
    ic_summary       : IC 汇总 dict
    decay_series     : IC 衰减曲线 Series
    backtest_result  : 回测结果 dict
    save             : 是否保存到文件

    返回
    -------
    str 报告 Markdown 文本
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"# 因子报告: {factor_name}",
        f"",
        f"**生成时间**: {now}",
        f"",
        f"---",
        f"",
        f"## 1. IC 分析",
        f"",
        f"| 指标 | 值 |",
        f"|------|-----|",
    ]

    # IC 指标表格
    ic_fields = {
        "mean_ic": "均值 IC",
        "std_ic": "IC 标准差",
        "ic_ir_ic": "IC_IR",
        "positive_ratio_ic": "IC 为正占比",
        "abs_gt_2pct_ic": "|IC|>0.02 占比",
        "mean_rank_ic": "均值 RankIC",
        "ic_ir_rank_ic": "RankIC_IR",
    }
    for key, label in ic_fields.items():
        val = ic_summary.get(key)
        if val is not None and not (isinstance(val, float) and np.isnan(val)):
            lines.append(f"| {label} | {val:.4f} |")
        else:
            lines.append(f"| {label} | N/A |")

    # IC 衰减
    if decay_series is not None and not decay_series.empty:
        lines.extend([
            f"",
            f"## 2. IC 衰减",
            f"",
            f"| 滞后天数 | IC |",
            f"|----------|-----|",
        ])
        for lag, val in decay_series.items():
            lines.append(f"| {lag} | {val:.4f} |")

    # 回测结果
    if backtest_result and backtest_result.get("summary"):
        s = backtest_result["summary"]
        lines.extend([
            f"",
            f"## 3. 回测表现 (Top 30 等权)",
            f"",
            f"| 指标 | 值 |",
            f"|------|-----|",
            f"| 总收益率 | {s.get('total_return', 0):.2%} |",
            f"| 年化收益 | {s.get('annual_return', 0):.2%} |",
            f"| 年化波动 | {s.get('annual_vol', 0):.2%} |",
            f"| Sharpe | {s.get('sharpe', 0):.3f} |",
            f"| 最大回撤 | {s.get('max_drawdown', 0):.2%} |",
            f"| 胜率 | {s.get('win_rate', 0):.2%} |",
            f"| Calmar | {s.get('calmar', 0):.3f} |",
        ])
        if "information_ratio" in s:
            lines.append(f"| 信息比 | {s['information_ratio']:.3f} |")

    lines.extend([
        f"",
        f"---",
        f"",
        f"*报告由 AStock Alpha Lab V1 自动生成*",
        f"*本报告不构成任何投资建议*",
    ])

    report = "\n".join(lines)

    if save:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        path = REPORT_DIR / f"factor_{factor_name}.md"
        path.write_text(report, encoding="utf-8")
        logger.info("报告已保存 -> %s", path)

    return report


def generate_full_report(
    all_ic_summaries: Dict[str, dict],
    backtest_results: Optional[Dict[str, dict]] = None,
    selected_factors: Optional[List[str]] = None,
    save: bool = True,
) -> str:
    """
    生成全因子汇总报告（含因子对比表格）。
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"# AStock Alpha Lab V1 — 全因子研究报告",
        f"",
        f"**生成时间**: {now}",
        f"**因子数**: {len(all_ic_summaries)}",
        f"",
        f"---",
        f"",
        f"## 因子 IC 对比",
        f"",
        f"| 因子 | Mean IC | IC_IR | RankIC_IR | |IC|>0.02 占比 | Sharpe |",
        f"|------|---------|-------|-----------|-------------|--------|",
    ]

    # 按 IC_IR 排序
    sorted_factors = sorted(
        all_ic_summaries.items(),
        key=lambda x: abs(x[1].get("ic_ir_ic", 0)),
        reverse=True,
    )

    for name, s in sorted_factors:
        mean_ic = s.get("mean_ic", 0)
        ic_ir = s.get("ic_ir_ic", 0)
        rank_ic_ir = s.get("ic_ir_rank_ic", 0)
        abs_gt = s.get("abs_gt_2pct_ic", 0)

        if backtest_results and name in backtest_results:
            sharpe = backtest_results[name].get("summary", {}).get("sharpe", 0)
        else:
            sharpe = 0

        lines.append(
            f"| {name} | {mean_ic:.4f} | {ic_ir:.3f} | {rank_ic_ir:.3f} | "
            f"{abs_gt:.2%} | {sharpe:.3f} |"
        )

    # 有效因子
    if selected_factors:
        lines.extend([
            f"",
            f"## ✅ 通过筛选的因子",
            f"",
        ])
        for f in selected_factors:
            lines.append(f"- **{f}**")

    lines.extend([
        f"",
        f"---",
        f"",
        f"*报告由 AStock Alpha Lab V1 自动生成*",
        f"*本报告不构成任何投资建议*",
    ])

    report = "\n".join(lines)

    if save:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        path = REPORT_DIR / "full_report.md"
        path.write_text(report, encoding="utf-8")
        logger.info("全因子报告已保存 -> %s", path)

    return report


def generate_simple_report(
    factor_results: dict,
    portfolio_curve: Optional[pd.Series] = None,
    selected_factors: Optional[list] = None,
) -> str:
    """
    简易版报告（供 run_all.py 一键调用）。

    参数
    ----------
    factor_results   : {因子名: {"IC": float, "RankIC": float}}
    portfolio_curve  : 净值曲线
    selected_factors : 通过筛选的因子列表

    返回
    -------
    str 报告文件路径
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "---",
        "---",
        "# AStock Alpha Lab V1",
        "=" * 60,
        "",
        f"**生成时间**: {now}",
        f"**因子总数**: {len(factor_results)}",
        f"**通过筛选**: {len(selected_factors) if selected_factors else 0}",
        "",
        "---",
        "",
        "## 因子表现",
        "",
        "| 因子 | IC | RankIC | |IC|>0.02 |",
        "|------|----|--------|----------|",
    ]

    for k, v in sorted(factor_results.items(), key=lambda x: -abs(x[1].get("IC", 0))):
        ic = v.get("IC", 0)
        rank_ic = v.get("RankIC", 0)
        flag = "[Y]" if abs(ic) > 0.02 else " "
        lines.append(f"| {k} | {ic:.4f} | {rank_ic:.4f} | {flag} |")

    if selected_factors:
        lines.extend([
            "",
            "## 通过筛选的因子",
            "",
        ])
        for f in selected_factors:
            lines.append(f"- {f}  (|IC| > 0.02)")

    if portfolio_curve is not None and len(portfolio_curve) > 0:
        from evaluation.metrics import portfolio_summary
        returns = portfolio_curve.pct_change().dropna() if portfolio_curve.iloc[0] != 0 else portfolio_curve
        try:
            summary = portfolio_summary(portfolio_curve, returns)
            lines.extend([
                "",
                "## 组合表现",
                "",
                f"| 指标 | 值 |",
                f"|------|-----|",
                f"| 总收益率 | {summary.get('total_return', 0):.2%} |",
                f"| 年化收益 | {summary.get('annual_return', 0):.2%} |",
                f"| Sharpe | {summary.get('sharpe', 0):.3f} |",
                f"| 最大回撤 | {summary.get('max_drawdown', 0):.2%} |",
                f"| 胜率 | {summary.get('win_rate', 0):.2%} |",
            ])
        except Exception:
            lines.extend([
                "",
                "## 组合表现",
                f"```",
                f"{portfolio_curve.tail(20).to_string()}",
                f"```",
            ])

    lines.extend([
        "",
        "---",
        "",
        "*本报告不构成任何投资建议*",
    ])

    report = "\n".join(lines)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORT_DIR / "full_report.md"
    path.write_text(report, encoding="utf-8")
    print(f"  报告 -> {path}")
    return str(path)


def generate_enhanced_report(
    factor_results: dict,
    selected_factors: list,
    portfolio_result: dict,
    chart_paths: dict,
    data_range: tuple,
    run_id: str,
    elapsed_s: float,
    save: bool = True,
) -> str:
    """
    增强版全因子报告（含图表引用 + Factor DB 状态）。

    参数
    ----------
    factor_results   : {因子名: IC_summary_dict}
    selected_factors : 通过筛选的因子列表
    portfolio_result : 回测结果 dict
    chart_paths      : {chart_name: file_path}
    data_range       : (start_date, end_date)
    run_id           : 运行 ID
    elapsed_s        : 耗时秒数
    save             : 是否保存文件

    返回
    -------
    str 报告文件路径
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "---",
        "---",
        "# AStock Alpha Lab V1  Enhanced Report",
        "=" * 60,
        "",
        f"**运行 ID**: {run_id}",
        f"**生成时间**: {now}",
        f"**数据范围**: {data_range[0]} -> {data_range[1]}",
        f"**耗时**: {elapsed_s:.1f}s",
        f"**因子总数**: {len(factor_results)}",
        f"**通过 |IC|>0.02**: {len(selected_factors)}",
        "",
        "---",
        "",
        "## 1. 因子 IC 表现",
        "",
        "| 因子 | Mean IC | Std IC | IC_IR | RankIC_IR | |IC|>0.02 | Sharpe |",
        "|------|---------|--------|-------|-----------|---------|--------|",
    ]

    # 按 IC_IR 排序
    sorted_factors = sorted(
        factor_results.items(),
        key=lambda x: abs(x[1].get("ic_ir_ic", 0)) if x[1] else 0,
        reverse=True,
    )

    for name, s in sorted_factors:
        if not s:
            lines.append(f"| {name} | — | — | — | — | — | — |")
            continue
        mean_ic = s.get("mean_ic", 0)
        std_ic = s.get("std_ic", 0)
        ic_ir = s.get("ic_ir_ic", 0)
        rank_ic_ir = s.get("ic_ir_rank_ic", 0)
        abs_gt = s.get("abs_gt_2pct_ic", 0)
        sharpe = 0

        # 尝试找回测结果
        try:
            if portfolio_result and portfolio_result.get("summary"):
                sharpe = portfolio_result["summary"].get("sharpe", 0)
        except Exception:
            pass

        lines.append(
            f"| {name} | {mean_ic:.4f} | {std_ic:.4f} | {ic_ir:.3f} | "
            f"{rank_ic_ir:.3f} | {abs_gt:.2%} | {sharpe:.3f} |"
        )

    # 2. 图表
    if chart_paths:
        lines.extend(["", "## 2. 可视化图表", ""])

        # 使用相对路径
        chart_dir_name = "charts"
        for chart_name, path in sorted(chart_paths.items()):
            rel_path = path.replace("\\", "/")
            # 取相对于报告目录的路径
            if "reports/" in rel_path:
                rel_path = rel_path.split("reports/")[-1]
            lines.append(f"### {chart_name}")
            lines.append("")
            lines.append(f"![]({rel_path})")
            lines.append("")

    # 3. 筛选
    if selected_factors:
        lines.extend(["", "## 3. 通过筛选的因子", ""])
        for f in selected_factors:
            s = factor_results.get(f, {})
            ic = s.get("mean_ic", 0) if s else 0
            lines.append(f"- **{f}**  (Mean IC = {ic:.4f})")
    else:
        lines.extend(["", "## 3. 因子筛选", "", "无因子通过 |IC| > 0.02 阈值。", ""])

    # 4. 组合表现
    if portfolio_result and portfolio_result.get("summary"):
        s = portfolio_result["summary"]
        lines.extend([
            "",
            "## 4. 组合表现 (Top30)",
            "",
            "| 指标 | 值 |",
            "|------|-----|",
            f"| 总收益率 | {s.get('total_return', 0):.2%} |",
            f"| 年化收益 | {s.get('annual_return', 0):.2%} |",
            f"| 年化波动 | {s.get('annual_vol', 0):.2%} |",
            f"| Sharpe | {s.get('sharpe', 0):.3f} |",
            f"| 最大回撤 | {s.get('max_drawdown', 0):.2%} |",
            f"| 胜率 | {s.get('win_rate', 0):.2%} |",
            f"| Calmar | {s.get('calmar', 0):.3f} |",
        ])
        if "information_ratio" in s:
            lines.append(f"| 信息比 | {s['information_ratio']:.3f} |")
    else:
        lines.extend(["", "## 4. 组合表现", "", "回测未产生有效结果。", ""])

    # 5. Factor DB
    lines.extend([
        "",
        "## 5. Factor DB",
        "",
        f"Factor DB (`data/factor_db.duckdb`) 已保存本次运行的因子指标和组合表现。",
        "",
        "查询示例:",
        "",
        "```python",
        "from data.factor_db import query_factor_metrics, query_portfolios",
        "",
        "# 查询因子 IC 历史",
        "df = query_factor_metrics(factor_name='momentum_20')",
        "",
        "# 查询组合表现",
        "df = query_portfolios(portfolio_name='top30_composite')",
        "```",
    ])

    lines.extend([
        "",
        "---",
        "",
        "*本报告由 AStock Alpha Lab V1 自动生成，不构成任何投资建议。*",
    ])

    report = "\n".join(lines)

    if save:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        path = REPORT_DIR / "full_report.md"
        path.write_text(report, encoding="utf-8")
        print(f"  [Y] 报告已保存 -> {path}")

    return str(REPORT_DIR / "full_report.md")
