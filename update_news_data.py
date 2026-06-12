#!/usr/bin/env python3
"""
update_news_data.py -- 新闻数据每日增量更新
============================================================
每天运行，增量更新:
  - news_cctv.parquet:  央视新闻联播 (增量追加)
  - news_baidu_economic.parquet: 百度经济新闻 (每日快照)

用法:
    python update_news_data.py              # 增量更新
    python update_news_data.py --check      # 只检查状态不更新

定时任务:
    StockNewsUpdate 每天盘中运行
============================================================
"""
import sys
import os
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import numpy as np
import akshare as ak

PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data" / "raw"
DATA_DIR.mkdir(parents=True, exist_ok=True)

CCTV_FILE = DATA_DIR / "news_cctv.parquet"
BAIDU_FILE = DATA_DIR / "news_baidu_economic.parquet"


def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}")


def check_status():
    """检查两个新闻文件的状态."""
    print("=" * 55)
    print("  新闻数据状态检查")
    print("=" * 55)

    for label, path in [("CCTV新闻", CCTV_FILE), ("百度经济新闻", BAIDU_FILE)]:
        if path.exists():
            df = pd.read_parquet(path)
            date_col = "date" if "date" in df.columns else df.columns[0]
            latest = pd.to_datetime(df[date_col]).max()
            days_behind = (datetime.now().date() - latest.date()).days
            print(f"  {label}: {len(df):,} 条, 最新={latest.date()}, 落后{days_behind}天")
        else:
            print(f"  {label}: MISSING")

    print("=" * 55)


def update_cctv_news():
    """
    增量更新央视新闻联播数据.
    从现有最新日期+1天开始，下载到今天。
    """
    log("--- CCTV新闻 增量更新 ---")

    # 读取已有数据
    if CCTV_FILE.exists():
        existing = pd.read_parquet(CCTV_FILE)
        latest_date = pd.to_datetime(existing["date"]).max()
        log(f"  现有: {len(existing):,} 条, 最新日期: {latest_date.date()}")
    else:
        existing = pd.DataFrame()
        latest_date = pd.Timestamp("2022-09-01")
        log(f"  无现有数据, 从 {latest_date.date()} 开始")

    # 确定需要下载的日期范围
    start = latest_date + timedelta(days=1)
    end = datetime.now()

    if start.date() > end.date():
        log(f"  数据已是最新 (start={start.date()} > end={end.date()}), 跳过")
        return existing

    n_days = (end.date() - start.date()).days + 1
    log(f"  需下载 {start.date()} ~ {end.date()} ({n_days} 天)")

    new_rows = []
    current = start
    while current <= end:
        date_str = current.strftime("%Y%m%d")
        try:
            df = ak.news_cctv(date=date_str)
            if df is not None and len(df) > 0:
                df["date"] = current
                new_rows.append(df)
        except Exception:
            pass  # 非交易日或无新闻
        current += timedelta(days=1)

    if not new_rows:
        log("  无新增新闻数据")
        return existing

    new_df = pd.concat(new_rows, ignore_index=True)
    log(f"  新增: {len(new_df)} 条")

    if len(existing) > 0:
        combined = pd.concat([existing, new_df], ignore_index=True)
        combined = combined.drop_duplicates(subset=["date", "title"])
    else:
        combined = new_df

    combined.to_parquet(CCTV_FILE, index=False)
    latest = pd.to_datetime(combined["date"]).max()
    log(f"  保存: {len(combined):,} 条, 最新: {latest.date()} -> {CCTV_FILE}")
    return combined


def update_baidu_news():
    """
    更新百度经济新闻.
    ak.news_economic_baidu() 返回的是快照数据，直接覆盖保存。
    """
    log("--- 百度经济新闻 更新 ---")

    try:
        df = ak.news_economic_baidu()
        if df is None or len(df) == 0:
            log("  [WARN] 未获取到数据")
            return None

        # 标准化列名
        expected_cols = ["date", "time", "country", "event", "impact", "forecast", "actual", "importance"]
        if len(df.columns) == len(expected_cols):
            df.columns = expected_cols

        df["date"] = pd.to_datetime(df["date"])
        df.to_parquet(BAIDU_FILE, index=False)

        date_range = f"{df['date'].min().date()} ~ {df['date'].max().date()}"
        log(f"  保存: {len(df)} 条, 日期范围: {date_range} -> {BAIDU_FILE}")
        return df
    except Exception as e:
        log(f"  [ERROR] 百度经济新闻下载失败: {e}")
        return None


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="新闻数据每日增量更新")
    parser.add_argument("--check", action="store_true", help="只检查状态")
    args = parser.parse_args()

    if args.check:
        check_status()
    else:
        log("=" * 55)
        log("  新闻数据增量更新 开始")
        log("=" * 55)

        update_cctv_news()
        update_baidu_news()

        log("=" * 55)
        log("  新闻数据更新 完成")
        log("=" * 55)
