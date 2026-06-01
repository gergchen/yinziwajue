#!/usr/bin/env python3
"""
ths_bridge.py — 同花顺模拟账户桥接工具
=============================================================
功能:
  把你的量化信号转成同花顺模拟账户可执行的交易清单

用法:
  # 首次建仓: 生成买入清单 (Top 500, 初始资金100万)
  python ths_bridge.py --action init --top-n 500 --cash 1000000

  # 季度调仓: 对比上次持仓, 生成买卖diff
  python ths_bridge.py --action rebalance --top-n 500

  # 只查看当前信号 (不生成交易指令)
  python ths_bridge.py --action preview --top-n 500

输出:
  ths_buy.csv       — 买入清单 (同花顺格式: 代码|名称|数量|金额)
  ths_sell.csv      — 卖出清单 (代码|名称|数量)
  ths_holdings.json — 持仓快照 (下次调仓用)
  ths_signal.txt    — 可读的文本报告 (直接粘贴到同花顺)
=============================================================
"""
import os, sys, json, argparse
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data.loader import load_data
from factors.factory import get_factor


# ── 配置 ─────────────────────────────────────────────────
CACHE_FILE = PROJECT_ROOT / "ths_holdings.json"
REPORT_DIR = Path(PROJECT_ROOT) / "reports"
REPORT_DIR.mkdir(exist_ok=True)


# ── 工具函数 ─────────────────────────────────────────────

def normalize_code(ts_code: str) -> str:
    """转成同花顺格式: '000001.SZ' -> '000001'"""
    return ts_code.split(".")[0]


def stock_name_suffix(ts_code: str) -> str:
    """返回交易所后缀用于显示"""
    parts = ts_code.split(".")
    return parts[1] if len(parts) > 1 else ""


def calc_quantity(price: float, target_value: float) -> int:
    """
    计算买入数量 (100的整数倍 = 1手).
    同花顺模拟账户也遵循A股最小交易单位。
    """
    if price <= 0 or target_value <= 0:
        return 0
    shares = int(target_value / price / 100) * 100
    return shares


# ── 核心逻辑 ─────────────────────────────────────────────

def load_and_compute():
    """加载数据, 计算低波动因子, 返回最新交易日截面."""
    print("Loading data ...")
    df = load_data(use_cache=True)
    df = df.replace([np.inf, -np.inf], np.nan)

    # 确保收益列存在
    if "returns" not in df.columns:
        df["returns"] = df.groupby("ts_code")["close"].pct_change()

    # 计算低波动因子 (60日收益标准差)
    print("Computing volatility_60 factor ...")
    factor = get_factor("volatility_60")
    df["volatility_60"] = factor.compute(df)

    # 获取最新交易日
    last_date = df["trade_date"].max()
    latest = df[df["trade_date"] == last_date].copy()
    print(f"  Latest trading day: {last_date.date()}")
    print(f"  Stocks in universe: {len(latest)}")

    # 基础信息
    latest = latest[["ts_code", "close", "volatility_60", "returns"]].dropna()
    # 过滤: 剔除价格 < 1元的 (僵尸/ST股风险高)
    latest = latest[latest["close"] >= 1.0]
    print(f"  After filtering (price>=1): {len(latest)} stocks")

    return latest, last_date


def select_top_n(latest: pd.DataFrame, top_n: int):
    """
    按低波动排序, 选 Top N.
    volatility_60 越低 = 波动越低 = 越优.
    """
    ranked = latest.sort_values("volatility_60", ascending=True)
    selected = ranked.head(top_n).copy()
    selected["rank"] = range(1, len(selected) + 1)
    # 等权分配
    selected["weight"] = 1.0 / len(selected)
    return selected


def load_previous_holdings() -> dict:
    """读取上次的持仓快照."""
    if not CACHE_FILE.exists():
        return {}
    with open(CACHE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_holdings(holdings: dict):
    """保存本次持仓快照."""
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(holdings, f, ensure_ascii=False, indent=2)
    print(f"  Holdings saved: {CACHE_FILE}")


def generate_trade_instructions(
    selected: pd.DataFrame,
    last_date: pd.Timestamp,
    initial_cash: float,
    previous_holdings: dict,
):
    """
    生成完整的交易指令.

    返回:
      (buy_list, sell_list, all_holdings)
    """
    previous_codes = set(previous_holdings.get("holdings", {}).keys())
    current_codes = set(selected["ts_code"].values)

    codes_to_buy = current_codes - previous_codes
    codes_to_sell = previous_codes - current_codes
    codes_to_keep = current_codes & previous_codes

    # 计算每只股票的目标金额 (等权)
    cash_per_stock = initial_cash / len(selected)

    # ── 买入清单 ──
    buy_records = []
    for _, row in selected.iterrows():
        code = row["ts_code"]
        if code in codes_to_sell:
            continue  # 不会同时买卖同一只
        price = row["close"]
        target_value = cash_per_stock
        qty = calc_quantity(price, target_value)
        if qty == 0:
            # 价格太高买不起1手, 把金额分配给其他股票
            continue
        buy_records.append({
            "ts_code": code,
            "code": normalize_code(code),
            "name": f"{normalize_code(code)}.{stock_name_suffix(code)}",
            "price": round(price, 2),
            "quantity": qty,
            "amount": round(qty * price, 2),
            "target_value": round(target_value, 2),
            "volatility": round(row["volatility_60"], 6),
            "rank": int(row["rank"]),
        })

    # ── 卖出清单 ──
    sell_records = []
    for code in codes_to_sell:
        prev = previous_holdings["holdings"].get(code, {})
        qty = prev.get("quantity", 0)
        if qty > 0:
            sell_records.append({
                "ts_code": code,
                "code": normalize_code(code),
                "name": f"{normalize_code(code)}.{stock_name_suffix(code)}",
                "quantity": qty,
                "reason": "退出Top N",
            })

    # ── 完整持仓 ──
    all_holdings = {}
    for _, row in selected.iterrows():
        code = row["ts_code"]
        price = row["close"]
        target_value = cash_per_stock
        qty = calc_quantity(price, target_value)
        all_holdings[code] = {
            "code": normalize_code(code),
            "quantity": qty,
            "price": round(price, 2),
            "weight": round(1.0 / len(selected), 4),
        }

    holdings_snapshot = {
        "date": str(last_date.date()),
        "top_n": len(selected),
        "initial_cash": initial_cash,
        "holdings": all_holdings,
    }

    return buy_records, sell_records, holdings_snapshot


def print_report(
    buy_records: list,
    sell_records: list,
    last_date: pd.Timestamp,
    initial_cash: float,
    top_n: int,
):
    """打印可读的交易报告, 同时写入 txt 文件."""
    lines = []
    lines.append("=" * 60)
    lines.append(f"  同花顺模拟账户交易指令")
    lines.append(f"  生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"  最新交易日: {last_date.date()}")
    lines.append(f"=" * 60)
    lines.append(f"")
    lines.append(f"  策略: 低波动因子 (volatility_60)")
    lines.append(f"  选股: Top {top_n} / 等权重")
    lines.append(f"  初始资金: {initial_cash:,.0f} 元")
    lines.append(f"  每只目标: {initial_cash/top_n:,.0f} 元")
    lines.append(f"")
    lines.append(f"  买入: {len(buy_records)} 只")
    lines.append(f"  卖出: {len(sell_records)} 只")
    lines.append(f"")

    # 买入清单 (按波动率排序, 波动最低的在最前面)
    if buy_records:
        lines.append(f"  ── 买入清单 ──")
        lines.append(f"  {'代码':<10} {'数量':<8} {'金额':<12} {'波动率':<10}")
        lines.append(f"  {'-'*40}")
        for r in buy_records[:30]:  # 打印前30只
            lines.append(f"  {r['code']:<10} {r['quantity']:<8} {r['amount']:<12,.0f} {r['volatility']:<10.4f}")
        if len(buy_records) > 30:
            lines.append(f"  ... 还有 {len(buy_records)-30} 只, 见 ths_buy.csv")
        lines.append(f"")

    # 卖出清单
    if sell_records:
        lines.append(f"  ── 卖出清单 ──")
        for r in sell_records[:20]:
            lines.append(f"  {r['code']:<10} {r['quantity']:<8}  {r['reason']}")
        if len(sell_records) > 20:
            lines.append(f"  ... 还有 {len(sell_records)-20} 只, 见 ths_sell.csv")
        lines.append(f"")

    # 统计
    total_buy_amount = sum(r["amount"] for r in buy_records)
    lines.append(f"  买入总金额: {total_buy_amount:,.0f} 元")
    cash_remaining = initial_cash - total_buy_amount
    lines.append(f"  剩余现金: {cash_remaining:,.0f} 元")
    lines.append(f"")
    lines.append(f"  ── 操作步骤 ──")
    lines.append(f"  1. 打开同花顺 -> 模拟账户")
    lines.append(f"  2. 如果已有持仓, 先卖出 ths_sell.csv 中的股票")
    lines.append(f"  3. 按 ths_buy.csv 批量买入")
    lines.append(f"  4. 保存 ths_holdings.json, 下次调仓用")
    lines.append(f"")
    lines.append(f"  ⚠ 同花顺单笔上限100万股, 单票金额过大时请分批下单")
    lines.append(f"=" * 60)

    text = "\n".join(lines)
    print(f"\n{text}")

    # 写入文件
    txt_path = REPORT_DIR / "ths_signal.txt"
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"\n  报告已保存: {txt_path}")


def export_csvs(buy_records: list, sell_records: list, report_dir: Path):
    """导出 CSV 供同花顺导入."""
    # 买入清单
    if buy_records:
        df_buy = pd.DataFrame(buy_records)
        df_buy = df_buy[[
            "code", "name", "price", "quantity", "amount",
            "target_value", "volatility", "rank"
        ]]
        buy_path = report_dir / "ths_buy.csv"
        df_buy.to_csv(buy_path, index=False, encoding="utf-8-sig")
        # 同时输出简洁版: 只有代码和数量 (方便复制)
        simple_path = report_dir / "ths_buy_simple.txt"
        with open(simple_path, "w", encoding="utf-8") as f:
            for r in buy_records:
                f.write(f"{r['code']}\t{r['quantity']}\n")
        print(f"  Buy CSV:  {buy_path}")
        print(f"  Buy TXT:  {simple_path}")

    # 卖出清单
    if sell_records:
        df_sell = pd.DataFrame(sell_records)
        sell_path = report_dir / "ths_sell.csv"
        df_sell.to_csv(sell_path, index=False, encoding="utf-8-sig")
        simple_path = report_dir / "ths_sell_simple.txt"
        with open(simple_path, "w", encoding="utf-8") as f:
            for r in sell_records:
                f.write(f"{r['code']}\t{r['quantity']}\n")
        print(f"  Sell CSV: {sell_path}")
        print(f"  Sell TXT: {simple_path}")


# ── 主入口 ───────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="同花顺模拟账户桥接工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python ths_bridge.py --action init --top-n 500 --cash 1000000
  python ths_bridge.py --action rebalance --top-n 500
  python ths_bridge.py --action preview --top-n 500
        """,
    )
    parser.add_argument(
        "--action", choices=["init", "rebalance", "preview"],
        default="preview",
        help="init=首次建仓, rebalance=季度调仓, preview=仅查看",
    )
    parser.add_argument("--top-n", type=int, default=500,
                        help="选股数量 (默认500, 同花顺建议不超过500)")
    parser.add_argument("--cash", type=float, default=1_000_000,
                        help="初始资金 (默认100万)")
    parser.add_argument("--output", type=str, default=None,
                        help="输出目录 (默认 reports/)")
    args = parser.parse_args()

    report_dir = Path(args.output) if args.output else REPORT_DIR
    report_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"  同花顺模拟账户桥接工具")
    print(f"{'='*60}")
    print(f"  动作: {args.action}")
    print(f"  Top N: {args.top_n}")
    print(f"  资金:  {args.cash:,.0f}")

    # 1. 加载数据 + 计算因子
    latest, last_date = load_and_compute()

    # 2. 选股: 低波动 Top N
    selected = select_top_n(latest, args.top_n)
    print(f"\n  低波动 Top {args.top_n}:")
    print(f"  波动率范围: {selected['volatility_60'].min():.4f} ~ "
          f"{selected['volatility_60'].max():.4f}")
    print(f"  均价: {selected['close'].mean():.2f}")

    # 3. 预览模式: 只打印不保存
    if args.action == "preview":
        print(f"\n  Top 10 预览:")
        print(f"  {'代码':<12} {'收盘价':<10} {'波动率(60d)':<14} {'排名':<6}")
        print(f"  {'-'*42}")
        for _, row in selected.head(10).iterrows():
            code = normalize_code(row["ts_code"])
            print(f"  {code:<12} {row['close']:<10.2f} "
                  f"{row['volatility_60']:<14.6f} {row['rank']:<6.0f}")
        print(f"\n  完整清单请使用 --action init")
        return

    # 4. 读取上次持仓
    previous = load_previous_holdings()
    print(f"\n  上次持仓: {len(previous.get('holdings', {}))} 只 "
          f"({previous.get('date', 'N/A')})")

    # 5. 生成交易指令
    buy_list, sell_list, holdings = generate_trade_instructions(
        selected, last_date, args.cash, previous
    )

    # 6. 打印报告
    print_report(buy_list, sell_list, last_date, args.cash, args.top_n)

    # 7. 导出CSV
    export_csvs(buy_list, sell_list, report_dir)

    # 8. 保存持仓快照 (init 和 rebalance 都保存)
    if args.action in ("init", "rebalance"):
        save_holdings(holdings)

    print(f"\n  ✅ 完成. 文件在 {report_dir}/")


if __name__ == "__main__":
    main()
