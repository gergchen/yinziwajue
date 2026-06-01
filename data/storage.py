"""
数据存储管理模块
============================================================
职责: parquet / DuckDB 数据生命周期管理。
============================================================
"""
import logging
from pathlib import Path
from typing import Optional

import pandas as pd

from config import DATA_DIR, CACHE_DIR

logger = logging.getLogger(__name__)


def get_data_path(source: str = "tushare") -> Path:
    """获取数据文件路径。"""
    return DATA_DIR / "daily.parquet"


def check_data_exists() -> bool:
    """检查数据文件是否存在。"""
    path = get_data_path()
    exists = path.exists()
    if not exists:
        logger.info("数据文件不存在: %s", path)
    return exists


def get_data_info() -> dict:
    """返回数据集的元信息。"""
    if not check_data_exists():
        return {"exists": False}

    df = pd.read_parquet(get_data_path())

    info = {
        "exists": True,
        "rows": len(df),
        "stocks": int(df["ts_code"].nunique()),
        "trading_days": int(df["trade_date"].nunique()),
        "date_from": str(df["trade_date"].min().date()),
        "date_to": str(df["trade_date"].max().date()),
        "columns": df.columns.tolist(),
        "file_size_mb": round(get_data_path().stat().st_size / 1_048_576, 1),
    }
    return info


def export_to_duckdb() -> str:
    """
    将 parquet 数据导入 DuckDB 以便 SQL 查询。
    返回: DuckDB 文件路径
    """
    import duckdb

    db_path = CACHE_DIR / "astock.duckdb"
    df = pd.read_parquet(get_data_path())

    con = duckdb.connect(str(db_path))
    con.execute("DROP TABLE IF EXISTS daily")
    con.execute("CREATE TABLE daily AS SELECT * FROM df")
    con.close()

    logger.info("DuckDB 已导出 -> %s", db_path)
    return str(db_path)


def summary() -> str:
    """打印数据摘要。"""
    info = get_data_info()
    if not info["exists"]:
        return "⚠ 数据不存在，请先运行 python -m data.download"

    lines = [
        "═══════════════════════════════════════",
        "  AStock Alpha Lab V1 — 数据摘要",
        "═══════════════════════════════════════",
        f"  股票数       : {info['stocks']}",
        f"  交易日数     : {info['trading_days']}",
        f"  总行数       : {info['rows']:,}",
        f"  日期范围     : {info['date_from']} -> {info['date_to']}",
        f"  数据大小     : {info['file_size_mb']} MB",
        f"  列           : {', '.join(info['columns'])}",
        "═══════════════════════════════════════",
    ]
    return "\n".join(lines)
