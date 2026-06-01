"""
Factor DB — DuckDB 因子数据库（工业级最小实现）
=============================================================
存储: 因子值、因子指标、组合收益
查询: 通过 factor_name 检索因子历史
=============================================================
"""
import os
import duckdb
import pandas as pd
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(PROJECT_ROOT, "data", "factor_db.duckdb")


class FactorDB:

    def __init__(self):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        self.con = duckdb.connect(DB_PATH)
        self._init_tables()

    def _init_tables(self):
        """创建表结构（幂等）。"""
        self.con.execute("""
        CREATE TABLE IF NOT EXISTS factor_values (
            date DATE,
            ticker TEXT,
            factor_name TEXT,
            value DOUBLE
        )
        """)

        self.con.execute("""
        CREATE TABLE IF NOT EXISTS factor_metrics (
            factor_name TEXT,
            ic DOUBLE,
            rank_ic DOUBLE,
            sharpe DOUBLE,
            max_dd DOUBLE,
            turnover DOUBLE,
            created_at TIMESTAMP
        )
        """)

        self.con.execute("""
        CREATE TABLE IF NOT EXISTS portfolio_returns (
            date DATE,
            portfolio_name TEXT,
            daily_return DOUBLE,
            cum_return DOUBLE,
            created_at TIMESTAMP
        )
        """)

        # 为 factor_values 建索引加速查询
        self.con.execute("""
        CREATE INDEX IF NOT EXISTS idx_factor_values_name
        ON factor_values(factor_name)
        """)

    # =========================================================
    #  因子值存储
    # =========================================================
    def save_factor_values(self, df: pd.DataFrame, factor_name: str):
        """
        存储因子日频值。

        参数
        ----------
        df          : DataFrame(date, ticker, value)
        factor_name : 因子名
        """
        tmp = df.copy()
        tmp["factor_name"] = factor_name

        self.con.register("_tmp_fv", tmp)
        self.con.execute("""
            INSERT INTO factor_values
            SELECT date, ticker, factor_name, value
            FROM _tmp_fv
        """)

    # =========================================================
    #  因子指标存储
    # =========================================================
    def save_factor_metrics(self, metrics: dict):
        """
        存储因子汇总指标。

        参数
        ----------
        metrics : {
            "factor_name": str,
            "ic": float,
            "rank_ic": float,
            "sharpe": float (optional),
            "max_dd": float (optional),
            "turnover": float (optional),
        }
        """
        self.con.execute("""
            INSERT INTO factor_metrics
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            metrics["factor_name"],
            metrics["ic"],
            metrics["rank_ic"],
            metrics.get("sharpe", 0),
            metrics.get("max_dd", 0),
            metrics.get("turnover", 0),
            datetime.now(),
        ))

    # =========================================================
    #  组合收益存储
    # =========================================================
    def save_portfolio_returns(self, df: pd.DataFrame, portfolio_name: str):
        """
        存储组合每日收益。

        参数
        ----------
        df             : DataFrame(date, daily_return, cum_return)
        portfolio_name : 组合名
        """
        tmp = df.copy()
        tmp["portfolio_name"] = portfolio_name
        self.con.register("_tmp_pr", tmp)
        self.con.execute("""
            INSERT INTO portfolio_returns
            SELECT date, portfolio_name, daily_return, cum_return, CURRENT_TIMESTAMP
            FROM _tmp_pr
        """)

    # =========================================================
    #  查询
    # =========================================================
    def query_factor(self, factor_name: str) -> pd.DataFrame:
        """
        按因子名查询所有历史值。

        返回
        -------
        DataFrame(date, ticker, factor_name, value)
        """
        return self.con.execute(
            "SELECT * FROM factor_values WHERE factor_name = ? ORDER BY date, ticker",
            [factor_name],
        ).df()

    def query_factor_metrics(self, factor_name: str = None) -> pd.DataFrame:
        """
        查询因子指标。不传 name 则返回全部。

        返回
        -------
        DataFrame(factor_name, ic, rank_ic, sharpe, max_dd, created_at)
        """
        if factor_name:
            return self.con.execute(
                "SELECT * FROM factor_metrics WHERE factor_name = ? ORDER BY created_at DESC",
                [factor_name],
            ).df()
        return self.con.execute(
            "SELECT * FROM factor_metrics ORDER BY factor_name, created_at DESC"
        ).df()

    def query_portfolio(self, portfolio_name: str = None) -> pd.DataFrame:
        """
        查询组合收益。不传 name 则返回全部。
        """
        if portfolio_name:
            return self.con.execute(
                "SELECT * FROM portfolio_returns WHERE portfolio_name = ? ORDER BY date",
                [portfolio_name],
            ).df()
        return self.con.execute(
            "SELECT * FROM portfolio_returns ORDER BY portfolio_name, date"
        ).df()

    # =========================================================
    #  工具
    # =========================================================
    def get_table_stats(self) -> dict:
        """返回各表行数统计。"""
        stats = {}
        for tbl in ["factor_values", "factor_metrics", "portfolio_returns"]:
            stats[tbl] = self.con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        return stats

    def close(self):
        """关闭连接。"""
        if self.con:
            self.con.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
