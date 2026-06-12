# -*- coding: utf-8 -*-
"""
因子正交化处理
============================================================
进阶优化 2: 因子共线性 (Multicollinearity) 陷阱
============================================================
问题: 高度相关的因子会被重复计算，导致隐含权重失真
方案: 使用 PCA 降维或 Gram-Schmidt 正交化
============================================================
"""
import numpy as np
import pandas as pd
from typing import Dict, List, Tuple


def compute_correlation_matrix(df: pd.DataFrame, factor_names: List[str]) -> pd.DataFrame:
    """
    计算因子相关性矩阵

    参数
    ----------
    df : DataFrame with factor columns
    factor_names : 因子名称列表

    返回
    -------
    相关性矩阵
    """
    available = [f for f in factor_names if f in df.columns]
    if len(available) < 2:
        return pd.DataFrame()

    # 只使用最新一天的数据
    latest_date = df['trade_date'].max()
    latest = df[df['trade_date'] == latest_date][available].dropna()

    if len(latest) < 100:
        return pd.DataFrame()

    return latest.corr()


def find_highly_correlated_pairs(corr_matrix: pd.DataFrame, threshold: float = 0.7) -> List[Tuple[str, str, float]]:
    """
    找出高度相关的因子对

    参数
    ----------
    corr_matrix : 相关性矩阵
    threshold : 相关性阈值

    返回
    -------
    [(factor1, factor2, correlation), ...]
    """
    pairs = []
    n = len(corr_matrix)

    for i in range(n):
        for j in range(i + 1, n):
            corr_val = corr_matrix.iloc[i, j]
            if abs(corr_val) > threshold:
                pairs.append((
                    corr_matrix.index[i],
                    corr_matrix.columns[j],
                    float(corr_val)
                ))

    return sorted(pairs, key=lambda x: abs(x[2]), reverse=True)


def pca_reduce(df: pd.DataFrame, factor_names: List[str], n_components: int = None, variance_threshold: float = 0.95) -> Tuple[pd.DataFrame, List[str]]:
    """
    PCA 降维

    参数
    ----------
    df : DataFrame with factor columns
    factor_names : 因子名称列表
    n_components : 保留的主成分数量 (None = 自动选择)
    variance_threshold : 方差解释率阈值 (用于自动选择)

    返回
    -------
    (降维后的 DataFrame, 主成分名称列表)
    """
    from sklearn.decomposition import PCA
    from sklearn.preprocessing import StandardScaler

    available = [f for f in factor_names if f in df.columns]
    if len(available) < 2:
        return df, []

    # 提取因子数据
    latest_date = df['trade_date'].max()
    latest = df[df['trade_date'] == latest_date][available].dropna()

    if len(latest) < 100:
        return df, []

    # 标准化
    scaler = StandardScaler()
    scaled = scaler.fit_transform(latest)

    # 确定主成分数量
    if n_components is None:
        # 先计算所有主成分
        pca_full = PCA()
        pca_full.fit(scaled)

        # 找到满足方差阈值的最小主成分数
        cumulative_variance = np.cumsum(pca_full.explained_variance_ratio_)
        n_components = np.argmax(cumulative_variance >= variance_threshold) + 1
        n_components = min(n_components, len(available))

    # 执行 PCA
    pca = PCA(n_components=n_components)
    transformed = pca.fit_transform(scaled)

    # 创建结果 DataFrame
    pc_names = [f'PC{i+1}' for i in range(n_components)]
    result = pd.DataFrame(transformed, index=latest.index, columns=pc_names)

    # 打印信息
    print(f"  PCA 降维: {len(available)} 因子 → {n_components} 主成分")
    print(f"  方差解释率: {pca.explained_variance_ratio_.sum():.2%}")

    return result, pc_names


def gram_schmidt_orthogonalize(df: pd.DataFrame, factor_names: List[str]) -> pd.DataFrame:
    """
    Gram-Schmidt 正交化

    参数
    ----------
    df : DataFrame with factor columns
    factor_names : 因子名称列表 (按优先级排序，第一个最重要)

    返回
    -------
    正交化后的 DataFrame
    """
    available = [f for f in factor_names if f in df.columns]
    if len(available) < 2:
        return df[available] if available else pd.DataFrame()

    # 提取因子数据
    latest_date = df['trade_date'].max()
    latest = df[df['trade_date'] == latest_date][available].dropna()

    if len(latest) < 100:
        return latest

    # 标准化
    means = latest.mean()
    stds = latest.std()
    stds[stds < 1e-10] = 1.0
    standardized = (latest - means) / stds

    # Gram-Schmidt 正交化
    n = len(available)
    orthogonal = np.zeros_like(standardized.values)

    for i in range(n):
        v = standardized.values[:, i].copy()

        # 减去在前面所有向量上的投影
        for j in range(i):
            u = orthogonal[:, j]
            norm_sq = np.dot(u, u)
            if norm_sq > 1e-10:
                proj = np.dot(v, u) / norm_sq
                v = v - proj * u

        orthogonal[:, i] = v

    # 创建结果 DataFrame
    result = pd.DataFrame(orthogonal, index=latest.index, columns=[f'{f}_orth' for f in available])

    return result


def remove_redundant_factors(factor_names: List[str], corr_matrix: pd.DataFrame, threshold: float = 0.7) -> List[str]:
    """
    移除冗余因子 (保留 IC 较高的)

    参数
    ----------
    factor_names : 因子名称列表
    corr_matrix : 相关性矩阵
    threshold : 相关性阈值

    返回
    -------
    保留的因子列表
    """
    pairs = find_highly_correlated_pairs(corr_matrix, threshold)

    # 记录需要移除的因子
    to_remove = set()

    for f1, f2, corr in pairs:
        # 如果两个因子都还没被移除，移除后一个
        if f1 not in to_remove and f2 not in to_remove:
            to_remove.add(f2)

    return [f for f in factor_names if f not in to_remove]
