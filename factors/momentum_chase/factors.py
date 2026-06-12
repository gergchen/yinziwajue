"""
factors/momentum_chase/factors.py — 动量追涨因子
====================================================
基于龙虎榜数据的动量因子集合
"""
import pandas as pd
import numpy as np
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent


def compute_lhb_net_buy_score(lhb_df):
    """因子1: 龙虎榜净买入强度
    净买额 / 流通市值 -> 标准化到 [0, 1]
    逻辑: 净买入占比越大，主力意愿越强
    """
    if lhb_df.empty:
        return pd.DataFrame()

    df = lhb_df.copy()
    df["net_buy_ratio"] = df["龙虎榜净买额"] / df["流通市值"].replace(0, np.nan)
    df["lhb_net_buy_score"] = df.groupby("上榜日")["net_buy_ratio"].rank(pct=True)
    return df[["代码", "上榜日", "lhb_net_buy_score", "龙虎榜净买额", "涨跌幅"]]


def compute_lhb_consecutive(lhb_df):
    """因子2: 龙虎榜连续上榜次数
    连续N天上榜 = 机构/游资持续关注
    """
    if lhb_df.empty:
        return pd.DataFrame()

    df = lhb_df.copy()
    df["上榜日_dt"] = pd.to_datetime(df["上榜日"])
    
    # Count appearances per stock in rolling 10 days
    counts = df.groupby("代码").apply(
        lambda g: g.sort_values("上榜日_dt").assign(
            lhb_count_10d=lambda x: x["上榜日_dt"].rolling("10D").count()
        )
    ).reset_index(drop=True)
    
    return counts[["代码", "上榜日", "lhb_count_10d"]].drop_duplicates()


def compute_sector_momentum(lhb_df):
    """因子3: 板块动量（龙虎榜同板块集中度）
    同一上榜原因出现多只股票 -> 板块级别资金涌入
    """
    if lhb_df.empty:
        return pd.DataFrame()

    df = lhb_df.copy()
    # Group by date and reason (sector/theme)
    sector_counts = df.groupby(["上榜日", "上榜原因"]).agg(
        stock_count=("代码", "nunique"),
        total_net_buy=("龙虎榜净买额", "sum"),
    ).reset_index()

    # Merge back to get per-stock sector momentum
    df = df.merge(sector_counts, on=["上榜日", "上榜原因"], how="left")
    df["sector_momentum"] = df["stock_count"] * np.sign(df["龙虎榜净买额"])
    df["sector_momentum_score"] = df.groupby("上榜日")["sector_momentum"].rank(pct=True)
    
    return df[["代码", "上榜日", "sector_momentum_score", "stock_count"]].drop_duplicates()


def compute_limit_up_gene(daily_df, lookback=20):
    """因子4: 涨停板基因
    近N天内是否涨停过 -> 有涨停基因的票更容易再次涨停
    """
    if daily_df.empty:
        return pd.Series(dtype=float)

    df = daily_df.copy()
    # Detect limit-up (return >= 9.8% for main board, 19.8% for ChiNext/STAR)
    def is_limit(code, ret):
        code = str(code).split(".")[0]
        if code.startswith(("300", "301", "688", "689")):
            return ret >= 0.198
        return ret >= 0.098

    df["is_limit_up"] = df.apply(lambda r: is_limit(r["ts_code"], r.get("returns", 0)), axis=1)
    
    # Rolling count of limit-ups in last N days
    limit_count = df.groupby("ts_code")["is_limit_up"].rolling(lookback, min_periods=1).sum()
    limit_count = limit_count.reset_index(level=0, drop=True)
    
    return limit_count


def compute_volume_breakout(daily_df, lookback=20):
    """因子5: 量能突破
    今日成交量 / 20日均量 > 2x 且价格上涨 -> 量价齐升
    """
    if daily_df.empty:
        return pd.DataFrame()

    df = daily_df.copy()
    df["avg_vol"] = df.groupby("ts_code")["vol"].transform(
        lambda s: s.rolling(lookback, min_periods=5).mean()
    )
    df["vol_ratio"] = df["vol"] / df["avg_vol"].replace(0, np.nan)
    df["vol_breakout"] = (df["vol_ratio"] > 2.0) & (df["returns"] > 0)
    df["vol_breakout_score"] = df["vol_ratio"].rank(pct=True)
    
    return df[["ts_code", "trade_date", "vol_ratio", "vol_breakout", "vol_breakout_score"]]


def compute_all_momentum_factors(daily_df, lhb_df):
    """计算所有动量因子并合并"""
    # LHB factors
    net_buy = compute_lhb_net_buy_score(lhb_df)
    consecutive = compute_lhb_consecutive(lhb_df)
    sector = compute_sector_momentum(lhb_df)

    # Daily factors
    daily_df = daily_df.copy()
    daily_df["limit_up_gene"] = compute_limit_up_gene(daily_df)
    vol_df = compute_volume_breakout(daily_df)

    return {
        "lhb_net_buy": net_buy,
        "lhb_consecutive": consecutive,
        "sector_momentum": sector,
        "limit_up_gene": daily_df[["ts_code", "trade_date", "limit_up_gene"]],
        "volume_breakout": vol_df,
    }
