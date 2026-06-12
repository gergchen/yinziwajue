#!/usr/bin/env python3
"""
update_data.py -- 日线数据增量更新工具
====================================================
每天收盘后运行，从通达信拉取最近3-5个交易日数据，
与现有 parquet 合并去重后保存。

用法:
    python update_data.py                    # 增量更新（默认）
    python update_data.py --full             # 强制全量更新
    python update_data.py --check            # 只检查最新日期，不更新
    python update_data.py --buffer 10        # 拉取10根K线（默认5）

定时任务 (Windows Task Scheduler):
    每天 15:05 运行:
    powershell -Command "C:\\Python314\\python.exe d:\\claude\\yinziwajue\\update_data.py"
====================================================
"""
import sys, os, time, json, argparse
from config import TDX_SERVERS
from datetime import datetime, timedelta
from pathlib import Path

import sys as _sys
if _sys.stdout.encoding and _sys.stdout.encoding.lower() != "utf-8":
    try:
        _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import pandas as pd
import numpy as np
from pytdx.hq import TdxHq_API
import socket

socket.setdefaulttimeout(10)

PROJECT_ROOT = Path(__file__).parent
DATA_FILE = PROJECT_ROOT / "data" / "raw" / "daily.parquet"
REPORTS_DIR = PROJECT_ROOT / "reports"
LOG_FILE = REPORTS_DIR / "update_data.log"


def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    try:
        print(line)
    except UnicodeEncodeError:
        print(line.encode("utf-8", errors="replace").decode("ascii", errors="replace"))
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_existing() -> pd.DataFrame:
    """加载已有 parquet 数据."""
    if not DATA_FILE.exists():
        log(f"[ERROR] 找不到数据文件: {DATA_FILE}")
        log("[HINT] 先用全量脚本初始化: download_all.py")
        sys.exit(1)
    df = pd.read_parquet(DATA_FILE)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df


def fetch_stock(api, ts_code: str, market: int, count: int = 5):
    """拉取单只股票的K线数据 (pytdx, 前复权)."""
    code = ts_code.split(".")[0]
    try:
        bars = api.get_security_bars(9, market, code, 0, count)
        if not bars or len(bars) == 0:
            return None
        df = pd.DataFrame(bars)
        df["ts_code"] = ts_code
        df["trade_date"] = pd.to_datetime(df["datetime"])
        keep = ["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"]
        return df[[c for c in keep if c in df.columns]]
    except Exception:
        return None


def connect_tdx(max_retries: int = 3, base_delay: float = 5) -> TdxHq_API:
    """连接 TDX 服务器，支持重试和指数退避。
    
    每轮重试遍历所有服务器，失败后等待 base_delay * 2^attempt 秒。
    返回已连接的 API 实例，全部失败则抛出异常。
    """
    for attempt in range(max_retries):
        api = TdxHq_API()
        for host, port in TDX_SERVERS:
            try:
                if api.connect(host, port):
                    log(f"[TDX] Connected to {host}:{port} (attempt {attempt+1})")
                    return api
            except Exception:
                continue
        
        if attempt < max_retries - 1:
            delay = base_delay * (2 ** attempt)
            log(f"[TDX] All servers failed, retrying in {delay:.0f}s (attempt {attempt+1}/{max_retries})")
            time.sleep(delay)
    
    raise ConnectionError(f"Cannot connect to any TDX server after {max_retries} attempts")


def update_incremental(buffer: int = 5) -> dict:
    """增量更新主逻辑."""
    t0 = time.time()
    log("=" * 55)
    log("数据增量更新 开始")
    log("=" * 55)

    df = load_existing()
    latest = df["trade_date"].max()
    codes = df["ts_code"].unique()
    n_stocks = len(codes)
    log(f"现有数据: {n_stocks} 只股票, {len(df):,} 行, 最新日期: {latest.date()}")

    try:
        api = connect_tdx(max_retries=3, base_delay=5)
    except ConnectionError as e:
        log(f"[ERROR] {e}")
        return {"status": "error", "reason": "connection_failed"}
    new_rows = []
    errors = 0

    for i, ts_code in enumerate(codes):
        market = 0 if ts_code.endswith(".SZ") else 1
        bars = fetch_stock(api, ts_code, market, count=buffer)

        if bars is None:
            errors += 1
            continue

        new_bars = bars[bars["trade_date"] > latest]
        if len(new_bars) > 0:
            new_rows.append(new_bars)

        if (i + 1) % 1000 == 0:
            elapsed = time.time() - t0
            rate = (i + 1) / elapsed if elapsed > 0 else 0
            eta = (n_stocks - i - 1) / rate / 60 if rate > 0 else 0
            log(f"  进度: {i+1}/{n_stocks} ({elapsed:.0f}s, {rate:.1f}/s, ETA {eta:.1f}min, err={errors})")

    elapsed = time.time() - t0
    log(f"\n完成: {n_stocks} 只股票, 用时 {elapsed/60:.1f} 分钟")

    if not new_rows:
        log("[结果] 无新数据")
        return {"status": "no_new_data", "rows_before": len(df), "rows_after": len(df)}

    new_df = pd.concat(new_rows, ignore_index=True)
    combined = pd.concat([df, new_df], ignore_index=True)
    combined = combined.drop_duplicates(subset=["ts_code", "trade_date"])
    combined = combined.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)

    # Recompute returns
    combined["returns"] = combined.groupby("ts_code")["close"].pct_change()
    combined["next_return"] = combined.groupby("ts_code")["returns"].shift(-1)

    # Save
    combined.to_parquet(DATA_FILE, index=False)
    new_latest = combined["trade_date"].max()

    log(f"[结果] {len(df):,} 行 -> {len(combined):,} 行 (+{len(combined)-len(df):,})")
    log(f"[结果] 最新日期: {latest.date()} -> {new_latest.date()}")
    log(f"[结果] 错误数: {errors}")

    return {
        "status": "success",
        "rows_before": len(df),
        "rows_after": len(combined),
        "rows_added": len(new_df),
        "latest_before": str(latest.date()),
        "latest_after": str(new_latest.date()),
        "duration_min": round(elapsed/60, 1),
    }


def check_status():
    """只检查数据状态，不更新."""
    df = load_existing()
    latest = df["trade_date"].max()
    n_stocks = df["ts_code"].nunique()

    print(f"\n{'='*55}")
    print(f"  数据状态检查")
    print(f"{'='*55}")
    print(f"  股票数量: {n_stocks}")
    print(f"  总行数:   {len(df):,}")
    print(f"  最新日期: {latest.date()}")
    days_behind = (datetime.now().date() - latest.date()).days
    print(f"  最新距今: {days_behind} 天")
    print(f"{'='*55}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="日线数据增量更新工具")
    parser.add_argument("--check", action="store_true", help="只检查数据状态")
    parser.add_argument("--buffer", type=int, default=5, help="每只股票拉取的K线根数")
    args = parser.parse_args()

    if args.check:
        check_status()
    else:
        result = update_incremental(buffer=args.buffer)
        if result.get("status") == "error":
            sys.exit(1)
        sys.exit(0)


