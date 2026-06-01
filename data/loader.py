"""
数据加载模块
============================================================
职责: 从 parquet 加载日线数据，统一对外接口。
============================================================
"""
import logging
from pathlib import Path
from typing import Optional, List

import pandas as pd

from config import DATA_DIR

logger = logging.getLogger(__name__)

# 缓存，避免重复读取
_cache: Optional[pd.DataFrame] = None


def load_data(
    path: Optional[Path] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    codes: Optional[List[str]] = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    """
    加载 A 股日线数据。

    参数
    ----------
    path : Path, optional
        parquet 文件路径，默认 DATA_DIR / "daily.parquet"
    start_date, end_date : str, optional
        日期过滤 "YYYYMMDD" 或 "YYYY-MM-DD"
    codes : List[str], optional
        股票代码列表过滤
    use_cache : bool
        是否使用内存缓存（默认 True）

    返回
    -------
    DataFrame
        包含列: ts_code, trade_date, open, high, low, close, vol, amount,
                returns, next_return, log_return, vwap
    """
    global _cache

    path = path or DATA_DIR / "daily.parquet"

    if _cache is not None and use_cache:
        df = _cache.copy()
    else:
        if not path.exists():
            raise FileNotFoundError(
                f"数据文件不存在: {path}\n"
                f"请先运行 python -m data.download 下载数据"
            )
        df = pd.read_parquet(path)
        _cache = df.copy() if use_cache else df

    # 过滤日期
    if start_date:
        df = df[df["trade_date"] >= pd.Timestamp(start_date)]
    if end_date:
        df = df[df["trade_date"] <= pd.Timestamp(end_date)]

    # 过滤股票
    if codes:
        df = df[df["ts_code"].isin(codes)]

    return df.reset_index(drop=True)


def get_trade_dates(df: Optional[pd.DataFrame] = None) -> List[str]:
    """获取所有交易日列表。"""
    if df is None:
        df = load_data()
    return sorted(df["trade_date"].unique().tolist())


def get_stock_codes(df: Optional[pd.DataFrame] = None) -> List[str]:
    """获取所有股票代码列表。"""
    if df is None:
        df = load_data()
    return sorted(df["ts_code"].unique().tolist())


def get_date_range(df: Optional[pd.DataFrame] = None) -> tuple:
    """获取数据日期范围 (min, max)。"""
    if df is None:
        df = load_data()
    return df["trade_date"].min(), df["trade_date"].max()
