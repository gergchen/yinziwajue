"""
factor_scanner.py — 每日因子有效性扫描
====================================================
每天盘后运行，计算所有因子的IC，输出有效因子权重
次日信号生成使用扫描结果

用法:
    python factor_scanner.py              # 扫描并输出结果
    python factor_scanner.py --apply      # 扫描并应用到配置
"""
import sys, json, argparse
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding="utf-8")

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
from config import BUY_FACTORS

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")
CACHE_FILE = PROJECT_ROOT / "data" / "cache" / "daily_full_factors.parquet"
SCAN_RESULT_FILE = PROJECT_ROOT / "reports" / "factor_scan_result.json"
FACTOR_WEIGHT_FILE = PROJECT_ROOT / "reports" / "dynamic_factor_weights.json"


def calculate_factor_ic(df, factor_name, forward_days=1, min_samples=50):
    """计算单个因子的IC"""
    if factor_name not in df.columns:
        return None
    
    # 计算未来收益
    df = df.copy()
    df["forward_return"] = df.groupby("ts_code")["close"].pct_change(forward_days).shift(-forward_days)
    
    # 按日期计算IC
    ic_series = []
    for date, group in df.groupby("trade_date"):
        if len(group) < 100:
            continue
        
        factor_values = group[factor_name].dropna()
        returns = group["forward_return"].dropna()
        
        common_idx = factor_values.index.intersection(returns.index)
        if len(common_idx) < min_samples:
            continue
        
        # 分位数归一化后再计算IC（消除极端值影响）
        factor_rank = factor_values.loc[common_idx].rank(pct=True)
        returns_rank = returns.loc[common_idx].rank(pct=True)
        
        corr = factor_rank.corr(returns_rank)
        if not np.isnan(corr):
            ic_series.append({"date": date, "ic": corr})
    
    if not ic_series:
        return None
    
    ic_df = pd.DataFrame(ic_series)
    
    # 计算滚动IC（最近20天）
    recent_ic = ic_df.tail(20)
    
    return {
        "ic_mean": round(ic_df["ic"].mean(), 4),
        "ic_std": round(ic_df["ic"].std(), 4),
        "ic_ir": round(ic_df["ic"].mean() / ic_df["ic"].std(), 4) if ic_df["ic"].std() > 0 else 0,
        "ic_recent": round(recent_ic["ic"].mean(), 4),
        "ic_positive_rate": round((ic_df["ic"] > 0).mean() * 100, 1),
        "sample_days": len(ic_df),
        "trend": "up" if ic_df["ic"].tail(5).mean() > ic_df["ic"].tail(20).mean() else "down"
    }


def normalize_factor_values(df, factor_name):
    """分位数归一化（消除极端值影响）"""
    if factor_name not in df.columns:
        return df
    
    # 按日期分组归一化
    df[f"{factor_name}_rank"] = df.groupby("trade_date")[factor_name].rank(pct=True)
    return df


def detect_outliers(df, factor_name, lower=0.01, upper=0.99):
    """检测并标记异常值"""
    if factor_name not in df.columns:
        return df
    
    # 按日期分组检测
    q_low = df.groupby("trade_date")[factor_name].quantile(lower)
    q_high = df.groupby("trade_date")[factor_name].quantile(upper)
    
    # 标记异常值
    df[f"{factor_name}_outlier"] = False
    for date in df["trade_date"].unique():
        mask = df["trade_date"] == date
        low = q_low.get(date, 0)
        high = q_high.get(date, 0)
        df.loc[mask & ((df[factor_name] < low) | (df[factor_name] > high)), f"{factor_name}_outlier"] = True
    
    return df


def scan_all_factors(apply=False):
    """扫描所有因子的有效性"""
    print("=" * 60)
    print(f"  因子有效性扫描  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 60)
    
    # 1. 加载数据
    print("\n[1/4] 加载因子数据...")
    df = pd.read_parquet(CACHE_FILE)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df["code"] = df["ts_code"].str.split(".").str[0]
    print(f"  数据量: {len(df):,} 行")
    print(f"  日期范围: {df['trade_date'].min().date()} ~ {df['trade_date'].max().date()}")
    
    # 2. 获取所有因子
    from factors.factory import list_factors
    all_factors = list_factors()
    print(f"  因子总数: {len(all_factors)}")
    
    # 3. 计算每个因子的IC
    print("\n[2/4] 计算因子IC...")
    factor_ics = {}
    
    for i, factor in enumerate(all_factors, 1):
        ic_result = calculate_factor_ic(df, factor, forward_days=1)
        if ic_result:
            factor_ics[factor] = ic_result
            status = "OK" if ic_result["ic_mean"] > 0.02 else "WEAK" if ic_result["ic_mean"] > 0 else "NEG"
            sys.stdout.write(f"  [{i}/{len(all_factors)}] {factor:<25} IC={ic_result['ic_mean']:+.4f} [{status}]\n")
            sys.stdout.flush()
    
    # 4. 分类因子
    print("\n[3/4] 分类因子...")
    
    strong_factors = {k: v for k, v in factor_ics.items() if v["ic_mean"] > 0.02}
    weak_factors = {k: v for k, v in factor_ics.items() if 0 < v["ic_mean"] <= 0.02}
    negative_factors = {k: v for k, v in factor_ics.items() if v["ic_mean"] < 0}
    
    print(f"  强因子 (IC > 0.02): {len(strong_factors)}")
    print(f"  弱因子 (0 < IC <= 0.02): {len(weak_factors)}")
    print(f"  负因子 (IC < 0): {len(negative_factors)}")
    
    # 5. 生成动态权重
    print("\n[4/4] 生成动态权重...")
    
    # 归一化IC为权重
    total_ic = sum(abs(v["ic_mean"]) for v in factor_ics.values() if v["ic_mean"] > 0)
    
    # 只使用强因子 (abs(IC) > 0.02), 过滤弱因子减少噪声
    IC_THRESHOLD = 0.02
    strong_only = {k: v for k, v in factor_ics.items() if abs(v["ic_mean"]) > IC_THRESHOLD}
    total_ic_strong = sum(abs(v["ic_mean"]) for v in strong_only.values())
    print(f"  Filtered: {len(factor_ics)} -> {len(strong_only)} strong factors (abs(IC) > {IC_THRESHOLD})")

    dynamic_weights = {}
    for factor, ic in strong_only.items():
        weight = abs(ic["ic_mean"]) / total_ic_strong if total_ic_strong > 0 else 0
        direction = "long" if ic["ic_mean"] > 0 else "short"
        dynamic_weights[factor] = {
            "weight": round(weight, 4),
            "direction": direction,
            "ic": ic["ic_mean"],
            "trend": ic["trend"]
        }
    
    # 6. 保存结果
    scan_result = {
        "scan_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_factors": len(all_factors),
        "scanned_factors": len(factor_ics),
        "strong_factors": len(strong_factors),
        "weak_factors": len(weak_factors),
        "negative_factors": len(negative_factors),
        "factor_ics": factor_ics,
        "dynamic_weights": dynamic_weights,
        "top5_factors": sorted(strong_factors.items(), key=lambda x: x[1]["ic_mean"], reverse=True)[:5]
    }
    
    SCAN_RESULT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SCAN_RESULT_FILE, "w", encoding="utf-8") as f:
        json.dump(scan_result, f, ensure_ascii=False, indent=2, default=str)
    
    # 保存动态权重（供信号生成使用）
    with open(FACTOR_WEIGHT_FILE, "w", encoding="utf-8") as f:
        json.dump(dynamic_weights, f, ensure_ascii=False, indent=2)
    
    # 7. 打印摘要
    print(f"\n{'='*60}")
    print(f"  扫描结果摘要")
    print(f"{'='*60}")
    
    print(f"\n  强因子 (推荐使用):")
    for factor, ic in sorted(strong_factors.items(), key=lambda x: x[1]["ic_mean"], reverse=True):
        weight = dynamic_weights.get(factor, {}).get("weight", 0)
        print(f"    {factor:<25} IC={ic['ic_mean']:+.4f}  权重={weight:.4f}  趋势={ic['trend']}")
    
    print(f"\n  负因子 (建议反转或淘汰):")
    for factor, ic in sorted(negative_factors.items(), key=lambda x: x[1]["ic_mean"]):
        action = "反转" if ic["ic_mean"] < -0.01 else "淘汰"
        print(f"    {factor:<25} IC={ic['ic_mean']:+.4f}  建议={action}")
    
    print(f"\n  结果已保存:")
    print(f"    扫描报告: {SCAN_RESULT_FILE}")
    print(f"    动态权重: {FACTOR_WEIGHT_FILE}")
    
    if apply:
        print(f"\n  [!] 动态权重已应用，下次信号生成将使用新权重")
    
    print(f"\n{'='*60}")
    
    return scan_result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="每日因子有效性扫描")
    parser.add_argument("--apply", action="store_true", help="应用动态权重到配置")
    args = parser.parse_args()
    
    scan_all_factors(apply=args.apply)
