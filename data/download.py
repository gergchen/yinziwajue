"""
数据下载模块
============================================================
职责: 从 Tushare / AkShare 下载 A 股日线行情
输出: parquet 文件（含 next_return 前向收益列）
约束:
  - 不补数据
  - 不猜测缺失值
  - 可重新下载复现
============================================================
"""
import os
import logging
from pathlib import Path
from typing import Optional

import pandas as pd
import numpy as np
from tqdm import tqdm

from config import DATA_DIR, DATA_SOURCE, TUSHARE_TOKEN, START_DATE, END_DATE

logger = logging.getLogger(__name__)


# ============================================================
#  数据下载主函数
# ============================================================

def download_all(
    source: str = DATA_SOURCE,
    start_date: str = START_DATE,
    end_date: str = END_DATE,
    save_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """
    下载全 A 日线数据并保存为 parquet.

    流程:
      1. 获取股票列表
      2. 逐只下载日线
      3. 拼接、计算收益列
      4. 写出 parquet

    返回: 清洗后的 DataFrame
    """
    save_dir = save_dir or DATA_DIR
    save_dir.mkdir(parents=True, exist_ok=True)

    if source == "tushare":
        df = _download_tushare(start_date, end_date)
    elif source == "akshare":
        df = _download_akshare(start_date, end_date)
    else:
        raise ValueError(f"未知数据源: {source}")

    if df.empty:
        logger.error("未下载到任何数据，请检查网络 / token")
        return df

    #  计算收益列
    df = _compute_returns(df)
    df = _validate_data(df)

    #  写出
    path = save_dir / "daily.parquet"
    df.to_parquet(path, index=False)
    logger.info("数据已保存 -> %s  (%s 行, %s 只股票)",
                path, len(df), df["ts_code"].nunique())
    return df


# ============================================================
#  Tushare 下载
# ============================================================

def _download_tushare(start_date: str, end_date: str) -> pd.DataFrame:
    """使用 Tushare Pro API 下载全 A 日线。"""
    if not TUSHARE_TOKEN:
        logger.warning("TUSHARE_TOKEN 未设置，跳过 Tushare")
        return pd.DataFrame()

    import tushare as ts
    ts.set_token(TUSHARE_TOKEN)
    pro = ts.pro_api()

    # 获取交易日历
    cal = pro.trade_cal(start_date=start_date, end_date=end_date, is_open="1")
    if cal.empty:
        logger.error("交易日历为空")
        return pd.DataFrame()
    trade_dates = sorted(cal["cal_date"].tolist())
    logger.info("交易日范围: %s -> %s  (%s 天)", trade_dates[0], trade_dates[-1], len(trade_dates))

    # 股票列表（排除北交所 8xx）
    stocks = pro.stock_basic(list_status="L", fields="ts_code")
    codes = [c for c in stocks["ts_code"] if not c.startswith("8")]
    logger.info("待下载股票数: %s", len(codes))

    rows = []
    for code in tqdm(codes, desc="Tushare 下载"):
        try:
            d = pro.daily(
                ts_code=code,
                start_date=start_date,
                end_date=end_date,
                fields="ts_code,trade_date,open,high,low,close,vol,amount",
            )
            if not d.empty:
                rows.append(d)
        except Exception as e:
            logger.debug("跳过 %s: %s", code, e)

    if not rows:
        return pd.DataFrame()

    df = pd.concat(rows, ignore_index=True)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df = df.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)
    return df


# ============================================================
#  AkShare 下载（备选源）
# ============================================================

def _download_akshare(start_date: str, end_date: str) -> pd.DataFrame:
    """使用 AkShare 下载全 A 日线（无需 token，但较慢）。"""
    try:
        import akshare as ak
    except ImportError:
        logger.error("请安装 akshare: pip install akshare")
        return pd.DataFrame()

    # AkShare 取个股日线: 获取全部 A 股代码
    stock_info = ak.stock_info_a_code_name()
    codes = stock_info["code"].tolist()
    # 过滤北交所
    codes = [c for c in codes if not c.startswith("8")]
    logger.info("AkShare 待下载股票数: %s", len(codes))

    rows = []
    for code in tqdm(codes, desc="AkShare 下载"):
        try:
            d = ak.stock_zh_a_hist(
                symbol=code,
                period="daily",
                start_date=start_date,
                end_date=end_date,
                adjust="qfq",
            )
            if d.empty:
                continue
            # 统一列名
            d = d.rename(columns={
                "日期": "trade_date",
                "开盘": "open",
                "最高": "high",
                "最低": "low",
                "收盘": "close",
                "成交量": "vol",
                "成交额": "amount",
            })
            d["ts_code"] = code + ".SZ" if code.startswith("0") or code.startswith("3") else code + ".SH"
            d = d[["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"]]
            d["trade_date"] = pd.to_datetime(d["trade_date"])
            rows.append(d)
        except Exception as e:
            logger.debug("跳过 %s: %s", code, e)

    if not rows:
        return pd.DataFrame()

    df = pd.concat(rows, ignore_index=True)
    df = df.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)
    return df


# ============================================================
#  收益列构造
# ============================================================

def _compute_returns(df: pd.DataFrame) -> pd.DataFrame:
    """
    在 df 上构造收益相关列（原地新建列，不修改输入）。

    returns    : 当日收益率      close / prev_close - 1
    next_return: 前向 1 日收益率  shift(-1) returns
    vwap       : 均价            amount / vol
    log_return : 对数收益率       ln(close / prev_close)
    """
    df = df.copy()
    # 按股票分组计算
    df["returns"] = df.groupby("ts_code")["close"].pct_change()
    df["next_return"] = df.groupby("ts_code")["returns"].shift(-1)
    df["log_return"] = df.groupby("ts_code")["close"].transform(lambda s: np.log(s / s.shift(1)))
    df["vwap"] = df["amount"] / df["vol"]
    # 将 inf 替换为 nan
    df = df.replace([np.inf, -np.inf], np.nan)
    return df



def _validate_data(df: pd.DataFrame) -> pd.DataFrame:
    """数据质量检查，记录异常但不删除数据"""
    issues = []

    # 1. close/vol 为 0 或负数
    if "close" in df.columns:
        bad_close = (df["close"] <= 0).sum()
        if bad_close > 0:
            issues.append(f"close<=0: {bad_close} rows")
    if "vol" in df.columns:
        bad_vol = (df["vol"] <= 0).sum()
        if bad_vol > 0:
            issues.append(f"vol<=0: {bad_vol} rows")

    # 2. 极端涨跌幅 (>22%)
    if "returns" in df.columns:
        extreme = (df["returns"].abs() > 0.22).sum()
        if extreme > 0:
            issues.append(f"极端涨跌幅(|ret|>22%): {extreme} rows")

    # 3. 每日股票数量检查
    if "trade_date" in df.columns and "ts_code" in df.columns:
        daily_counts = df.groupby("trade_date")["ts_code"].nunique()
        median_count = daily_counts.median()
        if median_count > 0:
            low_days = (daily_counts < median_count * 0.5).sum()
            if low_days > 0:
                issues.append(f"股票数量异常日(低于中位数50%): {low_days} days")

    if issues:
        logger.warning("数据质量检查发现问题:\n  " + "\n  ".join(issues))
    else:
        logger.info("数据质量检查通过 (%s 行, %s 只股票)", len(df), df["ts_code"].nunique())

    return df

# ============================================================
#  独立运行入口
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    df = download_all()
    if not df.empty:
        print("列名:", df.columns.tolist())
        print("日期范围:", df["trade_date"].min(), "->", df["trade_date"].max())
        print("股票数:", df["ts_code"].nunique())


