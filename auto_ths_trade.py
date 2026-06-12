#!/usr/bin/env python3
"""
auto_ths_trade.py — 一键信号生成 + 同花顺自动下单
====================================================
用法:
  python auto_ths_trade.py                   # 只看信号, 不下单
  python auto_ths_trade.py --execute         # 看信号 + 下单到同花顺
  python auto_ths_trade.py --top-n 10        # 买前10只
  python auto_ths_trade.py --cash 168000     # 指定可用资金

流程:
  1. 加载本地日线数据 (到昨日)
  2. 计算核心因子 (仅最近10天, 15个因子)
  3. 市场状态检测 + 仓位建议
  4. 综合评分排名 → Top N
  5. 连接同花顺模拟账户 → 批量买入
  6. 记录交易日志
"""
import sys, json, argparse, time
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

# load_data is imported in fallback_load() only
from factors.factory import list_factors, get_factor
from factors.news_sentiment import AnnouncementFilter
from regime.regime_detector import RegimeDetector

from config import (
    REGIME_RULES, PARQUET_FILE, ACCOUNT_FILE,
    BUY_FACTORS, STOP_LOSS, TAKE_PROFIT,
    get_name,
)

# ── 核心因子列表 (只算这些, 快) ──
CORE_FACTORS = [
    "overnight_ret", "rev_1", "rev_3", "close_position",
    "intraday_mom", "amihud_5", "volume_shock", "volatility_60",
    "turnover_20", "ma_gap_5", "momentum_20", "rsi_14",
    "ma_5", "ma_10", "ma_20",
]


def load_and_compute():
    """加载预计算因子数据 (从 1.5GB 缓存, 10秒搞定)"""
    print("[1/5] 加载预计算因子数据 ...")

    from data_pipeline import FactorDataSource
    fds = FactorDataSource()
    if not fds.load(window=120):
        print("  [FAIL] 无法加载因子缓存, 尝试原始数据...")
        return fallback_load()

    df = fds.df
    print("  %d 列因子, %d 只股票, %d 个交易日" % (len(df.columns), df["ts_code"].nunique(), df["trade_date"].nunique()))

    dates = sorted(df["trade_date"].unique())
    last_date = dates[-1]
    print("  数据截至: %s" % last_date.date())

    # 市场状态 (只用最近120天, 避免全量groupby太慢)
    print("\n[2/5] 市场状态检测 ...")
    sys.stdout.flush()
    recent_dates = sorted(df["trade_date"].unique())[-120:]
    df_recent = df[df["trade_date"].isin(recent_dates)].copy()
    df_recent = RegimeDetector().classify(df_recent)
    # 从最新一天取 regime
    if "regime" in df_recent.columns:
        latest_regime = df_recent[df_recent["trade_date"] == last_date]["regime"]
        current_regime = latest_regime.mode()[0] if len(latest_regime) > 0 else "sideways"
    else:
        current_regime = "sideways"
    rule = REGIME_RULES[current_regime]
    print("  状态: %s (%s)" % (rule["cn"], current_regime))
    print("  仓位: %.0f%%" % (rule["position"] * 100))

    latest = df[df["trade_date"] == last_date].copy()
    return df, latest, current_regime, rule, last_date


def fallback_load():
    """回退: 从原始数据算因子 (慢, 但兜底)"""
    print("\n[回退] 从原始数据加载并重算因子 ...")
    from data.loader import load_data
    df = load_data(use_cache=True)
    df = df.replace([np.inf, -np.inf], np.nan)

    for col in ["returns", "next_return"]:
        if col not in df.columns:
            df[col] = df.groupby("ts_code")["close"].pct_change()
            if col == "next_return":
                df[col] = df.groupby("ts_code")["returns"].shift(-1)

    dates = sorted(df["trade_date"].unique())
    last_date = dates[-1]

    df = RegimeDetector().classify(df)
    current_regime = df.groupby("trade_date")["regime"].last().mode()[0]
    rule = REGIME_RULES[current_regime]

    # 算最近120天的因子
    df_120 = df[df["trade_date"].isin(dates[-120:])].copy()
    for name in CORE_FACTORS:
        if name in df_120.columns:
            continue
        try:
            df_120[name] = get_factor(name).compute(df_120)
            sys.stdout.write("  + %s\n" % name)
            sys.stdout.flush()
        except Exception as e:
            pass

    latest = df_120[df_120["trade_date"] == last_date].copy()
    return df_120, latest, current_regime, rule, last_date


def score_and_rank(latest, current_regime, rule):
    """综合评分 + 排名"""
    print("\n[4/5] 综合评分 ...")

    # 可用因子
    available = [f for f in CORE_FACTORS if f in latest.columns]
    print("  有效因子: %d 个" % len(available))

    # 标准化 + 加权求和
    score = pd.Series(0.0, index=latest.index)
    contributions = {}

    for name in available:
        col = latest[name].dropna()
        if len(col) < 100:
            continue
        z = (col - col.mean()) / (col.std() + 1e-10)
        direction, weight = BUY_FACTORS.get(name, ("long", 0.5))
        sign = 1 if direction == "long" else -1
        contrib = z.fillna(0) * weight * sign
        score.loc[contrib.index] += contrib.values
        contributions[name] = (weight, sign)

    latest["composite_score"] = score.values

    # 过滤正分 + 排序
    positive = latest[latest["composite_score"] > 0].copy()
    ranked = positive.sort_values("composite_score", ascending=False)

    # 涨停过滤
    prev_date = sorted(latest["trade_date"].unique())[-1]
    # 用前一天的returns过滤
    exclude = set()
    for _, row in ranked.iterrows():
        ret = row.get("returns", 0)
        code = str(row["ts_code"]).split(".")[0]
        if pd.notna(ret) and ret >= 0.095:
            exclude.add(row["ts_code"])

    if exclude:
        print("  涨停过滤: 排除 %d 只" % len(exclude))
        ranked = ranked[~ranked["ts_code"].isin(exclude)]

    # ST/*ST 过滤 — 从本地缓存批量读名称, 不走API
    st_exclude = set()
    name_cache_path = PROJECT_ROOT / "data" / "cache" / "stock_names.json"
    name_map = {}
    if name_cache_path.exists():
        with open(name_cache_path, "r", encoding="utf-8") as f:
            name_map = json.load(f)
    for _, row in ranked.iterrows():
        code = str(row["ts_code"]).split(".")[0]
        name = name_map.get(code, "")
        if "ST" in name.upper():
            st_exclude.add(row["ts_code"])
    if st_exclude:
        print("  ST过滤: 排除 %d 只" % len(st_exclude))
        ranked = ranked[~ranked["ts_code"].isin(st_exclude)]

    # 价格过滤 — 低于2元大概率是退市/僵尸股
    price_exclude = set()
    for _, row in ranked.iterrows():
        price = float(row.get("close", 0))
        if price < 2.0:
            price_exclude.add(row["ts_code"])
    if price_exclude:
        print("  价格过滤: 排除 %d 只 (<2元)" % len(price_exclude))
        ranked = ranked[~ranked["ts_code"].isin(price_exclude)]


    # Blacklist filter (news sentiment)
    try:
        import pandas as _pd
        ann_file = PROJECT_ROOT / "data" / "announcements.parquet"
        if ann_file.exists():
            announcements = _pd.read_parquet(ann_file)
            af = AnnouncementFilter()
            codes_to_check = [str(r["ts_code"]).split(".")[0] for _, r in ranked.head(50).iterrows()]
            safe, blocked = af.filter_stocks(codes_to_check, announcements)
            if blocked:
                print("  Blacklist filter: excluded %d" % len(blocked))
                for code, reason in blocked:
                    print("    - %s: %s" % (code, reason))
                ranked = ranked[~ranked["ts_code"].apply(lambda x: str(x).split(".")[0]).isin([b[0] for b in blocked])]
    except Exception as e:
        print("  Blacklist filter skipped: %s" % e)

    return ranked, available, contributions


def print_signal(ranked, current_regime, rule, last_date):
    """打印选股结果"""
    # 批量加载名称缓存
    name_cache_path = PROJECT_ROOT / "data" / "cache" / "stock_names.json"
    _name_map = {}
    if name_cache_path.exists():
        with open(name_cache_path, "r", encoding="utf-8") as f:
            _name_map = json.load(f)

    regime_cn = rule["cn"]
    print("\n" + "=" * 70)
    print("  今日信号  |  %s  |  状态: %s  |  仓位: %.0f%%" % (
        last_date.date(), regime_cn, rule["position"] * 100))
    print("=" * 70)
    print("  %-4s %-8s %-8s %-8s %-6s" % ("Rank", "代码", "名称", "收盘价", "评分"))
    print("  " + "-" * 50)

    top = ranked.head(30)
    for i, (_, row) in enumerate(top.iterrows()):
        code = str(row["ts_code"]).split(".")[0]
        name = _name_map.get(code, code)
        print("  %-4d %-8s %-8s %-8.2f %-6.4f" % (
            i + 1, code, name[:6], row.get("close", 0), row["composite_score"]))

    return top.head(30)


def execute_ths(top_stocks, cash, max_positions=5):
    """连接同花顺并下单"""
    print("\n[5/5] 连接同花顺下单 ...")
    try:
        import easytrader
        user = easytrader.use("ths")
        user.connect(r"D:\同花顺软件\同花顺\同花顺\xiadan.exe")
        print("  [OK] 连接同花顺成功")

        # 确认
        per_stock = cash / max_positions
        orders = []
        for _, row in top_stocks.head(max_positions).iterrows():
            code = str(row["ts_code"]).split(".")[0]
            price = float(row.get("close", 0))
            shares = int(per_stock / price / 100) * 100
            if shares >= 100:
                orders.append((code, price, shares))

        print("\n  即将买入 %d 只:" % len(orders))
        for code, price, shares in orders:
            name = get_name(code)
            print("    %-8s %-8s %d股 @ %.2f = %.0f元" % (
                code, name, shares, price, shares * price))

        print("\n  5秒后开始下单, Ctrl+C 取消 ...")
        for i in range(5, 0, -1):
            print("    %d..." % i, end=" ", flush=True)
            time.sleep(1)
        print("下单!")

        results = []
        for code, price, shares in orders:
            try:
                user.buy(code, price=price, amount=shares)
                results.append({"code": code, "action": "buy", "shares": shares, "price": price, "status": "OK"})
                print("  [OK] %s 买入 %d 股 @ %.2f" % (code, shares, price))
                time.sleep(1.5)
            except Exception as e:
                results.append({"code": code, "action": "buy", "status": "FAIL", "error": str(e)})
                print("  [FAIL] %s: %s" % (code, e))

        # 保存交易日志
        log = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "regime": current_regime,
            "orders": results,
        }
        log_file = PROJECT_ROOT / "reports" / ("ths_trade_%s.json" % datetime.now().strftime("%Y%m%d_%H%M"))
        with open(log_file, "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False, indent=2)
        print("\n  交易日志已保存: %s" % log_file)

    except ImportError:
        print("  [FAIL] easytrader 未安装")
    except Exception as e:
        print("  [FAIL] %s" % e)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="一键信号 + 同花顺自动下单")
    parser.add_argument("--execute", action="store_true", help="执行同花顺下单")
    parser.add_argument("--top-n", type=int, default=10, help="持仓数量 (默认10)")
    parser.add_argument("--cash", type=float, default=168000, help="可用资金 (默认168000)")
    args = parser.parse_args()

    df_recent, latest, current_regime, rule, last_date = load_and_compute()
    ranked, factors_used, _ = score_and_rank(latest, current_regime, rule)
    top = print_signal(ranked, current_regime, rule, last_date)

    if args.execute and rule["position"] > 0:
        execute_ths(top, args.cash, max_positions=args.top_n)
    elif args.execute and rule["position"] == 0:
        print("\n  [SKIP] 市场状态 %s, 建议空仓, 不下单" % rule["cn"])
    else:
        print("\n  [INFO] --execute 参数未指定, 仅查看信号")
        print("  python auto_ths_trade.py --execute  # 执行下单")
