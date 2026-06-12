"""
factors/momentum_chase/data_downloader.py — 龙虎榜数据下载器
====================================================
每日盘后下载龙虎榜数据，供动量因子计算
"""
import json, sys
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

PROJECT_ROOT = Path(__file__).parent.parent.parent
CACHE_FILE = PROJECT_ROOT / "data" / "cache" / "lhb_history.parquet"


def download_lhb(days=30):
    """下载最近N天的龙虎榜数据"""
    import akshare as ak
    import pandas as pd

    all_data = []
    end = datetime.now()

    for delta in range(0, days):
        d = end - timedelta(days=delta)
        try:
            df = ak.stock_lhb_detail_em(
                start_date=d.strftime("%Y%m%d"),
                end_date=d.strftime("%Y%m%d")
            )
            if not df.empty:
                df["download_date"] = d.strftime("%Y-%m-%d")
                all_data.append(df)
                print(f"  {d.strftime('%Y-%m-%d')}: {len(df)} stocks")
        except Exception as e:
            print(f"  {d.strftime('%Y-%m-%d')}: skip ({e})")

    if all_data:
        result = pd.concat(all_data, ignore_index=True)
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        result.to_parquet(CACHE_FILE, index=False)
        print(f"\nSaved: {CACHE_FILE} ({len(result)} rows)")
        return result
    return pd.DataFrame()


def load_lhb_cache():
    """加载缓存的龙虎榜数据"""
    import pandas as pd
    if CACHE_FILE.exists():
        return pd.read_parquet(CACHE_FILE)
    return pd.DataFrame()


if __name__ == "__main__":
    download_lhb(days=30)
