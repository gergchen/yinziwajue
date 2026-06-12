#!/usr/bin/env python3
"""Download announcement and block trade data"""
import sys
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding="utf-8")

import akshare as ak
import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")


def download_announcements(days=30):
    print(f"Downloading announcements ({days} days)...")
    all_dfs = []
    for i in range(days):
        date = (datetime.now() - timedelta(days=i)).strftime("%Y%m%d")
        try:
            df = ak.stock_notice_report(symbol="全部", date=date)
            if df is not None and len(df) > 0:
                df.columns = ["code", "name", "title", "type", "date", "url"]
                all_dfs.append(df)
        except:
            continue

    if not all_dfs:
        print("  No announcements downloaded")
        return pd.DataFrame(columns=["code", "name", "title", "type", "date", "url"])

    result = pd.concat(all_dfs, ignore_index=True)
    result["date"] = pd.to_datetime(result["date"])
    out = PROJECT_ROOT / "data" / "announcements.parquet"
    result.to_parquet(out, index=False)
    print(f"  Saved: {len(result)} announcements -> {out}")
    return result


def download_block_trades():
    print("Downloading block trades...")
    try:
        df = ak.stock_dzjy_mrtj()
        if df is not None and len(df) > 0:
            out = PROJECT_ROOT / "data" / "block_trades.parquet"
            df.to_parquet(out, index=False)
            print(f"  Saved: {len(df)} trades -> {out}")
            return df
    except Exception as e:
        print(f"  Failed: {e}")
    return pd.DataFrame()


if __name__ == "__main__":
    download_announcements(days=30)
    download_block_trades()
    print("Done")

