"""
Factor Versioning — 因子版本管理
============================================================
扩展 FactorDB，支持:
  1. 因子定义版本化 (参数、公式、依赖)
  2. 因子快照存储 (实际因子值，可复现)
  3. 因子版本对比 (同一因子不同版本的性能)
  4. 因子血缘追踪 (数据源 -> 计算 -> 结果)

用法:
    from data.factor_versioning import FactorRegistry
    registry = FactorRegistry()
    registry.register_factor("overnight_ret", version="1.0",
        formula="(open - prev_close) / prev_close",
        params={"window": 1}, category="short_term")
    registry.save_snapshot(df, "overnight_ret", "1.0")
    registry.compare_versions("overnight_ret")
============================================================
"""
import json
import hashlib
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

import pandas as pd
import numpy as np
import duckdb

from config import DATA_DIR

logger = logging.getLogger(__name__)

DB_PATH = DATA_DIR / "factor_versions.duckdb"


class FactorRegistry:
    """因子版本管理器。"""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or DB_PATH
        self._init_tables()

    def _get_con(self):
        return duckdb.connect(str(self.db_path))

    def _init_tables(self):
        con = self._get_con()
        con.execute("""
            CREATE TABLE IF NOT EXISTS factor_definitions (
                factor_name   TEXT,
                version       TEXT,
                formula       TEXT,
                params        TEXT,
                category      TEXT,
                description   TEXT,
                dependencies  TEXT,
                created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (factor_name, version)
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS factor_snapshots (
                factor_name   TEXT,
                version       TEXT,
                run_id        TEXT,
                ts_code       TEXT,
                trade_date    DATE,
                factor_value  DOUBLE,
                created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS factor_performance (
                factor_name   TEXT,
                version       TEXT,
                run_id        TEXT,
                metric_name   TEXT,
                metric_value  DOUBLE,
                created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS factor_lineage (
                factor_name   TEXT,
                version       TEXT,
                run_id        TEXT,
                step          INTEGER,
                operation     TEXT,
                input_hash    TEXT,
                output_hash   TEXT,
                params        TEXT,
                created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        con.close()

    # ============================================================
    #  注册因子定义
    # ============================================================

    def register_factor(
        self,
        factor_name: str,
        version: str = "1.0",
        formula: str = "",
        params: Optional[Dict] = None,
        category: str = "other",
        description: str = "",
        dependencies: Optional[List[str]] = None,
    ) -> None:
        con = self._get_con()
        con.execute("""
            INSERT OR REPLACE INTO factor_definitions
            VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, [
            factor_name, version, formula,
            json.dumps(params or {}, ensure_ascii=False),
            category, description,
            json.dumps(dependencies or [], ensure_ascii=False),
        ])
        con.close()
        logger.info("因子已注册: %s v%s", factor_name, version)

    def list_factors(self, category: Optional[str] = None) -> pd.DataFrame:
        con = self._get_con()
        if category:
            df = con.execute(
                "SELECT * FROM factor_definitions WHERE category = ? ORDER BY factor_name, version",
                [category]
            ).df()
        else:
            df = con.execute(
                "SELECT * FROM factor_definitions ORDER BY factor_name, version"
            ).df()
        con.close()
        return df

    def get_factor_info(self, factor_name: str, version: Optional[str] = None) -> Dict:
        con = self._get_con()
        if version:
            row = con.execute(
                "SELECT * FROM factor_definitions WHERE factor_name = ? AND version = ?",
                [factor_name, version]
            ).fetchone()
        else:
            row = con.execute(
                "SELECT * FROM factor_definitions WHERE factor_name = ? ORDER BY version DESC LIMIT 1",
                [factor_name]
            ).fetchone()
        con.close()
        if row is None:
            return {}
        cols = ["factor_name", "version", "formula", "params", "category",
                "description", "dependencies", "created_at"]
        return dict(zip(cols, row))

    # ============================================================
    #  保存因子快照
    # ============================================================

    def save_snapshot(
        self,
        df: pd.DataFrame,
        factor_name: str,
        version: str = "1.0",
        run_id: Optional[str] = None,
        date_range: Optional[tuple] = None,
    ) -> int:
        if run_id is None:
            run_id = f"{factor_name}_v{version}_{datetime.now():%Y%m%d_%H%M%S}"

        snapshot = df[["ts_code", "trade_date", factor_name]].dropna().copy()
        snapshot.columns = ["ts_code", "trade_date", "factor_value"]
        snapshot["factor_name"] = factor_name
        snapshot["version"] = version
        snapshot["run_id"] = run_id

        if date_range:
            snapshot = snapshot[
                (snapshot["trade_date"] >= date_range[0]) &
                (snapshot["trade_date"] <= date_range[1])
            ]

        con = self._get_con()
        con.register("_tmp", snapshot)
        con.execute("""
            INSERT INTO factor_snapshots
            SELECT factor_name, version, run_id, ts_code, trade_date, factor_value, CURRENT_TIMESTAMP
            FROM _tmp
        """)
        con.close()
        logger.info("快照已保存: %s v%s (%d 行)", factor_name, version, len(snapshot))
        return len(snapshot)

    def load_snapshot(
        self,
        factor_name: str,
        version: Optional[str] = None,
        run_id: Optional[str] = None,
    ) -> pd.DataFrame:
        con = self._get_con()
        sql = "SELECT * FROM factor_snapshots WHERE factor_name = ?"
        params = [factor_name]
        if version:
            sql += " AND version = ?"
            params.append(version)
        if run_id:
            sql += " AND run_id = ?"
            params.append(run_id)
        sql += " ORDER BY trade_date, ts_code"
        df = con.execute(sql, params).df()
        con.close()
        return df

    # ============================================================
    #  保存性能指标
    # ============================================================

    def save_performance(
        self,
        factor_name: str,
        version: str,
        metrics: Dict[str, float],
        run_id: Optional[str] = None,
    ) -> None:
        if run_id is None:
            run_id = f"{factor_name}_v{version}_{datetime.now():%Y%m%d_%H%M%S}"

        con = self._get_con()
        for metric_name, metric_value in metrics.items():
            con.execute("""
                INSERT INTO factor_performance
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, [factor_name, version, run_id, metric_name, float(metric_value)])
        con.close()

    def get_performance(
        self,
        factor_name: Optional[str] = None,
        version: Optional[str] = None,
    ) -> pd.DataFrame:
        con = self._get_con()
        sql = "SELECT * FROM factor_performance WHERE 1=1"
        params = []
        if factor_name:
            sql += " AND factor_name = ?"
            params.append(factor_name)
        if version:
            sql += " AND version = ?"
            params.append(version)
        sql += " ORDER BY factor_name, version, metric_name"
        df = con.execute(sql, params).df()
        con.close()
        return df

    # ============================================================
    #  版本对比
    # ============================================================

    def compare_versions(self, factor_name: str) -> pd.DataFrame:
        con = self._get_con()
        df = con.execute("""
            SELECT version, metric_name, metric_value
            FROM factor_performance
            WHERE factor_name = ?
            ORDER BY version, metric_name
        """, [factor_name]).df()
        con.close()

        if df.empty:
            return df

        pivot = df.pivot_table(
            index="metric_name", columns="version",
            values="metric_value", aggfunc="first"
        )
        return pivot

    def compare_all_factors(self, metric: str = "sharpe") -> pd.DataFrame:
        con = self._get_con()
        df = con.execute("""
            SELECT factor_name, version, metric_value
            FROM factor_performance
            WHERE metric_name = ?
            ORDER BY metric_value DESC
        """, [metric]).df()
        con.close()
        return df

    # ============================================================
    #  血缘追踪
    # ============================================================

    def log_lineage(
        self,
        factor_name: str,
        version: str,
        run_id: str,
        step: int,
        operation: str,
        input_data: Any = None,
        output_data: Any = None,
        params: Optional[Dict] = None,
    ) -> None:
        input_hash = hashlib.md5(str(input_data).encode()).hexdigest()[:12] if input_data else ""
        output_hash = hashlib.md5(str(output_data).encode()).hexdigest()[:12] if output_data else ""

        con = self._get_con()
        con.execute("""
            INSERT INTO factor_lineage
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, [factor_name, version, run_id, step, operation,
              input_hash, output_hash, json.dumps(params or {})])
        con.close()

    def get_lineage(self, factor_name: str, run_id: Optional[str] = None) -> pd.DataFrame:
        con = self._get_con()
        sql = "SELECT * FROM factor_lineage WHERE factor_name = ?"
        params = [factor_name]
        if run_id:
            sql += " AND run_id = ?"
            params.append(run_id)
        sql += " ORDER BY run_id, step"
        df = con.execute(sql, params).df()
        con.close()
        return df

    # ============================================================
    #  摘要
    # ============================================================

    def summary(self) -> str:
        con = self._get_con()
        try:
            n_factors = con.execute("SELECT COUNT(DISTINCT factor_name) FROM factor_definitions").fetchone()[0]
            n_versions = con.execute("SELECT COUNT(*) FROM factor_definitions").fetchone()[0]
            n_snapshots = con.execute("SELECT COUNT(*) FROM factor_snapshots").fetchone()[0]
            n_perf = con.execute("SELECT COUNT(*) FROM factor_performance").fetchone()[0]
            n_lineage = con.execute("SELECT COUNT(*) FROM factor_lineage").fetchone()[0]

            lines = [
                "=" * 50,
                "  Factor Versioning DB",
                "=" * 50,
                f"  因子数:       {n_factors}",
                f"  版本数:       {n_versions}",
                f"  快照行数:     {n_snapshots:,}",
                f"  性能记录:     {n_perf:,}",
                f"  血缘记录:     {n_lineage:,}",
                "=" * 50,
            ]
            con.close()
            return "\n".join(lines)
        except Exception as e:
            con.close()
            return f"查询失败: {e}"
