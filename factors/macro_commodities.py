# -*- coding: utf-8 -*-
"""
大宗商品宏观因子模块
============================================================
将能源/金属/航运/宏观数据转化为因子，合并到 A 股 DataFrame。
遵循 global_alpha.py 的集成模式。

因子清单 (28个):
  - 价格动量: 5品种 × 3周期 = 15个
  - 波动率: 5品种 = 5个
  - EIA 库存意外: 1个
  - BDI 航运: 2个
  - 中国指数: 4个
  - 跨品种信号: 2个
============================================================
"""
import logging
from pathlib import Path
from typing import Dict, Optional

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

# 品种名称到中文名映射
COMMODITY_NAMES = {
    "wti": "WTI原油",
    "natgas": "天然气",
    "gold": "COMEX黄金",
    "silver": "COMEX白银",
    "copper": "COMEX铜",
}


def compute_commodity_momentum(df: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """
    计算单品种价格动量因子 (5/20/60日)。

    参数:
        df: 含 date, close 列的 DataFrame
        symbol: 品种名前缀 (如 'wti')

    返回:
        DataFrame 含 {symbol}_mom_5, {symbol}_mom_20, {symbol}_mom_60
    """
    result = pd.DataFrame(index=df.index)
    for n in [5, 20, 60]:
        result[f"{symbol}_mom_{n}"] = df["close"].pct_change(n)
    return result


def compute_commodity_volatility(df: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """
    计算单品种 20 日波动率。

    参数:
        df: 含 date, close 列的 DataFrame
        symbol: 品种名前缀

    返回:
        DataFrame 含 {symbol}_vol_20
    """
    result = pd.DataFrame(index=df.index)
    returns = df["close"].pct_change()
    result[f"{symbol}_vol_20"] = returns.rolling(20, min_periods=10).std()
    return result


def compute_eia_surprise(eia_df: pd.DataFrame) -> pd.DataFrame:
    """
    计算 EIA 库存意外因子。

    公式: (actual - forecast) / abs(forecast)
    库存超预期增加 → surprise > 0 → 油价看空 (short 方向)

    参数:
        eia_df: 含 date, actual, forecast, previous 列

    返回:
        DataFrame 含 date, eia_surprise
    """
    df = eia_df[["date", "actual", "forecast", "previous"]].copy()

    # 计算意外值，避免除零
    mask = df["forecast"].notna() & (df["forecast"].abs() > 1e-6)
    df["eia_surprise"] = np.nan
    df.loc[mask, "eia_surprise"] = (
        (df.loc[mask, "actual"] - df.loc[mask, "forecast"]) /
        df.loc[mask, "forecast"].abs()
    )

    return df[["date", "eia_surprise"]]


def compute_bdi_factors(bdi_df: pd.DataFrame) -> pd.DataFrame:
    """
    计算 BDI 航运动量因子 (20/60日)。

    参数:
        bdi_df: 含 date, value 列

    返回:
        DataFrame 含 bdi_mom_20, bdi_mom_60
    """
    df = bdi_df[["date", "value"]].copy()
    df["bdi_mom_20"] = df["value"].pct_change(20)
    df["bdi_mom_60"] = df["value"].pct_change(60)
    return df


def compute_cn_index_factors(index_df: pd.DataFrame, prefix: str) -> pd.DataFrame:
    """
    计算中国指数动量因子 (20/60日)。

    参数:
        index_df: 含 date, value 列
        prefix: 因子名前缀 ('cn_commodity' 或 'cn_energy')

    返回:
        DataFrame 含 {prefix}_mom_20, {prefix}_mom_60
    """
    df = index_df[["date", "value"]].copy()
    df[f"{prefix}_mom_20"] = df["value"].pct_change(20)
    df[f"{prefix}_mom_60"] = df["value"].pct_change(60)
    return df


def compute_cross_signals(
    gold_df: pd.DataFrame,
    copper_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    计算跨品种信号: 金铜比。

    gold_copper_ratio = gold_mom_20 / copper_mom_20
    金铜比上升 → 避险情绪升温 → 看空 (short 方向)

    参数:
        gold_df: 含 date, close 列
        copper_df: 含 date, close 列

    返回:
        DataFrame 含 date, gold_copper_ratio
    """
    gold_mom = gold_df["close"].pct_change(20)
    copper_mom = copper_df["close"].pct_change(20)

    # 避免除零
    mask = copper_mom.abs() > 1e-6
    ratio = pd.Series(np.nan, index=gold_df.index)
    ratio[mask] = gold_mom[mask] / copper_mom[mask]

    result = pd.DataFrame({
        "date": gold_df["date"],
        "gold_copper_ratio": ratio,
    })
    return result


def compute_macro_factors(
    astock_df: pd.DataFrame,
    data_dir: Path,
) -> pd.DataFrame:
    """
    主函数: 计算所有宏观因子并合并到 A 股 DataFrame。

    流程:
      1. 加载缓存的宏观数据
      2. 计算各品种因子
      3. 按 trade_date 合并到 A 股数据
      4. 前向填充 (外盘交易日 ≠ A 股交易日)

    参数:
        astock_df: A 股日线 DataFrame (含 trade_date 列)
        data_dir: 宏观数据缓存目录

    返回:
        合并了宏观因子的 A 股 DataFrame
    """
    data_dir = Path(data_dir)
    result = astock_df.copy()

    # 确保 trade_date 是 datetime
    result["trade_date"] = pd.to_datetime(result["trade_date"])

    # 1. 外盘期货因子
    commodity_dfs = {}
    for symbol in ["wti", "natgas", "gold", "silver", "copper"]:
        cache_path = data_dir / f"macro_{symbol}.parquet"
        if not cache_path.exists():
            logger.debug("缓存不存在: %s, 跳过 %s", cache_path, symbol)
            continue

        df = pd.read_parquet(cache_path)
        df["date"] = pd.to_datetime(df["date"])
        commodity_dfs[symbol] = df

        # 计算动量
        mom = compute_commodity_momentum(df, symbol)
        mom["date"] = df["date"]
        result = result.merge(mom, left_on="trade_date", right_on="date", how="left")
        result.drop("date", axis=1, inplace=True, errors="ignore")

        # 计算波动率
        vol = compute_commodity_volatility(df, symbol)
        vol["date"] = df["date"]
        result = result.merge(vol, left_on="trade_date", right_on="date", how="left")
        result.drop("date", axis=1, inplace=True, errors="ignore")

    # 2. EIA 库存意外
    eia_path = data_dir / "macro_eia_crude.parquet"
    if eia_path.exists():
        eia_df = pd.read_parquet(eia_path)
        eia_df["date"] = pd.to_datetime(eia_df["date"])
        surprise = compute_eia_surprise(eia_df)
        result = result.merge(surprise, left_on="trade_date", right_on="date", how="left")
        result.drop("date", axis=1, inplace=True, errors="ignore")
        # EIA 周频数据前向填充
        result["eia_surprise"] = result.groupby("ts_code")["eia_surprise"].ffill()

    # 3. BDI 航运
    bdi_path = data_dir / "macro_bdi.parquet"
    if bdi_path.exists():
        bdi_df = pd.read_parquet(bdi_path)
        bdi_df["date"] = pd.to_datetime(bdi_df["date"])
        bdi_factors = compute_bdi_factors(bdi_df)
        bdi_merge = bdi_factors[["date", "bdi_mom_20", "bdi_mom_60"]].copy()
        result = result.merge(bdi_merge, left_on="trade_date", right_on="date", how="left")
        result.drop("date", axis=1, inplace=True, errors="ignore")

    # 4. 中国指数
    for idx_name in ["cn_commodity", "cn_energy"]:
        idx_path = data_dir / f"macro_{idx_name}.parquet"
        if not idx_path.exists():
            continue
        idx_df = pd.read_parquet(idx_path)
        idx_df["date"] = pd.to_datetime(idx_df["date"])
        idx_factors = compute_cn_index_factors(idx_df, idx_name)
        factor_cols = [c for c in idx_factors.columns if c not in ["date", "value"]]
        idx_merge = idx_factors[["date"] + factor_cols].copy()
        result = result.merge(idx_merge, left_on="trade_date", right_on="date", how="left")
        result.drop("date", axis=1, inplace=True, errors="ignore")

    # 5. 跨品种信号 (金铜比)
    if "gold" in commodity_dfs and "copper" in commodity_dfs:
        cross = compute_cross_signals(commodity_dfs["gold"], commodity_dfs["copper"])
        result = result.merge(cross, left_on="trade_date", right_on="date", how="left")
        result.drop("date", axis=1, inplace=True, errors="ignore")

    # 6. 前向填充所有宏观因子 (按股票分组)
    macro_cols = [
        c for c in result.columns
        if any(c.endswith(f"_mom_{n}") for n in [5, 20, 60])
        or c.endswith("_vol_20")
        or c in ["eia_surprise", "gold_copper_ratio"]
    ]
    for col in macro_cols:
        if col in result.columns:
            result[col] = result.groupby("ts_code")[col].ffill()

    logger.info("宏观因子计算完成，新增 %d 列", len(macro_cols))
    return result

