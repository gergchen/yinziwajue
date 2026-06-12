"""
rebuild_factor_cache.py — 增量/全量因子缓存更新
====================================================
默认增量模式：只计算最近200天，~4分钟
全量模式：计算全部历史，~26分钟

用法:
    python rebuild_factor_cache.py              # 增量更新（默认）
    python rebuild_factor_cache.py --full       # 全量重建
    python rebuild_factor_cache.py --days 200   # 自定义窗口
"""
import sys, time, argparse
sys.path.insert(0, r"d:\claude\yinziwajue")

import pandas as pd
import numpy as np
from pathlib import Path

CACHE_FILE = Path(r"d:\claude\yinziwajue\data\cache\daily_full_factors.parquet")
RAW_FILE = Path(r"d:\claude\yinziwajue\data\raw\daily.parquet")
DEFAULT_WINDOW = 200  # 覆盖最大因子窗口 momentum_120 + 安全余量


def load_raw(window_days=None):
    """加载原始数据，可选只取最近N天"""
    df = pd.read_parquet(RAW_FILE)
    df["trade_date"] = pd.to_datetime(df["trade_date"])

    if window_days:
        dates = sorted(df["trade_date"].unique())
        cutoff = dates[-window_days] if len(dates) > window_days else dates[0]
        df = df[df["trade_date"] >= cutoff]
        print(f"  窗口模式: 最近 {window_days} 天 (从 {cutoff.date()})")

    df = df.replace([np.inf, -np.inf], np.nan)
    for col in ["returns", "next_return"]:
        if col not in df.columns:
            df[col] = df.groupby("ts_code")["close"].pct_change()
            if col == "next_return":
                df[col] = df.groupby("ts_code")["returns"].shift(-1)
    return df


def compute_factors(df):
    """计算全部因子"""
    from factors.factory import list_factors, get_factor

    factor_names = list_factors()
    print(f"  因子数: {len(factor_names)}")
    errors = []
    t1 = time.time()

    for i, name in enumerate(factor_names):
        tf = time.time()
        try:
            factor = get_factor(name)
            df[name] = factor.compute(df)
            elapsed = time.time() - tf
            sys.stdout.write(f"  [{i+1}/{len(factor_names)}] {name:<25} {elapsed:.1f}s\n")
            sys.stdout.flush()
        except Exception as e:
            errors.append((name, str(e)))
            sys.stdout.write(f"  [{i+1}/{len(factor_names)}] {name:<25} ERROR: {e}\n")
            sys.stdout.flush()

    total_time = time.time() - t1
    print(f"\n  因子计算总耗时: {total_time:.0f}s ({total_time/60:.1f}min)")
    if errors:
        print(f"  错误: {len(errors)}")
        for name, err in errors:
            print(f"    - {name}: {err}")

    return df, errors


def incremental_update(window_days=DEFAULT_WINDOW):
    """增量更新：只更新最近N天的因子值"""
    print("=" * 60)
    print(f"  增量因子更新 (窗口={window_days}天)")
    print("=" * 60)

    t0 = time.time()

    # 1. 修正收盘价
    print("\n[1/4] 修正收盘价 ...")
    try:
        from fix_close_prices import fix_close_prices
        fix_result = fix_close_prices(check_only=False)
        print(f"  修正: {fix_result.get('fixed', 0)} 只")
    except Exception as e:
        print(f"  [WARN] 修正失败: {e}")

    # 2. 加载原始数据（只取窗口内）
    print("\n[2/4] 加载原始数据 ...")
    df_window = load_raw(window_days)
    print(f"  {len(df_window):,} rows | {df_window['ts_code'].nunique()} stocks")

    # 3. 在窗口上计算因子
    print("\n[3/4] 计算因子 ...")
    df_window, errors = compute_factors(df_window)

    # 3b. 计算宏观因子 (大宗商品/能源/航运)
    print("\n[3b/4] 计算宏观因子 ...")
    try:
        from factors.macro_commodities import compute_macro_factors
        from data.download_macro import download_all_macro
        from config import DATA_DIR
        download_all_macro(cache_dir=DATA_DIR)
        df_window = compute_macro_factors(df_window, data_dir=DATA_DIR)
        n_macro = len([c for c in df_window.columns if c.startswith(('wti_','natgas_','gold_','silver_','copper_','bdi_','cn_','eia_'))])
        print(f"  宏观因子: {n_macro} 个")
    except Exception as e:
        print(f"  [WARN] 宏观因子计算失败: {e}")

    # 4. 合并到缓存
    print("\n[4/4] 合并到缓存 ...")
    if CACHE_FILE.exists():
        # 读取旧缓存
        df_cache = pd.read_parquet(CACHE_FILE)
        df_cache["trade_date"] = pd.to_datetime(df_cache["trade_date"])

        # 获取今天的日期
        latest_date = df_window["trade_date"].max()

        # 删除旧缓存中今天的数据（如果存在）
        df_cache = df_cache[df_cache["trade_date"] < latest_date]

        # 只保留今天的新数据
        df_new = df_window[df_window["trade_date"] == latest_date]

        # 合并
        df_final = pd.concat([df_cache, df_new], ignore_index=True)
        df_final = df_final.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)

        print(f"  旧缓存: {len(df_cache):,} rows")
        print(f"  新增: {len(df_new):,} rows")
        print(f"  合并后: {len(df_final):,} rows")
    else:
        # 首次运行，直接保存
        df_final = df_window
        print(f"  首次运行，保存全部: {len(df_final):,} rows")

    # 保存
    df_final.to_parquet(CACHE_FILE, index=False)
    size_mb = CACHE_FILE.stat().st_size / 1024 / 1024
    print(f"  保存完成: {size_mb:.0f} MB")

    total_time = time.time() - t0
    print(f"\n{'=' * 60}")
    print(f"  增量更新完成: {total_time:.0f}s ({total_time/60:.1f}min)")
    print(f"  {len(df_final.columns)} 列 | {len(df_final):,} 行")
    print(f"{'=' * 60}")

    return {"time": total_time, "rows": len(df_final), "errors": len(errors)}


def full_rebuild():
    """全量重建"""
    print("=" * 60)
    print("  全量因子重建")
    print("=" * 60)

    t0 = time.time()

    # 1. 修正收盘价
    print("\n[1/3] 修正收盘价 ...")
    try:
        from fix_close_prices import fix_close_prices
        fix_result = fix_close_prices(check_only=False)
        print(f"  修正: {fix_result.get('fixed', 0)} 只")
    except Exception as e:
        print(f"  [WARN] 修正失败: {e}")

    # 2. 加载全部数据
    print("\n[2/3] 加载全部数据 ...")
    df = load_raw(window_days=None)
    print(f"  {len(df):,} rows | {df['ts_code'].nunique()} stocks")

    # 3. 计算因子
    print("\n[3/3] 计算因子 ...")
    df, errors = compute_factors(df)

    # 3b. 计算宏观因子
    print("\n[3b/3] 计算宏观因子 ...")
    try:
        from factors.macro_commodities import compute_macro_factors
        from data.download_macro import download_all_macro
        from config import DATA_DIR
        download_all_macro(cache_dir=DATA_DIR)
        df = compute_macro_factors(df, data_dir=DATA_DIR)
        n_macro = len([c for c in df.columns if c.startswith(('wti_','natgas_','gold_','silver_','copper_','bdi_','cn_','eia_'))])
        print(f"  宏观因子: {n_macro} 个")
    except Exception as e:
        print(f"  [WARN] 宏观因子计算失败: {e}")

    # 保存
    df.to_parquet(CACHE_FILE, index=False)
    size_mb = CACHE_FILE.stat().st_size / 1024 / 1024
    print(f"\n  保存完成: {size_mb:.0f} MB")

    total_time = time.time() - t0
    print(f"\n{'=' * 60}")
    print(f"  全量重建完成: {total_time:.0f}s ({total_time/60:.1f}min)")
    print(f"  {len(df.columns)} 列 | {len(df):,} 行")
    print(f"{'=' * 60}")

    return {"time": total_time, "rows": len(df), "errors": len(errors)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="因子缓存更新")
    parser.add_argument("--full", action="store_true", help="全量重建（~26分钟）")
    parser.add_argument("--days", type=int, default=DEFAULT_WINDOW, help=f"增量窗口天数（默认{DEFAULT_WINDOW}）")
    args = parser.parse_args()

    if args.full:
        full_rebuild()
    else:
        incremental_update(window_days=args.days)
