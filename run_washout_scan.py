#!/usr/bin/env python3
"""
洗盘检测扫描器 -- 扫描全市场识别洗盘接近尾声的个股
============================================================
用法:
    python run_washout_scan.py                          # 默认显示前30
    python run_washout_scan.py --top-n 50               # 显示前50
    python run_washout_scan.py --min-score 0.6          # 只看评分>0.6
    python run_washout_scan.py --save                   # 保存结果到 reports/
    python run_washout_scan.py --csv                    # 也输出 CSV
============================================================
"""
import sys, os, json, argparse
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data.loader import load_data
from factors.factory import list_factors, get_factor

REPORTS_DIR = PROJECT_ROOT / "reports"


def safe_compute(df: pd.DataFrame, factor_name: str) -> pd.Series:
    """安全计算单个因子"""
    try:
        f = get_factor(factor_name)
        return f.compute(df).fillna(0)
    except Exception as e:
        print(f"  [!] {factor_name} 计算失败: {e}")
        return pd.Series(0.0, index=df.index)


def scan_washout(top_n: int = 30, min_score: float = 0.0) -> pd.DataFrame:
    """执行全市场洗盘检测扫描"""

    today_str = datetime.now().strftime("%Y-%m-%d")
    print(f"{'='*65}")
    print(f"  [Washout Scan] 洗盘检测扫描  |  {today_str}")
    print(f"{'='*65}")

    # 1. Load data
    print("\n[1/4] 加载数据 ...", end=" ")
    df = load_data(use_cache=False)
    df = df.replace([np.inf, -np.inf], np.nan)
    last_date = df["trade_date"].max()
    n_stocks = df["ts_code"].nunique()
    print(f"{n_stocks} 只股票, 数据至 {last_date.date()}")

    # 2. Compute washout factors
    washout_factors = [
        "decline_fade", "washout_composite",
    ]

    print("\n[2/4] 计算洗盘因子 ...")
    for name in washout_factors:
        print(f"  -> {name} ...", end=" ")
        df[name] = safe_compute(df, name)
        print(f"OK (均值={df[name].mean():.4f})")

    # 3. Latest day ranking
    print(f"\n[3/4] 最新交易日 ({last_date.date()}) 排名 ...")
    latest = df[df["trade_date"] == last_date].copy()

    if latest.empty:
        print("  [X] 最新交易日无数据")
        return pd.DataFrame()

    # 各因子排名（百分位）
    for name in washout_factors:
        col = f"{name}_rank"
        latest[col] = latest[name].rank(pct=True)

    # 综合排名 (排除 composite 自身，用5个子因子)
    sub_factors = [n for n in washout_factors if n != "washout_composite"]
    latest["washout_rank"] = latest[[f"{n}_rank" for n in sub_factors]].mean(axis=1)

    # 筛选排序
    candidates = latest.sort_values("washout_rank", ascending=False)
    candidates = candidates[candidates["washout_composite"] >= min_score]

    # Top N
    top = candidates.head(top_n).copy()

    print(f"  [OK] 筛选出 {len(top)} 只候选股票")

    # 4. Build result
    print(f"\n[4/4] 生成报告 ...")

    result_cols = [
        "ts_code", "close", "vol", "amount",
        "decline_fade", "washout_composite",
    ]

    result = top[result_cols].copy()
    # Round
    for c in result.columns:
        if c in ("ts_code",):
            continue
        result[c] = result[c].round(4)

    return result


def print_report(result: pd.DataFrame):
    """打印扫描报告"""
    if result.empty:
        print("\n[-] 无符合条件的股票")
        return

    print(f"\n{'='*110}")
    print(f"  洗盘检测扫描结果")
    print(f"{'='*110}")

    # 表头
    header = (
        f"{'#':<4} {'代码':<14} {'收盘':<8} {'量(万)':<10}"
        f" {'衰减':<10}{'综合':<10}"
    )
    print(f"\n{header}")
    print(f"  {'-'*106}")

    for idx, (_, row) in enumerate(result.iterrows(), 1):
        code = str(row["ts_code"]).split(".")[0] if "." in str(row["ts_code"]) else str(row["ts_code"])
        vol_wan = row["vol"] / 10000 if pd.notna(row["vol"]) else 0

        print(
            f"  {idx:<4} {code:<14} {row['close']:<8.2f} {vol_wan:<10.0f}"
            f" {row['decline_fade']:<10.4f} {row['washout_composite']:<10.4f}"
        )

    print(f"\n  因子说明:")
    print(f"    衰减=下跌衰减(高=跌不动, Q5=+0.324%/日) | 综合=decline_fade(单因子)")
    print(f"{'='*110}\n")


def analyze_top_stocks(result: pd.DataFrame, n_detail: int = 5):
    """对前N只股票做详细解读"""
    print(f"\n{'='*65}")
    print(f"  前 {min(n_detail, len(result))} 只个股详细诊断")
    print(f"{'='*65}")

    for idx, (_, row) in enumerate(result.head(n_detail).iterrows(), 1):
        code = str(row["ts_code"]).split(".")[0] if "." in str(row["ts_code"]) else str(row["ts_code"])

        # 生成诊断文本
        tags = []
        if row["decline_fade"] > 0.6:
            tags.append("[衰减] 下跌力度明显减弱，洗盘可能接近尾声")

        total = row["washout_composite"]

        # 阶段判断
        if total > 0.7:
            stage = "【洗盘尾声】随时可能拉升"
        elif total > 0.55:
            stage = "【洗盘后期】密切关注"
        elif total > 0.4:
            stage = "【洗盘中期】继续观察"
        else:
            stage = "【洗盘初期】尚未完成"

        print(f"\n  {idx}. {code}  |  综合评分: {total:.4f}  |  {stage}")
        if tags:
            for t in tags:
                print(f"     {t}")


def save_report(result: pd.DataFrame, fmt: str = "json"):
    """保存结果到文件"""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    if fmt == "json":
        path = REPORTS_DIR / f"washout_scan_{ts}.json"
        records = []
        for _, r in result.iterrows():
            code = str(r["ts_code"]).split(".")[0] if "." in str(r["ts_code"]) else str(r["ts_code"])
            records.append({
                "code": code,
                "close": round(float(r["close"]), 2),
                "decline_fade": round(float(r["decline_fade"]), 4),
                "washout_composite": round(float(r["washout_composite"]), 4),
            })
        with open(path, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        print(f"  [OK] 已保存: {path}")

    csv_path = REPORTS_DIR / f"washout_scan_{ts}.csv"
    result.to_csv(csv_path, index=False, encoding="utf-8-sig")
    print(f"  [OK] 已保存: {csv_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="洗盘检测扫描器")
    parser.add_argument("--top-n", type=int, default=30, help="显示前N只")
    parser.add_argument("--min-score", type=float, default=0.0, help="最低综合评分")
    parser.add_argument("--save", action="store_true", help="保存结果")
    parser.add_argument("--csv", action="store_true", help="同时保存CSV")
    args = parser.parse_args()

    result = scan_washout(top_n=args.top_n, min_score=args.min_score)

    if result.empty:
        print("\n[-] 扫描未找到符合条件的股票")
        sys.exit(0)

    # 显示
    print_report(result)
    analyze_top_stocks(result, n_detail=10)

    # 保存
    if args.save or args.csv:
        save_report(result, fmt="json" if args.save else "csv")
