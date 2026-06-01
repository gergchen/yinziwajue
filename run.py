#!/usr/bin/env python3
"""
AStock Alpha Lab V1 — 一键执行入口
============================================================
流程:
  1. 检查 / 下载数据
  2. 计算全部 20 个因子
  3. 评估 IC / RankIC / IC_IR
  4. 因子筛选（基于 IC 阈值）
  5. Top 30 组合回测
  6. 生成因子报告

用法:
  python run.py                 # 完整流程
  python run.py --skip-download # 跳过下载（使用已有数据）
  python run.py --factor momentum_20  # 仅运行单个因子
============================================================
"""
import sys
import argparse
import logging

import pandas as pd
import numpy as np

from config import DATA_DIR, TOP_N
from data.loader import load_data, get_date_range
from data.storage import check_data_exists, summary
from factors.factory import compute_all_factors, list_factors, factor_summary
from evaluation.ic import calc_ic_by_date, calc_ic_summary
from evaluation.stability import ic_decay
from backtest.engine import run_backtest
from selection.filter import filter_by_ic, rank_factors_by_ic_ir
from selection.correlation import factor_correlation, find_highly_correlated_pairs
from report.generator import generate_factor_report, generate_full_report

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("run")


def parse_args():
    parser = argparse.ArgumentParser(description="AStock Alpha Lab V1")
    parser.add_argument("--skip-download", action="store_true", help="跳过数据下载")
    parser.add_argument("--factor", type=str, default=None, help="仅运行指定因子")
    parser.add_argument("--top-n", type=int, default=TOP_N, help="选股数量")
    parser.add_argument("--info", action="store_true", help="仅显示数据 + 因子信息")
    return parser.parse_args()


def main():
    args = parse_args()

    print(SEPARATOR)
    print("  AStock Alpha Lab V1 — 因子研究系统")
    print("  ==================================")
    print(SEPARATOR)

    # ── 0. 数据准备 ──────────────────────────────────────────
    if not check_data_exists() and not args.skip_download:
        print("\n  下载数据中...")
        from data.download import download_all
        df_raw = download_all()
        if df_raw.empty:
            logger.error("数据下载失败，退出")
            return
    elif args.info:
        print(summary())
        print()
        print(factor_summary())
        return

    # ── 1. 加载数据 ──────────────────────────────────────────
    logger.info("加载数据...")
    df = load_data()
    date_min, date_max = get_date_range(df)
    n_stocks = df["ts_code"].nunique()
    n_days = df["trade_date"].nunique()
    logger.info("数据: %s 只股票, %s 个交易日, %s -> %s",
                n_stocks, n_days, date_min.date(), date_max.date())

    # ── 2. 因子计算 ──────────────────────────────────────────
    if args.factor:
        factor_names = [args.factor]
    else:
        factor_names = list_factors()

    logger.info("计算 %s 个因子...", len(factor_names))
    df = compute_all_factors(df, factor_names)
    logger.info("因子计算完成，当前列: %s", df.columns.tolist())

    # ── 3. 逐因子评估 ────────────────────────────────────────
    logger.info("开始因子评估...")
    all_ic_summaries = {}
    all_bt_results = {}

    for fname in factor_names:
        if fname not in df.columns or df[fname].isna().all():
            logger.warning("因子 %s 无有效值，跳过", fname)
            continue

        # 3a. IC 分析
        daily_ic = calc_ic_by_date(df, fname)
        ic_summary = calc_ic_summary(daily_ic)
        all_ic_summaries[fname] = ic_summary

        # 3b. IC 衰减
        decay = ic_decay(df, fname, max_lag=10)

        # 3c. 回测
        try:
            bt = run_backtest(df, fname, top_n=args.top_n)
            all_bt_results[fname] = bt
        except Exception as e:
            logger.error("因子 %s 回测失败: %s", fname, e)
            bt = None

        # 3d. 单因子报告
        generate_factor_report(fname, ic_summary, decay, bt)

        mean_ic = ic_summary.get("mean_ic", 0)
        ic_ir = ic_summary.get("ic_ir_ic", 0)
        sharpe = bt["summary"].get("sharpe", 0) if bt else 0
        logger.info("  %-25s  Mean IC=% .4f  IC_IR=% .3f  Sharpe=% .3f",
                    fname, mean_ic, ic_ir, sharpe)

    # ── 4. 因子筛选 ──────────────────────────────────────────
    selected = filter_by_ic(all_ic_summaries)
    ranked = rank_factors_by_ic_ir(all_ic_summaries)

    print(f"\n{'='*60}")
    print(f"  因子筛选结果")
    print(f"{'='*60}")
    print(f"  通过 IC 阈值筛选: {len(selected)} 个")
    for f in selected:
        print(f"    ✅ {f}")
    print(f"\n  IC_IR 排名 Top 10:")
    for i, f in enumerate(ranked[:10], 1):
        s = all_ic_summaries.get(f, {})
        ic_ir = s.get("ic_ir_ic", 0)
        print(f"    {i:2d}. {f:25s}  IC_IR={ic_ir:.3f}")

    # ── 5. 因子相关性分析 ────────────────────────────────────
    if len(factor_names) > 1:
        logger.info("计算因子相关矩阵...")
        corr = factor_correlation(df, factor_names)
        pairs = find_highly_correlated_pairs(corr)
        if pairs:
            print(f"\n  高相关因子对 (|r| > 0.7):")
            for a, b, r in pairs:
                print(f"    {a:25s}  <->  {b:25s}  r={r:.3f}")

    # ── 6. 全因子报告 ────────────────────────────────────────
    generate_full_report(all_ic_summaries, all_bt_results, selected)

    print(f"\n{'='*60}")
    print(f"  完成! 报告已保存至 reports/ 目录")
    print(f"{'='*60}")


SEPARATOR = "=" * 60


if __name__ == "__main__":
    main()
