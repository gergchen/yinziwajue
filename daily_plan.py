#!/usr/bin/env python3
"""
daily_plan.py - 每日实盘操作计划
============================================================
用法:
  python daily_plan.py              # 生成今日操作计划
  python daily_plan.py --execute    # 连接同花顺自动执行(需开同花顺)

执行时机: 每天下午3点收盘后运行
执行顺序: 先卖后买，先止盈止损再调仓
============================================================
"""
import os, sys, json, argparse
from datetime import datetime
from pathlib import Path
import pandas as pd, numpy as np, requests

PROJECT_ROOT = Path(__file__).parent
ASTOCK_API = "http://localhost:8005"

from config import (
    STOP_LOSS, TAKE_PROFIT, TAKE_PROFIT_SELL,
    BUY_FACTORS, SELL_FACTORS, T_FACTORS,
    REGIME_RULES, INITIAL_CAPITAL,
)


# ============================================================
#  工具函数
# ============================================================

def get_realtime(code):
    try:
        r = requests.post(f"{ASTOCK_API}/api/stock/realtime", json={"symbol": code}, timeout=10)
        d = r.json()
        return {"price": float(d.get("\u6700\u65b0\u4ef7", 0)), "name": d.get("\u540d\u79f0", ""), "change": float(d.get("\u6da8\u8dcc\u5e45", 0))}
    except:
        return None

def load_account():
    f = PROJECT_ROOT / "paper_account.json"
    if f.exists():
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    return {"cash": INITIAL_CAPITAL, "positions": {}, "trades": [], "updated": ""}

def check_sell_signals(code, df, last_date):
    stock_data = df[(df['ts_code'].str.startswith(code)) & (df['trade_date'] == last_date)]
    if stock_data.empty:
        return 0, []
    stock_data = stock_data.iloc[0]
    signals = []
    sell_score = 0
    for factor_name, threshold in SELL_FACTORS.items():
        if factor_name in stock_data.index:
            value = stock_data[factor_name]
            if pd.notna(value) and value > threshold:
                signals.append(f"{factor_name}={value:.3f}")
                sell_score += 1
    sell_score = min(sell_score / len(SELL_FACTORS), 1.0)
    return sell_score, signals

def check_t_signals(code, df, last_date):
    stock_data = df[(df['ts_code'].str.startswith(code)) & (df['trade_date'] == last_date)]
    if stock_data.empty:
        return 0, None, []
    stock_data = stock_data.iloc[0]
    signals = []
    t_score = 0
    for factor_name, threshold in T_FACTORS.items():
        if factor_name in stock_data.index:
            value = stock_data[factor_name]
            if pd.notna(value) and value > threshold:
                signals.append(f"{factor_name}={value:.3f}")
                t_score += 1
    direction = None
    if 'close_position_extreme' in stock_data.index:
        cpe = stock_data['close_position_extreme']
        if pd.notna(cpe):
            if cpe > 0.2:
                direction = 'sell'
            elif cpe < -0.2:
                direction = 'buy'
    t_score = min(t_score / len(T_FACTORS), 1.0)
    return t_score, direction, signals


# ============================================================
#  主逻辑
# ============================================================

def generate_plan():
    """生成每日操作计划"""
    account = load_account()
    
    print()
    print("=" * 70)
    print(f"  A股每日操作计划  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    # 加载因子数据
    cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
    df = pd.read_parquet(cache)
    df = df.replace([np.inf, -np.inf], np.nan)
    last_date = df["trade_date"].max()

    # 判断市场环境
    try:
        sys.path.insert(0, str(PROJECT_ROOT))
        from regime.regime_detector import RegimeDetector
        df = RegimeDetector().classify(df)
        regime = df.groupby("trade_date")["regime"].last().mode()[0]
        rule = REGIME_RULES.get(regime, REGIME_RULES["sideways"])
    except:
        rule = REGIME_RULES["sideways"]
        regime = "unknown"

    print(f"\n  市场环境: {rule['cn']}  |  建议仓位: {rule['position']*100:.0f}%")
    print(f"  数据日期: {last_date.strftime('%Y-%m-%d')}")

    # ========== 第一步: 止盈止损检查 ==========
    print(f"\n{'─'*70}")
    print("  第一步: 止盈止损检查")
    print(f"{'─'*70}")

    stop_loss_list = []
    take_profit_list = []

    for code, pos in list(account["positions"].items()):
        rt = get_realtime(code)
        if not rt or rt["price"] <= 0:
            continue
        cost = pos["avg_price"]
        now = rt["price"]
        pnl = (now - cost) / cost

        if pnl <= STOP_LOSS:
            stop_loss_list.append({"code": code, "name": rt["name"], "shares": pos["shares"], "price": now, "pnl": pnl})
            print(f"  !! 止损 {code} {rt['name']} {pos['shares']}股 亏{pnl*100:.1f}% -> 全部卖出")
        elif pnl >= TAKE_PROFIT:
            sell_shares = int(pos["shares"] * TAKE_PROFIT_SELL / 100) * 100
            if sell_shares >= 100:
                take_profit_list.append({"code": code, "name": rt["name"], "shares": sell_shares, "price": now, "pnl": pnl})
                print(f"   止盈 {code} {rt['name']} 卖{sell_shares}股 赚{pnl*100:.1f}% -> 卖一半")

    if not stop_loss_list and not take_profit_list:
        print("  (无触发)")

    # ========== 第二步: 因子卖出信号 ==========
    print(f"\n{'─'*70}")
    print("  第二步: 因子卖出信号")
    print(f"{'─'*70}")

    factor_sell_list = []
    for code, pos in list(account["positions"].items()):
        sell_score, signals = check_sell_signals(code, df, last_date)
        rt = get_realtime(code)
        name = rt["name"] if rt else code
        if sell_score > 0.5:
            sell_shares = int(pos["shares"] * 0.5 / 100) * 100
            if sell_shares >= 100:
                factor_sell_list.append({"code": code, "name": name, "shares": sell_shares, "score": sell_score, "signals": signals})
                print(f"  !! {code} {name} 卖{sell_shares}股 (score={sell_score:.2f})")
                print(f"     触发: {', '.join(signals)}")

    if not factor_sell_list:
        print("  (无触发)")

    # ========== 第三步: 做T信号 ==========
    print(f"\n{'─'*70}")
    print("  第三步: 做T信号 (明天操作)")
    print(f"{'─'*70}")

    t_list = []
    for code, pos in list(account["positions"].items()):
        if pos["shares"] < 200:
            continue
        t_score, direction, signals = check_t_signals(code, df, last_date)
        rt = get_realtime(code)
        name = rt["name"] if rt else code
        if t_score > 0.5 and direction:
            t_list.append({"code": code, "name": name, "shares": pos["shares"], "direction": direction, "score": t_score, "signals": signals})
            action = "高抛100股" if direction == "sell" else "低吸100股"
            print(f"  >> {code} {name} {action} (score={t_score:.2f})")
            print(f"     触发: {', '.join(signals)}")

    if not t_list:
        print("  (无触发)")

    # ========== 第四步: 调仓建议 ==========
    print(f"\n{'─'*70}")
    print("  第四步: 调仓建议 (换股)")
    print(f"{'─'*70}")

    if rule["position"] == 0:
        print("  !! 市场高波动 -> 建议全部清仓")
    else:
        # 计算Top10
        latest = df[df["trade_date"] == last_date].copy()
        composite = pd.Series(0.0, index=latest.index)
        for name, (direction, weight) in BUY_FACTORS.items():
            if name not in latest.columns:
                continue
            z = (latest[name] - latest[name].mean()) / (latest[name].std() + 1e-10)
            if direction == "short":
                z = -z
            composite += z.fillna(0) * weight
        latest["score"] = composite.values
        ranked = latest.dropna(subset=["score"]).sort_values("score", ascending=False)

        target = []
        for _, row in ranked.head(50).iterrows():
            if len(target) >= 10:
                break
            code = str(row["ts_code"]).split(".")[0]
            rt = get_realtime(code)
            if not rt or rt["price"] <= 0 or rt["price"] < 2:
                continue
            if "ST" in rt["name"].upper():
                continue
            target.append({"code": code, "name": rt["name"], "price": rt["price"], "score": round(float(row["score"]), 4)})

        current_codes = set(account["positions"].keys())
        target_codes = set(s["code"] for s in target)

        sell_codes = current_codes - target_codes
        buy_codes = target_codes - current_codes

        if sell_codes:
            print("  卖出 (不在Top10):")
            for code in sell_codes:
                pos = account["positions"][code]
                rt = get_realtime(code)
                name = rt["name"] if rt else code
                print(f"    - {code} {name} {pos['shares']}股")

        if buy_codes:
            print("  买入 (新进Top10):")
            for s in target:
                if s["code"] in buy_codes:
                    print(f"    + {s['code']} {s['name']} @ {s['price']} (score={s['score']})")

        if not sell_codes and not buy_codes:
            print("  (持仓不变)")

    # ========== 汇总 ==========
    print(f"\n{'='*70}")
    print("  明日操作清单 (按顺序执行)")
    print(f"{'='*70}")

    step = 1
    for item in stop_loss_list:
        print(f"  {step}. 【止损】{item['code']} {item['name']} 全部卖出 {item['shares']}股 @ {item['price']}")
        step += 1
    for item in take_profit_list:
        print(f"  {step}. 【止盈】{item['code']} {item['name']} 卖出 {item['shares']}股 @ {item['price']}")
        step += 1
    for item in factor_sell_list:
        print(f"  {step}. 【因子卖出】{item['code']} {item['name']} 卖出 {item['shares']}股")
        step += 1
    for item in t_list:
        action = "高抛" if item["direction"] == "sell" else "低吸"
        print(f"  {step}. 【做T-{action}】{item['code']} {item['name']} 100股")
        step += 1

    if step == 1:
        print("  (今日无操作)")

    # 账户状态
    total_value = sum(
        p["shares"] * (get_realtime(c)["price"] if get_realtime(c) else p["avg_price"])
        for c, p in account["positions"].items()
    )
    print(f"\n  账户: 现金 {account['cash']:,.0f}  |  市值 {total_value:,.0f}  |  总资产 {account['cash'] + total_value:,.0f}")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true", help="连接同花顺自动执行")
    args = parser.parse_args()
    generate_plan()
