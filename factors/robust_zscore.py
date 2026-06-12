# -*- coding: utf-8 -*-
"""
鲁棒 Z-score 计算
============================================================
进阶优化 1: 异常值处理 (MAD 去极值)
============================================================
问题: 极端值（停牌、涨停、数据异常）会导致均值和标准差失真
方案: 使用 MAD (Median Absolute Deviation) 替代传统 Z-score
============================================================
"""
import numpy as np
import pandas as pd


def mad_winsorize(series: pd.Series, n_mad: float = 5.0) -> pd.Series:
    """
    MAD 去极值 (Winsorization)

    参数
    ----------
    series : 原始数据
    n_mad : MAD 倍数阈值 (默认 5 倍)

    返回
    -------
    去极值后的数据
    """
    median = series.median()
    mad = (series - median).abs().median()
    if mad < 1e-10:
        return series

    lower = median - n_mad * mad * 1.4826  # 1.4826 是 MAD 到标准差的转换系数
    upper = median + n_mad * mad * 1.4826

    return series.clip(lower, upper)


def robust_zscore(series: pd.Series, n_mad: float = 5.0) -> pd.Series:
    """
    鲁棒 Z-score (基于 MAD)

    参数
    ----------
    series : 原始数据
    n_mad : MAD 倍数阈值

    返回
    -------
    Z-score 序列
    """
    # 先去极值
    winsorized = mad_winsorize(series, n_mad)

    # 计算 Z-score
    median = winsorized.median()
    mad = (winsorized - median).abs().median()
    if mad < 1e-10:
        return pd.Series(0, index=series.index)

    # MAD 转换为标准差
    mad_std = mad * 1.4826

    return (winsorized - median) / mad_std


def robust_zscore_grouped(df: pd.DataFrame, col: str, group_col: str = 'trade_date', n_mad: float = 5.0) -> pd.Series:
    """
    分组鲁棒 Z-score

    参数
    ----------
    df : DataFrame
    col : 要计算 Z-score 的列名
    group_col : 分组列名 (默认按日期分组)
    n_mad : MAD 倍数阈值

    返回
    -------
    Z-score 序列
    """
    return df.groupby(group_col)[col].transform(lambda x: robust_zscore(x, n_mad))


def clip_extreme_values(series: pd.Series, lower_pct: float = 0.01, upper_pct: float = 0.99) -> pd.Series:
    """
    百分位数截断

    参数
    ----------
    series : 原始数据
    lower_pct : 下截断百分位
    upper_pct : 上截断百分位

    返回
    -------
    截断后的数据
    """
    lower = series.quantile(lower_pct)
    upper = series.quantile(upper_pct)
    return series.clip(lower, upper)
