"""
因子相关性分析
============================================================
计算因子间的截面相关矩阵，用于去冗余。
============================================================
"""
import logging
from typing import List, Optional

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


def factor_correlation(
    df: pd.DataFrame,
    factor_cols: List[str],
    method: str = "pearson",
) -> pd.DataFrame:
    """
    计算因子间截面相关系数矩阵（所有日期平均）。

    参数
    ----------
    df          : DataFrame 含因子列
    factor_cols : 因子列名列表
    method      : "pearson" | "spearman"

    返回
    -------
    DataFrame  相关系数矩阵
    """
    # 逐日计算相关矩阵后取均值
    dates = df["trade_date"].unique()
    corr_matrices = []

    for d in sorted(dates):
        cross = df[df["trade_date"] == d][factor_cols].dropna(how="all")
        if cross.shape[0] < 30:
            continue
        corr_matrices.append(cross.corr(method=method))

    if not corr_matrices:
        logger.warning("无足够数据计算因子相关矩阵")
        return pd.DataFrame(index=factor_cols, columns=factor_cols)

    avg_corr = sum(corr_matrices) / len(corr_matrices)
    return avg_corr


def find_highly_correlated_pairs(
    corr_matrix: pd.DataFrame,
    threshold: float = 0.7,
) -> List[tuple]:
    """
    找出相关系数超过阈值的因子对。

    返回
    -------
    List[(factor_a, factor_b, correlation)]
    """
    pairs = []
    cols = corr_matrix.columns
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            val = corr_matrix.iloc[i, j]
            if abs(val) > threshold:
                pairs.append((cols[i], cols[j], round(val, 4)))
    return sorted(pairs, key=lambda x: -abs(x[2]))


def suggest_prune(
    corr_matrix: pd.DataFrame,
    ic_rank: List[str],
    threshold: float = 0.7,
) -> List[str]:
    """
    基于相关矩阵和 IC 排名，建议保留的因子。

    策略: 高度相关的因子对中，保留 IC_IR 排名较高的那个。
    """
    pairs = find_highly_correlated_pairs(corr_matrix, threshold)
    rank_map = {name: i for i, name in enumerate(ic_rank)}
    to_drop = set()

    for a, b, _ in pairs:
        rank_a = rank_map.get(a, 999)
        rank_b = rank_map.get(b, 999)
        if rank_a < rank_b:
            to_drop.add(b)
        else:
            to_drop.add(a)

    return [f for f in ic_rank if f not in to_drop]
