"""
morning_briefing.py — 盘前简报: 昨日复盘 + 集合竞价 → 因子权重调节
=====================================================================
两大信号源:
  1. 昨日复盘: 从parquet日线数据计算 (涨跌比/涨停跌停/量能的趋势/板块轮动)
  2. 集合竞价: 从实时行情API获取 (开盘方向/竞价活跃度/市场情绪)

输出: combined_signal → 输入market_microstate的因子权重调节
=====================================================================
"""
import pandas as pd
import numpy as np
from datetime import datetime, time
from pathlib import Path
from typing import Optional


# ──────────────────────────────────────────────────────
# 信号1: 昨日复盘 (从parquet计算)
# ──────────────────────────────────────────────────────
def review_yesterday(df: pd.DataFrame) -> dict:
    """
    从日线数据计算昨日的市场状态.
    Returns dict with keys:
      up_ratio, median_ret, zt_count, dt_count,
      lag1_autocorr, micro_regime, volume_change,
      sector_rotation, sentiment_score
    """
    dates = sorted(df["trade_date"].unique())
    if len(dates) < 2:
        return {"error": "数据不足"}

    latest = dates[-1]
    today = df[df["trade_date"] == latest].copy()
    today = today.replace([np.inf, -np.inf], np.nan)

    # 涨跌比
    rets = today["returns"].dropna()
    up_ratio = (rets > 0).mean()

    # 中位数涨跌
    median_ret = rets.median()

    # 涨停/跌停 (≈9.5%)
    zt_count = (rets >= 0.095).sum()
    dt_count = (rets <= -0.095).sum()
    zt_dt_ratio = zt_count / max(dt_count, 1)

    # Lag-1 自相关 → 微观状态
    yesterday = df[df["trade_date"] == dates[-2]].copy()
    yesterday_map = yesterday.set_index("ts_code")["returns"]
    today = today.copy()
    today["prev_ret"] = today["ts_code"].map(yesterday_map)
    corr_data = today.dropna(subset=["returns", "prev_ret"])
    lag1_corr = corr_data["returns"].corr(corr_data["prev_ret"]) if len(corr_data) > 100 else 0

    if lag1_corr > 0.15:
        micro_regime = "momentum"
    elif lag1_corr < -0.15:
        micro_regime = "reversal"
    else:
        micro_regime = "neutral"

    # 量能变化 (最近2日对比)
    if len(dates) >= 3:
        prev_day = df[df["trade_date"] == dates[-2]]
        vol_today = today["amount"].sum()
        vol_yesterday = prev_day["amount"].sum()
        volume_change = vol_today / vol_yesterday - 1 if vol_yesterday > 0 else 0
    else:
        volume_change = 0

    # 板块轮动估算: 各板块的相对表现
    # 用涨幅分布在不同维度的差异来近似
    sector_rotation = _estimate_sector_rotation(today)

    # 综合情绪评分 (0-100)
    # 涨跌比(50分) + 涨停跌停比(20分) + 量能(15分) + lag1方向(15分)
    sentiment_score = (
        up_ratio * 50
        + min(zt_dt_ratio / 10, 1) * 20
        + max(0, (0.5 + volume_change)) * 15
        + (0.5 if micro_regime == "momentum" else 0.3) * 15
    )
    sentiment_score = min(max(sentiment_score, 0), 100)

    # 强势板块列表 (涨幅均值排序)
    sector_list = sorted(sector_rotation.items(), key=lambda x: x[1]["avg_ret"], reverse=True)

    return {
        "date": str(latest.date()),
        "up_ratio": round(up_ratio, 3),
        "median_ret": round(median_ret, 4),
        "zt_count": int(zt_count),
        "dt_count": int(dt_count),
        "zt_dt_ratio": round(zt_dt_ratio, 2),
        "lag1_autocorr": round(lag1_corr, 4),
        "micro_regime": micro_regime,
        "volume_change": round(volume_change, 4),
        "sentiment_score": round(sentiment_score, 1),
        "top_sectors": [{"name": s[0], **s[1]} for s in sector_list[:5]],
    }


def _estimate_sector_rotation(today: pd.DataFrame) -> dict:
    """用价格聚类估算板块轮动 (用代码前缀近似)"""
    code_map = {
        "60": "沪主板", "00": "深主板", "30": "创业板", "688": "科创板",
    }
    sectors = {}
    for _, row in today.iterrows():
        code = str(row.get("ts_code", ""))
        ret = row.get("returns", np.nan)
        if pd.isna(ret):
            continue
        prefix = code[:2] if code[:2] in ("60", "30") else code[:3] if code[:3] in ("688") else code[:2] if code[:2] == "00" else "其他"
        sector = code_map.get(prefix, "其他")
        if sector not in sectors:
            sectors[sector] = {"rets": [], "count": 0}
        sectors[sector]["rets"].append(ret)
        sectors[sector]["count"] += 1

    result = {}
    for sname, sdata in sectors.items():
        if sdata["count"] > 0:
            arr = np.array(sdata["rets"])
            result[sname] = {
                "avg_ret": round(float(np.mean(arr)), 4),
                "up_ratio": round(float((arr > 0).mean()), 3),
                "count": sdata["count"],
            }
    return result


# ──────────────────────────────────────────────────────
# 信号2: 集合竞价 (从实时行情API获取)
# ──────────────────────────────────────────────────────
def check_auction_mood(
    sample_codes: Optional[list] = None,
    api_url: str = "http://localhost:8005",
    n_sample: int = 50,
) -> dict:
    """
    通过采样一批股票的集合竞价数据，判断开盘情绪.
    需要在 9:20-9:25 调用才有意义.
    Returns dict with keys:
      gap_up_ratio, gap_down_ratio, avg_gap_pct,
      auction_activity, auction_sentiment, is_trading_hours
    """
    now = datetime.now()
    is_auction = (now.hour == 9 and 20 <= now.minute <= 25)
    is_open = (now.hour >= 9 and now.minute >= 30)

    if not is_auction and not is_open:
        return {
            "is_trading_hours": False,
            "message": "非交易时段 (集合竞价9:20-9:25)",
            "gap_up_ratio": 0,
            "gap_down_ratio": 0,
            "auction_sentiment": "unknown",
        }

    if sample_codes is None or len(sample_codes) < 10:
        sample_codes = _auto_sample_codes(n_sample)

    import requests
    gaps = []
    activity_scores = []

    for code in sample_codes:
        try:
            r = requests.post(f"{api_url}/api/stock/realtime",
                              json={"symbol": code}, timeout=3)
            if not r.ok:
                continue
            d = r.json()
            open_px = float(d.get("今开", 0))
            pre_close = float(d.get("昨收", d.get("pre_close", 0)))
            if open_px > 0 and pre_close > 0:
                gap = open_px / pre_close - 1
                gaps.append(gap)
                # 竞价活跃度: 用开盘成交量估算
                vol = float(d.get("成交量", 0))
                activity_scores.append(min(vol / 1e5, 5))  # cap at 5
        except:
            continue

    if len(gaps) < 10:
        return {
            "is_trading_hours": is_auction or is_open,
            "message": f"仅获取到{len(gaps)}只有效数据",
            "gap_up_ratio": 0,
            "gap_down_ratio": 0,
            "auction_sentiment": "unknown",
        }

    gaps_arr = np.array(gaps)
    gap_up_ratio = float((gaps_arr > 0.005).mean())
    gap_down_ratio = float((gaps_arr < -0.005).mean())
    flat_ratio = 1 - gap_up_ratio - gap_down_ratio
    avg_gap = float(np.median(gaps_arr))

    avg_activity = float(np.mean(activity_scores)) if activity_scores else 0

    # 综合开盘情绪
    net_ratio = gap_up_ratio - gap_down_ratio
    if net_ratio > 0.15:
        auction_sentiment = "bullish"
    elif net_ratio < -0.15:
        auction_sentiment = "bearish"
    elif avg_activity > 2.0:
        auction_sentiment = "active_neutral"
    else:
        auction_sentiment = "sluggish"

    return {
        "is_trading_hours": is_auction or is_open,
        "sampled": len(gaps),
        "gap_up_ratio": round(gap_up_ratio, 3),
        "gap_down_ratio": round(gap_down_ratio, 3),
        "flat_ratio": round(flat_ratio, 3),
        "avg_gap_pct": round(avg_gap * 100, 2),
        "auction_activity": round(avg_activity, 2),
        "auction_sentiment": auction_sentiment,
        "message": _auction_message(net_ratio, avg_activity, avg_gap),
    }


def _auto_sample_codes(n: int = 50) -> list:
    """生成采样股票列表 (均匀分布各板块)"""
    prefixes = ["600", "601", "603", "000", "002", "300", "301", "688"]
    samples = []
    for p in prefixes:
        for suffix in ["001", "005", "010", "015", "020", "025", "030", "035"]:
            code = p + suffix
            market = ".SH" if p.startswith(("6", "9")) else ".SZ"
            samples.append(code + market)
    return samples[:n]


def _auction_message(net_ratio: float, activity: float, avg_gap: float) -> str:
    if net_ratio > 0.2 and activity > 1.5:
        return f"强势开盘: 跳空高开比例高, 竞价活跃"
    elif net_ratio > 0.05:
        return f"偏多开盘: 高开略多, 注意量能配合"
    elif net_ratio < -0.2 and activity > 1.5:
        return f"弱势开盘: 跳空低开普遍, 竞价放量偏空"
    elif net_ratio < -0.05:
        return f"偏空开盘: 低开居多, 观察承接"
    else:
        return f"平开为主: 方向不明, 等开盘后确认"


# ──────────────────────────────────────────────────────
# 综合输出
# ──────────────────────────────────────────────────────
def combine_signals(
    review: dict,
    auction: dict,
    current_position_ratio: float = 0.5,
) -> dict:
    """
    合并昨日复盘 + 集合竞价 → 仓位调节系数 + 因子权重调节.
    返回:
      position_multiplier: 0.0-1.0, 叠加到regime仓位
      factor_adjust: "momentum"/"reversal"/"neutral"
      confidence: "high"/"medium"/"low"
    """
    # 基础分: sentiment_score 转成 0-1
    sentiment = review.get("sentiment_score", 50) / 100
    lag1 = review.get("lag1_autocorr", 0)
    micro = review.get("micro_regime", "neutral")

    # 竞价修正
    auction_sent = auction.get("auction_sentiment", "unknown")
    auction_gap = auction.get("avg_gap_pct", 0)

    # 竞价方向 vs 微观状态 的一致性
    # 动量市 + 高开 = 延续 → 加仓
    # 反转市 + 高开 = 透支 → 减仓
    agreement = 0
    if micro == "momentum" and auction_sent == "bullish":
        agreement = 1  # 一致看多
    elif micro == "reversal" and auction_sent == "bearish":
        agreement = 1  # 一致看空
    elif micro == "momentum" and auction_sent == "bearish":
        agreement = -1  # 分歧
    elif micro == "reversal" and auction_sent == "bullish":
        agreement = -1  # 分歧
    else:
        agreement = 0  # 中性

    # 综合仓位乘数
    # sentiment决定基础分, agreement做加减
    base = sentiment  # 0-1
    if agreement == 1:
        base = min(base + 0.1, 1.0)
    elif agreement == -1:
        base = max(base - 0.15, 0)

    # 置信度
    if abs(auction_gap) > 1.0 and auction.get("sampled", 0) > 20:
        confidence = "high"
    elif sentiment > 0.3 and sentiment < 0.7:
        confidence = "medium"
    else:
        confidence = "low"

    # 因子调节方向 (与micro保持一致, 但竞价反向时减弱)
    if agreement == -1:
        factor_adjust = "neutral"  # 分歧时不做因子调节
    elif micro == "momentum":
        factor_adjust = "momentum"
    elif micro == "reversal":
        factor_adjust = "reversal"
    else:
        factor_adjust = "neutral"

    return {
        "position_multiplier": round(base, 2),
        "factor_adjust": factor_adjust,
        "confidence": confidence,
        "agreement": agreement,
        "summary": _build_summary(review, auction, base, agreement),
    }


def _build_summary(review: dict, auction: dict, multiplier: float, agreement: int) -> str:
    lines = []
    d = review.get("date", "?")
    up = review.get("up_ratio", 0) * 100
    zt = review.get("zt_count", 0)
    dt = review.get("dt_count", 0)
    micro = review.get("micro_regime", "?")
    lines.append(f"昨日({d}): 涨跌比{up:.0f}% 涨停{zt}/跌停{dt} 市场={micro}")

    if auction.get("is_trading_hours"):
        gap = auction.get("avg_gap_pct", 0)
        lines.append(f"开盘: 跳空{'+' if gap>0 else ''}{gap:.1f}% 情绪={auction.get('auction_sentiment','?')}")

    if agreement == 1:
        lines.append("信号一致: 微向延续, 正常操作")
    elif agreement == -1:
        lines.append("信号分歧: 竞价与昨日趋势相反, 谨慎")
    else:
        lines.append("信号中性: 无明确方向")

    lines.append(f"仓位调节系数: {multiplier:.2f}")
    return " | ".join(lines)
