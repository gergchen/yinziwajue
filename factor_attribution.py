"""
factor_attribution.py — 因子归因分析
====================================================
每天收盘后运行，分析每个因子选出的股票收益情况
输出: reports/factor_attribution_YYYYMMDD.json

用法:
    python factor_attribution.py              # 分析今日
    python factor_attribution.py --days 7     # 分析最近7天
"""
import sys, json, argparse
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding="utf-8")

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")
CACHE_FILE = PROJECT_ROOT / "data" / "cache" / "daily_full_factors.parquet"
ACCOUNT_FILE = PROJECT_ROOT / "paper_account.json"
SIGNAL_FILE = PROJECT_ROOT / "reports" / "latest_signal.json"
REPORT_DIR = PROJECT_ROOT / "reports"


def load_factor_data():
    """加载因子缓存数据"""
    df = pd.read_parquet(CACHE_FILE)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df["code"] = df["ts_code"].str.split(".").str[0]
    return df


def get_factor_names():
    """获取所有因子名称"""
    from config import BUY_FACTORS
    from factors.factory import list_factors
    return list_factors()


def calculate_factor_ic(df, factor_name, forward_days=1):
    """计算单个因子的IC（信息系数）"""
    if factor_name not in df.columns:
        return None

    # 计算未来N日收益
    df = df.copy()
    df["forward_return"] = df.groupby("ts_code")["close"].pct_change(forward_days).shift(-forward_days)

    # 按日期计算IC
    ic_series = []
    for date, group in df.groupby("trade_date"):
        if len(group) < 100:  # 样本太少跳过
            continue

        factor_values = group[factor_name].dropna()
        returns = group["forward_return"].dropna()

        # 对齐索引
        common_idx = factor_values.index.intersection(returns.index)
        if len(common_idx) < 50:
            continue

        corr = factor_values.loc[common_idx].corr(returns.loc[common_idx])
        if not np.isnan(corr):
            ic_series.append({"date": date, "ic": corr})

    if not ic_series:
        return None

    ic_df = pd.DataFrame(ic_series)
    return {
        "ic_mean": round(ic_df["ic"].mean(), 4),
        "ic_std": round(ic_df["ic"].std(), 4),
        "ic_ir": round(ic_df["ic"].mean() / ic_df["ic"].std(), 4) if ic_df["ic"].std() > 0 else 0,
        "ic_positive_rate": round((ic_df["ic"] > 0).mean() * 100, 1),
        "sample_days": len(ic_df)
    }


def analyze_held_stock_factors():
    """分析当前持仓股票的因子暴露"""
    if not ACCOUNT_FILE.exists():
        return {}

    with open(ACCOUNT_FILE, "r", encoding="utf-8") as f:
        acct = json.load(f)

    positions = acct.get("positions", {})
    if not positions:
        return {}

    df = load_factor_data()
    factor_names = get_factor_names()

    results = {}
    for code, pos in positions.items():
        stock_data = df[df["code"] == code].sort_values("trade_date")
        if stock_data.empty:
            continue

        latest = stock_data.iloc[-1]
        factor_scores = {}

        for factor in factor_names:
            if factor in latest.index:
                value = latest[factor]
                if not pd.isna(value):
                    factor_scores[factor] = round(float(value), 4)

        results[code] = {
            "name": pos.get("name", code),
            "qty": pos.get("qty", 0),
            "cost": pos.get("cost_price", 0),
            "factor_scores": factor_scores
        }

    return results


def run_attribution(days=1):
    """运行因子归因分析"""
    print("=" * 60)
    print(f"  因子归因分析  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 60)

    # 1. 加载数据
    print("\n[1/3] 加载因子数据...")
    df = load_factor_data()
    factor_names = get_factor_names()
    print(f"  因子数: {len(factor_names)}")
    print(f"  数据范围: {df['trade_date'].min().date()} ~ {df['trade_date'].max().date()}")

    # 2. 计算各因子IC
    print("\n[2/3] 计算因子IC...")
    factor_ics = {}
    for i, factor in enumerate(factor_names, 1):
        ic_result = calculate_factor_ic(df, factor, forward_days=1)
        if ic_result:
            factor_ics[factor] = ic_result
            status = "OK" if ic_result["ic_mean"] > 0.01 else "WEAK" if ic_result["ic_mean"] > 0 else "NEG"
            sys.stdout.write(f"  [{i}/{len(factor_names)}] {factor:<25} IC={ic_result['ic_mean']:+.4f} [{status}]\n")
            sys.stdout.flush()

    # 3. 分析持仓因子暴露
    print("\n[3/3] 分析持仓因子暴露...")
    held_factors = analyze_held_stock_factors()

    # 汇总
    report = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "factor_ics": factor_ics,
        "held_stock_factors": held_factors,
        "summary": {
            "total_factors": len(factor_ics),
            "positive_ic": sum(1 for v in factor_ics.values() if v["ic_mean"] > 0),
            "negative_ic": sum(1 for v in factor_ics.values() if v["ic_mean"] < 0),
            "strong_factors": [k for k, v in factor_ics.items() if v["ic_mean"] > 0.02],
            "weak_factors": [k for k, v in factor_ics.items() if v["ic_mean"] < 0],
        }
    }

    # 保存报告
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now().strftime("%Y%m%d")
    out_file = REPORT_DIR / f"factor_attribution_{date_str}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)

    # 打印摘要
    print(f"\n{'='*60}")
    print(f"  因子IC摘要")
    print(f"{'='*60}")

    # 按IC排序
    sorted_factors = sorted(factor_ics.items(), key=lambda x: x[1]["ic_mean"], reverse=True)

    print(f"\n  强因子 (IC > 0.02):")
    for name, ic in sorted_factors[:10]:
        if ic["ic_mean"] > 0.02:
            print(f"    {name:<25} IC={ic['ic_mean']:+.4f}  IR={ic['ic_ir']:.2f}  正率={ic['ic_positive_rate']:.0f}%")

    print(f"\n  弱因子 (IC < 0):")
    for name, ic in sorted_factors[-5:]:
        if ic["ic_mean"] < 0:
            print(f"    {name:<25} IC={ic['ic_mean']:+.4f}  IR={ic['ic_ir']:.2f}")

    print(f"\n  持仓因子暴露:")
    for code, info in held_factors.items():
        top_factors = sorted(info["factor_scores"].items(), key=lambda x: abs(x[1]), reverse=True)[:3]
        top_str = ", ".join([f"{k}={v}" for k, v in top_factors])
        print(f"    {code} {info['name']}: {top_str}")

    print(f"\n  报告已保存: {out_file}")
    print(f"{'='*60}")

    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="因子归因分析")
    parser.add_argument("--days", type=int, default=1, help="分析天数")
    args = parser.parse_args()

    run_attribution(days=args.days)
