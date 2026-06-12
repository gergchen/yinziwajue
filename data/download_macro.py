# -*- coding: utf-8 -*-
"""
大宗商品宏观数据下载模块
============================================================
从 AKShare 下载能源/金属/航运/宏观数据，缓存为 parquet。
数据源: AKShare (免费，无需 API Key)

品种清单:
  - 外盘期货: WTI原油(CL), 天然气(NG), 黄金(GC), 白银(SI), 铜(HG)
  - EIA 原油库存 (周频)
  - BDI 航运指数
  - 中国大宗商品价格指数
  - 中国能源指数
============================================================
"""
import logging
from pathlib import Path
from typing import Dict, Optional

import pandas as pd

logger = logging.getLogger(__name__)

# 外盘期货品种映射
FOREIGN_FUTURES = {
    "wti":    {"symbol": "CL", "name": "WTI原油"},
    "natgas": {"symbol": "NG", "name": "天然气"},
    "gold":   {"symbol": "GC", "name": "COMEX黄金"},
    "silver": {"symbol": "SI", "name": "COMEX白银"},
    "copper": {"symbol": "HG", "name": "COMEX铜"},
}


def download_foreign_futures(
    cache_dir: Path,
    symbols: Optional[Dict] = None,
) -> Dict[str, pd.DataFrame]:
    """
    下载外盘期货日线数据。

    返回: {symbol_name: DataFrame[date, open, high, low, close, ...]}
    """
    import akshare as ak

    symbols = symbols or FOREIGN_FUTURES
    result = {}

    for name, info in symbols.items():
        cache_path = cache_dir / f"macro_{name}.parquet"
        if cache_path.exists():
            logger.info("加载缓存: %s", cache_path)
            result[name] = pd.read_parquet(cache_path)
            continue

        try:
            logger.info("下载 %s (%s) ...", info["name"], info["symbol"])
            df = ak.futures_foreign_hist(symbol=info["symbol"])
            if df is None or df.empty:
                logger.warning("%s 下载为空", name)
                continue

            # 统一列名
            df = df.rename(columns={"date": "date"})
            df["date"] = pd.to_datetime(df["date"])
            df = df.sort_values("date").reset_index(drop=True)

            # 缓存
            df.to_parquet(cache_path, index=False)
            logger.info("已缓存 %s -> %s  (%d 行)", name, cache_path, len(df))
            result[name] = df

        except Exception as e:
            logger.warning("下载 %s 失败: %s", name, e)

    return result


def download_eia_inventory(cache_dir: Path) -> Optional[pd.DataFrame]:
    """
    下载 EIA 原油库存周度数据。

    返回: DataFrame[date, actual, forecast, previous]
    """
    import akshare as ak

    cache_path = cache_dir / "macro_eia_crude.parquet"
    if cache_path.exists():
        logger.info("加载缓存: %s", cache_path)
        return pd.read_parquet(cache_path)

    try:
        logger.info("下载 EIA 原油库存 ...")
        df = ak.macro_usa_eia_crude_rate()
        if df is None or df.empty:
            logger.warning("EIA 数据为空")
            return None

        # 统一列名
        df = df.rename(columns={
            "日期": "date",
            "今值": "actual",
            "预测值": "forecast",
            "前值": "previous",
        })
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)
        df = df[["date", "actual", "forecast", "previous"]]

        df.to_parquet(cache_path, index=False)
        logger.info("已缓存 EIA -> %s  (%d 行)", cache_path, len(df))
        return df

    except Exception as e:
        logger.warning("下载 EIA 失败: %s", e)
        return None


def download_bdi(cache_dir: Path) -> Optional[pd.DataFrame]:
    """
    下载 BDI 波罗的海干散货指数。

    返回: DataFrame[date, value]
    """
    import akshare as ak

    cache_path = cache_dir / "macro_bdi.parquet"
    if cache_path.exists():
        logger.info("加载缓存: %s", cache_path)
        return pd.read_parquet(cache_path)

    try:
        logger.info("下载 BDI 指数 ...")
        df = ak.macro_shipping_bdi()
        if df is None or df.empty:
            logger.warning("BDI 数据为空")
            return None

        df = df.rename(columns={"日期": "date", "最新值": "value"})
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)
        df = df[["date", "value"]]

        df.to_parquet(cache_path, index=False)
        logger.info("已缓存 BDI -> %s  (%d 行)", cache_path, len(df))
        return df

    except Exception as e:
        logger.warning("下载 BDI 失败: %s", e)
        return None


def download_cn_indices(cache_dir: Path) -> Dict[str, pd.DataFrame]:
    """
    下载中国大宗商品/能源指数。

    返回: {index_name: DataFrame[date, value]}
    """
    import akshare as ak

    indices = {
        "cn_commodity": {
            "func": "macro_china_commodity_price_index",
            "name": "中国大宗商品价格指数",
        },
        "cn_energy": {
            "func": "macro_china_energy_index",
            "name": "中国能源指数",
        },
    }

    result = {}

    for idx_name, info in indices.items():
        cache_path = cache_dir / f"macro_{idx_name}.parquet"
        if cache_path.exists():
            logger.info("加载缓存: %s", cache_path)
            result[idx_name] = pd.read_parquet(cache_path)
            continue

        try:
            logger.info("下载 %s ...", info["name"])
            func = getattr(ak, info["func"])
            df = func()
            if df is None or df.empty:
                logger.warning("%s 数据为空", idx_name)
                continue

            df = df.rename(columns={"日期": "date", "最新值": "value"})
            df["date"] = pd.to_datetime(df["date"])
            df = df.sort_values("date").reset_index(drop=True)
            df = df[["date", "value"]]

            df.to_parquet(cache_path, index=False)
            logger.info("已缓存 %s -> %s  (%d 行)", idx_name, cache_path, len(df))
            result[idx_name] = df

        except Exception as e:
            logger.warning("下载 %s 失败: %s", idx_name, e)

    return result


def download_all_macro(cache_dir: Path) -> Dict[str, pd.DataFrame]:
    """
    下载所有宏观数据。

    返回: {data_name: DataFrame}，包含:
      - 外盘期货 (wti, natgas, gold, silver, copper)
      - EIA 库存 (eia)
      - BDI 指数 (bdi)
      - 中国指数 (cn_commodity, cn_energy)
    """
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)

    all_data = {}

    # 1. 外盘期货
    futures = download_foreign_futures(cache_dir)
    all_data.update(futures)

    # 2. EIA 库存
    eia = download_eia_inventory(cache_dir)
    if eia is not None:
        all_data["eia"] = eia

    # 3. BDI
    bdi = download_bdi(cache_dir)
    if bdi is not None:
        all_data["bdi"] = bdi

    # 4. 中国指数
    cn = download_cn_indices(cache_dir)
    all_data.update(cn)

    logger.info("宏观数据下载完成: %d 个品种", len(all_data))
    return all_data


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    data = download_all_macro(cache_dir=Path("d:/claude/yinziwajue/data/raw"))
    for name, df in data.items():
        print(f"  {name}: {len(df)} 行, 列={df.columns.tolist()}")
