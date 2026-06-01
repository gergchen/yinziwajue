"""
Factor DB — 因子数据库模块
============================================================
基于 DuckDB 的轻量因子指标存储。
存储: 因子逐日 IC、IC 衰减曲线、组合表现。

用法:
    from data.factor_db import (
        init_db, save_factor_run, save_portfolio,
        query_factor_metrics, query_factor_decay, query_portfolios,
        get_summary
    )
============================================================
"""
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict

import pandas as pd
import duckdb

from config import DATA_DIR

logger = logging.getLogger(__name__)

DB_PATH = DATA_DIR / "factor_db.duckdb"


# ============================================================
#  连接 & 初始化
# ============================================================

def get_connection():
    """获取 DuckDB 连接。"""
    return duckdb.connect(str(DB_PATH))


def init_db():
    """
    创建表结构（幂等）。

    表:
      factor_metrics — 因子逐日 IC / RankIC
      factor_decay   — 因子 IC 衰减曲线
      portfolios     — 组合表现
      run_log        — 每次运行的元信息
    """
    con = get_connection()
    con.execute("""
        CREATE TABLE IF NOT EXISTS factor_metrics (
            factor_name  TEXT,
            date         DATE,
            ic           FLOAT,
            rank_ic      FLOAT,
            run_id       TEXT,
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS factor_decay (
            factor_name  TEXT,
            run_id       TEXT,
            lag          INTEGER,
            ic_value     FLOAT,
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS portfolios (
            date           DATE,
            portfolio_name TEXT,
            daily_return   FLOAT,
            cum_return     FLOAT,
            sharpe         FLOAT,
            max_drawdown   FLOAT,
            turnover       FLOAT,
            tickers        TEXT,
            run_id         TEXT,
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS run_log (
            run_id        TEXT PRIMARY KEY,
            run_date      DATE,
            factor_count  INTEGER,
            data_start    DATE,
            data_end      DATE,
            elapsed_s     FLOAT,
            notes         TEXT
        )
    """)
    con.close()
    logger.info("Factor DB 已初始化 -> %s", DB_PATH)


# ============================================================
#  写入
# ============================================================

def save_factor_metrics(
    factor_name: str,
    daily_ic: pd.DataFrame,
    run_id: str,
) -> int:
    """
    保存因子逐日 IC / RankIC。

    参数
    ----------
    factor_name : 因子名
    daily_ic    : DataFrame (trade_date, ic, rank_ic)
    run_id      : 运行标识

    返回
    -------
    int  写入行数
    """
    if daily_ic.empty:
        return 0

    df = daily_ic[["trade_date", "ic", "rank_ic"]].copy()
    df["factor_name"] = factor_name
    df["run_id"] = run_id
    df.columns = ["date", "ic", "rank_ic", "factor_name", "run_id"]

    con = get_connection()
    con.register("_tmp", df)
    con.execute("INSERT INTO factor_metrics SELECT * FROM _tmp")
    con.close()
    logger.debug("Factor metrics 已保存: %s (%s 行)", factor_name, len(df))
    return len(df)


def save_factor_decay(
    factor_name: str,
    decay_series: pd.Series,
    run_id: str,
) -> int:
    """
    保存因子 IC 衰减曲线。

    参数
    ----------
    factor_name  : 因子名
    decay_series : Series (lag -> ic_value)
    run_id       : 运行标识

    返回
    -------
    int  写入行数
    """
    if decay_series.empty:
        return 0

    records = []
    for lag, val in decay_series.items():
        records.append({
            "factor_name": factor_name,
            "run_id": run_id,
            "lag": int(lag),
            "ic_value": float(val),
        })

    df = pd.DataFrame(records)
    con = get_connection()
    con.register("_tmp", df)
    con.execute("INSERT INTO factor_decay SELECT * FROM _tmp")
    con.close()
    return len(df)


def save_portfolio(
    portfolio_name: str,
    equity: pd.Series,
    returns: pd.Series,
    summary: dict,
    holdings: pd.DataFrame,
    run_id: str,
) -> int:
    """
    保存组合表现。

    参数
    ----------
    portfolio_name : 组合名
    equity         : 净值曲线
    returns        : 日收益序列
    summary        : 汇总指标 dict
    holdings       : 持仓 DataFrame (含 trade_date, ts_code)
    run_id         : 运行标识
    """
    if equity.empty:
        return 0

    # 构建日频记录
    portfolio_df = equity.to_frame("cum_return").join(returns.to_frame("daily_return"))
    portfolio_df = portfolio_df.reset_index()
    portfolio_df.columns = ["date", "cum_return", "daily_return"]
    portfolio_df["portfolio_name"] = portfolio_name
    portfolio_df["run_id"] = run_id
    portfolio_df["sharpe"] = summary.get("sharpe")
    portfolio_df["max_drawdown"] = summary.get("max_drawdown")

    # 每日持仓股票（JSON）
    if not holdings.empty:
        daily_tickers = (
            holdings.groupby("rebalance_date")["ts_code"]
            .apply(list)
            .to_dict()
        )
        portfolio_df["tickers"] = portfolio_df["date"].map(
            lambda d: json.dumps(daily_tickers.get(d, []), ensure_ascii=False)
        )
    else:
        portfolio_df["tickers"] = "[]"

    portfolio_df["turnover"] = None

    con = get_connection()
    con.register("_tmp", portfolio_df)
    con.execute("""
        INSERT INTO portfolios
        SELECT date, portfolio_name, daily_return, cum_return,
               sharpe, max_drawdown, turnover, tickers, run_id, CURRENT_TIMESTAMP
        FROM _tmp
    """)
    con.close()
    logger.debug("Portfolio 已保存: %s (%s 行)", portfolio_name, len(portfolio_df))
    return len(portfolio_df)


def save_run_log(
    run_id: str,
    factor_count: int,
    data_start: str,
    data_end: str,
    elapsed_s: float,
    notes: str = "",
) -> None:
    """记录一次运行日志。"""
    con = get_connection()
    con.execute("""
        INSERT OR REPLACE INTO run_log
        VALUES (?, CURRENT_DATE, ?, ?, ?, ?, ?)
    """, [run_id, factor_count, data_start, data_end, elapsed_s, notes])
    con.close()


# ============================================================
#  查询
# ============================================================

def query_factor_metrics(
    factor_name: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 10000,
) -> pd.DataFrame:
    """
    查询因子 IC 指标。

    返回列: factor_name, date, ic, rank_ic, run_id, created_at
    """
    con = get_connection()
    sql = "SELECT * FROM factor_metrics WHERE 1=1"
    params = []

    if factor_name:
        sql += " AND factor_name = ?"
        params.append(factor_name)
    if start_date:
        sql += " AND date >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND date <= ?"
        params.append(end_date)

    sql += f" ORDER BY date LIMIT {limit}"
    df = con.execute(sql, params).df()
    con.close()
    return df


def query_factor_decay(
    factor_name: Optional[str] = None,
    run_id: Optional[str] = None,
) -> pd.DataFrame:
    """查询因子 IC 衰减。"""
    con = get_connection()
    sql = "SELECT * FROM factor_decay WHERE 1=1"
    params = []

    if factor_name:
        sql += " AND factor_name = ?"
        params.append(factor_name)
    if run_id:
        sql += " AND run_id = ?"
        params.append(run_id)

    sql += " ORDER BY lag"
    df = con.execute(sql, params).df()
    con.close()
    return df


def query_portfolios(
    portfolio_name: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> pd.DataFrame:
    """查询组合表现。"""
    con = get_connection()
    sql = "SELECT * FROM portfolios WHERE 1=1"
    params = []

    if portfolio_name:
        sql += " AND portfolio_name = ?"
        params.append(portfolio_name)
    if start_date:
        sql += " AND date >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND date <= ?"
        params.append(end_date)

    sql += " ORDER BY date"
    df = con.execute(sql, params).df()
    con.close()
    return df


def get_latest_run_id() -> Optional[str]:
    """获取最近一次运行 ID。"""
    con = get_connection()
    result = con.execute(
        "SELECT run_id FROM run_log ORDER BY run_date DESC, created_at DESC LIMIT 1"
    ).fetchone()
    con.close()
    return result[0] if result else None


# ============================================================
#  摘要
# ============================================================

def get_summary() -> str:
    """打印 Factor DB 摘要。"""
    con = get_connection()
    try:
        tables = con.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='main'"
        ).df()
        lines = ["\n═══ Factor DB 摘要 ═══"]
        for t in tables["table_name"]:
            count = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            lines.append(f"  {t}: {count:,} 行")
        # 最近运行
        last = con.execute(
            "SELECT run_id, run_date, factor_count, elapsed_s "
            "FROM run_log ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        if last:
            lines.append(f"  最近运行: {last[1]} | {last[2]} 因子 | {last[3]:.1f}s")
        con.close()
        return "\n".join(lines)
    except Exception as e:
        con.close()
        return f"Factor DB 查询失败: {e}"
