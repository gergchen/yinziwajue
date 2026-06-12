#!/usr/bin/env python3
"""
daily_review.py — 每日收盘后自动复盘
====================================================
输出：持仓盈亏、因子归因、vs大盘对比、累计胜率
写入：reports/review_YYYYMMDD.json

用法:
  python daily_review.py              # 运行复盘
  python daily_review.py --json       # 仅输出JSON
"""
import sys, json, argparse
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding="utf-8")

import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")
ACCOUNT_FILE = PROJECT_ROOT / "paper_account.json"
SIGNAL_FILE = PROJECT_ROOT / "reports" / "latest_signal.json"
TRADE_LOG = PROJECT_ROOT / "reports" / "paper_trades.jsonl"
REVIEW_DIR = PROJECT_ROOT / "reports"
DAILY_PARQUET = PROJECT_ROOT / "data" / "raw" / "daily.parquet"


# ============================================================
# Core functions (testable)
# ============================================================

def calc_stock_pnl(cost_price: float, current_price: float, qty: int) -> dict:
    """计算单只股票盈亏"""
    market_value = current_price * qty
    cost_value = cost_price * qty
    pnl = market_value - cost_value
    pnl_pct = (pnl / cost_value * 100) if cost_value > 0 else 0.0
    return {
        "market_value": round(market_value, 2),
        "cost_value": round(cost_value, 2),
        "pnl": round(pnl, 2),
        "pnl_pct": round(pnl_pct, 2),
    }


def calc_portfolio_summary(positions: dict, prices: dict, cash: float) -> dict:
    """汇总组合盈亏"""
    total_market_value = 0.0
    total_cost_value = 0.0
    total_pnl = 0.0
    count = 0

    for code, pos in positions.items():
        qty = pos.get("qty", 0)
        if qty <= 0:
            continue
        cost = pos.get("cost_price", 0)
        price = prices.get(code, cost)
        mv = price * qty
        cv = cost * qty
        total_market_value += mv
        total_cost_value += cv
        total_pnl += (mv - cv)
        count += 1

    total_assets = total_market_value + cash
    total_pnl_pct = (total_pnl / total_cost_value * 100) if total_cost_value > 0 else 0.0

    return {
        "total_positions": count,
        "total_market_value": round(total_market_value, 2),
        "total_cost_value": round(total_cost_value, 2),
        "total_pnl": round(total_pnl, 2),
        "total_pnl_pct": round(total_pnl_pct, 2),
        "cash": round(cash, 2),
        "total_assets": round(total_assets, 2),
    }


def calc_benchmark_return(prev_close: float, current_close: float) -> float:
    """计算基准指数收益率(%)"""
    if prev_close <= 0:
        return 0.0
    return round((current_close - prev_close) / prev_close * 100, 4)


def extract_factor_attribution(trades: list, signal: dict) -> dict:
    """从交易日志和信号中提取因子归因"""
    attribution = {}
    top_stocks = {s["code"]: s for s in signal.get("top_stocks", [])}

    for trade in trades:
        if trade.get("action") != "BUY":
            continue
        code = trade.get("code", "")
        info = top_stocks.get(code, {})
        attribution[code] = {
            "score": trade.get("score", info.get("score", 0)),
            "rank": info.get("rank", 0),
            "reason": trade.get("reason", ""),
            "buy_price": trade.get("price", 0),
        }
    return attribution


def calc_win_rate(pnl_list: list) -> dict:
    """计算胜率统计"""
    if not pnl_list:
        return {"win_count": 0, "loss_count": 0, "win_rate": 0, "avg_win": 0, "avg_loss": 0, "profit_factor": 0}

    wins = [p for p in pnl_list if p > 0]
    losses = [p for p in pnl_list if p < 0]
    total = len(pnl_list)

    avg_win = sum(wins) / len(wins) if wins else 0
    avg_loss = sum(losses) / len(losses) if losses else 0
    total_win = sum(wins) if wins else 0
    total_loss = abs(sum(losses)) if losses else 0
    profit_factor = (total_win / total_loss) if total_loss > 0 else float("inf") if total_win > 0 else 0

    return {
        "win_count": len(wins),
        "loss_count": len(losses),
        "total": total,
        "win_rate": round(len(wins) / total * 100, 1),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "profit_factor": round(profit_factor, 2),
    }


def generate_review(account: dict, prices: dict, benchmark_ret_pct: float, signal: dict = None) -> dict:
    """生成完整复盘报告"""
    positions = account.get("positions", {})
    cash = account.get("cash", 0)
    trades = account.get("trades", [])

    # 持仓明细
    position_details = []
    for code, pos in positions.items():
        qty = pos.get("qty", 0)
        if qty <= 0:
            continue
        cost = pos.get("cost_price", 0)
        price = prices.get(code, cost)
        pnl_info = calc_stock_pnl(cost, price, qty)
        position_details.append({
            "code": code,
            "name": pos.get("name", code),
            "qty": qty,
            "cost_price": cost,
            "current_price": round(price, 2),
            **pnl_info,
            "buy_date": pos.get("buy_date", ""),
        })

    # 组合汇总
    portfolio = calc_portfolio_summary(positions, prices, cash)

    # 因子归因
    signal = signal or {}
    attribution = extract_factor_attribution(trades, signal)

    # 组合收益率 vs 大盘
    portfolio_ret_pct = portfolio["total_pnl_pct"]
    alpha_pct = round(portfolio_ret_pct - benchmark_ret_pct, 4)

    # 累计胜率（从历史交易中统计）
    historical_pnls = []
    # TODO: 从 paper_trades.jsonl 中读取历史卖出盈亏

    report = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "portfolio": portfolio,
        "benchmark_return_pct": benchmark_ret_pct,
        "alpha_pct": alpha_pct,
        "positions": position_details,
        "factor_attribution": attribution,
        "win_rate": calc_win_rate(historical_pnls),
    }
    return report


# ============================================================
# Price fetching
# ============================================================

def get_current_prices(codes: list, trade_date: str = None) -> dict:
    """从daily.parquet获取指定日期的收盘价"""
    if not DAILY_PARQUET.exists():
        return {}

    df = pd.read_parquet(DAILY_PARQUET)
    # ts_code格式: 000001.SZ -> 提取纯代码
    df["code"] = df["ts_code"].astype(str).str.split(".").str[0]

    if trade_date:
        target = pd.to_datetime(trade_date)
    else:
        target = df["trade_date"].max()

    # 取目标日期或最近的数据
    day_data = df[df["trade_date"] == target]
    if day_data.empty:
        # 取每个code最新的一条
        latest = df.sort_values("trade_date").groupby("code").last().reset_index()
        day_data = latest

    price_map = {}
    for code in codes:
        row = day_data[day_data["code"] == code]
        if not row.empty:
            price_map[code] = float(row.iloc[0]["close"])
    return price_map


def get_benchmark_return(trade_date: str = None) -> float:
    """获取沪深300当日收益率(%) — 用全市场平均涨跌幅近似"""
    if not DAILY_PARQUET.exists():
        return 0.0

    df = pd.read_parquet(DAILY_PARQUET)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df["code"] = df["ts_code"].astype(str).str.split(".").str[0]

    if trade_date:
        target = pd.to_datetime(trade_date)
    else:
        target = df["trade_date"].max()

    # 取最近两个交易日计算收益
    dates = sorted(df["trade_date"].unique())
    idx = None
    for i, d in enumerate(dates):
        if d == target:
            idx = i
            break

    if idx is None or idx < 1:
        return 0.0

    today = dates[idx]
    prev = dates[idx - 1]

    today_avg = df[df["trade_date"] == today]["close"].mean()
    prev_avg = df[df["trade_date"] == prev]["close"].mean()

    if prev_avg > 0:
        return round((today_avg - prev_avg) / prev_avg * 100, 4)
    return 0.0


# ============================================================
# CLI
# ============================================================

def load_account():
    if ACCOUNT_FILE.exists():
        with open(ACCOUNT_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"cash": 170000, "positions": {}, "trades": []}


def load_signal():
    if SIGNAL_FILE.exists():
        with open(SIGNAL_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def print_review(report: dict):
    """控制台输出复盘报告"""
    p = report["portfolio"]
    print(f"\n{'='*65}")
    print(f"  每日复盘  |  {report['date']}  |  {report['generated_at']}")
    print(f"{'='*65}")

    print(f"\n  组合概览:")
    print(f"    总资产: {p['total_assets']:,.0f}")
    print(f"    持仓市值: {p['total_market_value']:,.0f}")
    print(f"    可用现金: {p['cash']:,.0f}")
    print(f"    持仓盈亏: {p['total_pnl']:+,.0f} ({p['total_pnl_pct']:+.2f}%)")
    print(f"    大盘基准: {report['benchmark_return_pct']:+.2f}%")
    print(f"    超额收益: {report['alpha_pct']:+.2f}%")

    if report["positions"]:
        print(f"\n  持仓明细:")
        print(f"    {'代码':<8}{'名称':<10}{'股数':<8}{'成本':<10}{'现价':<10}{'盈亏':<12}{'盈亏%':<8}")
        print(f"    {'-'*62}")
        for pos in report["positions"]:
            sign = "+" if pos["pnl"] >= 0 else ""
            print(f"    {pos['code']:<8}{pos['name']:<10}{pos['qty']:<8}"
                  f"{pos['cost_price']:<10.2f}{pos['current_price']:<10.2f}"
                  f"{sign}{pos['pnl']:,.0f}{'':>4}{sign}{pos['pnl_pct']:.2f}%")

    wr = report.get("win_rate", {})
    if wr.get("total", 0) > 0:
        print(f"\n  胜率统计 (历史):")
        print(f"    胜率: {wr['win_rate']}% ({wr['win_count']}/{wr['total']})")
        print(f"    盈亏比: {wr['profit_factor']}")

    print(f"{'='*65}")


def main():
    parser = argparse.ArgumentParser(description="每日复盘")
    parser.add_argument("--json", action="store_true", help="仅输出JSON")
    parser.add_argument("--date", type=str, default=None, help="指定日期(YYYY-MM-DD)")
    args = parser.parse_args()

    account = load_account()
    signal = load_signal()

    codes = list(account.get("positions", {}).keys())
    if not codes:
        print("[INFO] 空仓，无持仓可复盘")
        return

    prices = get_current_prices(codes, args.date)
    benchmark_ret = get_benchmark_return(args.date)

    report = generate_review(account, prices, benchmark_ret, signal)

    # 保存报告
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    date_str = report["date"].replace("-", "")
    out_file = REVIEW_DIR / f"review_{date_str}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"[OK] 报告已保存: {out_file}")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_review(report)


if __name__ == "__main__":
    main()
