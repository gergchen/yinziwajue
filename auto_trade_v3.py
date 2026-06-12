#!/usr/bin/env python3
"""
auto_trade_v3.py - 全自动模拟盘（含止盈止损+做T）
============================================================
卖出规则:
  1. 止损: 跌破成本价-5% → 清仓
  2. 止盈: 涨超成本价+15% → 减半仓
  3. 信号淘汰: 不在Top10 → 清仓
  4. 市场转熊/高波动 → 全部清仓

做T规则 (A股T+1):
  1. 持仓>100股才能做T
  2. 盘中跌>2% → 买100股 (低吸)
  3. 盘中涨>2% → 卖100股 (高抛)
  4. 每天最多做T 1次/股

用法:
  python auto_trade_v3.py --mode local       # 自动调仓+止盈止损
  python auto_trade_v3.py --mode t           # 做T
  python auto_trade_v3.py --mode check       # 检查持仓状态
============================================================
"""
import os, sys, json, argparse, time
from datetime import datetime
from pathlib import Path
import pandas as pd, numpy as np, requests

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

ASTOCK_API = "http://localhost:8005"

import open_check
from config import (
    STOP_LOSS, TAKE_PROFIT, TAKE_PROFIT_SELL,
    T_THRESHOLD, T_SHARES,
    BUY_FACTORS, SELL_FACTORS, T_FACTORS,
    REGIME_RULES, PARQUET_FILE,
)

# ============================================================
#  工具函数
# ============================================================

def get_realtime(code):
    try:
        r = requests.post(f"{ASTOCK_API}/api/stock/realtime", json={"symbol": code}, timeout=10)
        d = r.json()
        return {"price": float(d.get("最新价", 0)), "name": d.get("名称", ""), "change": float(d.get("涨跌幅", 0))}
    except:
        return None

def load_account():
    f = PROJECT_ROOT / "paper_account.json"
    if f.exists():
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    return {"cash": 170000, "positions": {}, "trades": [], "updated": ""}

def save_account(account):
    account["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(PROJECT_ROOT / "paper_account.json", "w", encoding="utf-8") as f:
        json.dump(account, f, ensure_ascii=False, indent=2)

def record_trade(account, action, code, name, price, shares):
    account["trades"].append({
        "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "action": action, "code": code, "name": name,
        "price": price, "shares": shares,
    })

# ============================================================
#  模式1: 检查持仓状态
# ============================================================

def mode_check(account):
    print(f"\n{'='*60}")
    print(f"  持仓检查  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")

    total_value = 0
    alerts = []

    print(f"\n  {'Code':<10} {'Name':<10} {'Shares':<8} {'Cost':<10} {'Now':<10} {'P&L%':<10} {'Status'}")
    print(f"  {'-'*70}")

    for code, pos in list(account["positions"].items()):
        rt = get_realtime(code)
        if not rt or rt["price"] <= 0:
            continue

        cost = pos["avg_price"]
        now = rt["price"]
        pnl = (now - cost) / cost * 100
        value = pos["shares"] * now
        total_value += value

        # 判断状态
        status = "OK"
        if pnl <= STOP_LOSS * 100:
            status = "STOP_LOSS"
            alerts.append(f"止损: {code} {rt['name']} {pnl:+.1f}%")
        elif pnl >= TAKE_PROFIT * 100:
            status = "TAKE_PROFIT"
            alerts.append(f"止盈: {code} {rt['name']} {pnl:+.1f}%")
        elif abs(pnl) >= T_THRESHOLD * 100:
            status = "T_OPPORTUNITY"

        print(f"  {code:<10} {rt['name']:<10} {pos['shares']:<8} {cost:<10.2f} {now:<10.2f} {pnl:<+10.1f} {status}")

    total = account["cash"] + total_value
    print(f"\n  Cash: {account['cash']:,.0f}  |  Market: {total_value:,.0f}  |  Total: {total:,.0f}")

    if alerts:
        print(f"\n  ALERTS:")
        for a in alerts:
            print(f"    {a}")

    return alerts

# ============================================================
#  模式2: 止盈止损 + 调仓
# ============================================================

def mode_local(account):
    print(f"\n{'='*60}")
    print(f"  自动调仓 + 止盈止损  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")

    # 检查止盈止损
    print("\n[1/3] Checking stop-loss / take-profit ...")
    for code, pos in list(account["positions"].items()):
        rt = get_realtime(code)
        if not rt or rt["price"] <= 0:
            continue

        cost = pos["avg_price"]
        now = rt["price"]
        pnl = (now - cost) / cost

        if pnl <= STOP_LOSS:
            # 止损: 全部卖出
            amount = now * pos["shares"]
            sell_cost = amount * 0.00125 + 5
            account["cash"] += amount - sell_cost
            record_trade(account, "STOP_LOSS", code, rt["name"], now, pos["shares"])
            print(f"  STOP_LOSS {code} {rt['name']}: {pnl*100:+.1f}% -> SELL {pos['shares']}股")
            del account["positions"][code]

        elif pnl >= TAKE_PROFIT:
            # 止盈: 卖出一半
            sell_shares = int(pos["shares"] * TAKE_PROFIT_SELL / 100) * 100
            if sell_shares >= 100:
                amount = now * sell_shares
                sell_cost = amount * 0.00125 + 5
                account["cash"] += amount - sell_cost
                pos["shares"] -= sell_shares
                pos["market_value"] = pos["shares"] * now
                record_trade(account, "TAKE_PROFIT", code, rt["name"], now, sell_shares)
                print(f"  TAKE_PROFIT {code} {rt['name']}: {pnl*100:+.1f}% -> SELL {sell_shares}股 (剩{pos['shares']}股)")

    # 生成新信号
    print("\n[2/3] Generating new signal ...")
    try:
        cache = PARQUET_FILE
        if os.path.exists(cache):
            df = pd.read_parquet(cache)
        else:
            from data.loader import load_data
            df = load_data(use_cache=True)
        df = df.replace([np.inf, -np.inf], np.nan)
        last_date = df["trade_date"].max()

        from regime.regime_detector import RegimeDetector
        df = RegimeDetector().classify(df)
        regime = df.groupby("trade_date")["regime"].last().mode()[0]
        rule = REGIME_RULES.get(regime, REGIME_RULES["sideways"])

        if rule["position"] == 0:
            print(f"  Regime: {rule['cn']} -> CLEAR ALL")
            for code, pos in list(account["positions"].items()):
                rt = get_realtime(code)
                if rt and rt["price"] > 0:
                    amount = rt["price"] * pos["shares"]
                    account["cash"] += amount - amount * 0.00125 - 5
                    record_trade(account, "REGIME_CLEAR", code, rt["name"], rt["price"], pos["shares"])
            account["positions"] = {}
            save_account(account)
            return

        # Compute composite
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

        # Top 10 with realtime prices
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

        print(f"  Regime: {rule['cn']}, Position: {rule['position']*100:.0f}%")
        print(f"  Target: {[s['code'] for s in target]}")

        # Rebalance
        print("\n[3/3] Rebalancing ...")
        current_codes = set(account["positions"].keys())
        target_codes = set(s["code"] for s in target)

        # Sell
        for code in current_codes - target_codes:
            pos = account["positions"][code]
            rt = get_realtime(code)
            if rt and rt["price"] > 0:
                amount = rt["price"] * pos["shares"]
                account["cash"] += amount - amount * 0.00125 - 5
                record_trade(account, "SELL", code, rt["name"], rt["price"], pos["shares"])
                print(f"  SELL {code} {rt['name']}")
            del account["positions"][code]

        # Buy
        balance = account["cash"] + sum(p["shares"] * p["avg_price"] for p in account["positions"].values())
        target_value = balance * rule["position"]
        current_value = sum(p["shares"] * get_realtime(c)["price"] for c, p in account["positions"].items() if get_realtime(c))
        to_invest = target_value - current_value

        if to_invest > 0 and target:
            per_stock = to_invest / (len(target) - len(account["positions"]))
            for s in target:
                if s["code"] in account["positions"]:
                    continue
                shares = int(per_stock / s["price"] / 100) * 100
                if shares <= 0:
                    continue
                amount = s["price"] * shares
                cost = amount * 0.00025 + 5
                if cost > account["cash"]:
                    continue
                account["cash"] -= amount + cost
                account["positions"][s["code"]] = {"shares": shares, "avg_price": s["price"], "market_value": amount, "name": s["name"]}
                record_trade(account, "BUY", s["code"], s["name"], s["price"], shares)
                print(f"  BUY {s['code']} {s['name']} {shares}股 @ {s['price']}")

        save_account(account)

    except Exception as e:
        print(f"  Error: {e}")

# ============================================================
#  模式3: 做T
# ============================================================

def mode_t(account):
    print(f"\n{'='*60}")
    print(f"  做T (T+1)  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")

    today = datetime.now().strftime("%Y-%m-%d")
    t_done_today = sum(1 for t in account["trades"] if t["time"].startswith(today) and t["action"].startswith("T_"))

    print(f"\n  今日已做T: {t_done_today}次")

    for code, pos in list(account["positions"].items()):
        rt = get_realtime(code)
        if not rt or rt["price"] <= 0:
            continue

        cost = pos["avg_price"]
        now = rt["price"]
        pnl = (now - cost) / cost
        change = rt["change"] / 100  # 今日涨跌幅

        # 检查今天是否已经对该股做过T
        t_today = sum(1 for t in account["trades"]
                      if t["time"].startswith(today) and t["code"] == code and t["action"].startswith("T_"))

        if t_today > 0:
            print(f"  {code} {rt['name']}: 今日已做T，跳过")
            continue

        if pos["shares"] < 200:
            print(f"  {code} {rt['name']}: 持仓不足200股，无法做T")
            continue

        # 低吸: 今日跌>2%
        if change <= -T_THRESHOLD:
            buy_shares = T_SHARES
            amount = now * buy_shares
            cost_total = amount * 0.00025 + 5
            if account["cash"] >= amount + cost_total:
                account["cash"] -= amount + cost_total
                pos["shares"] += buy_shares
                pos["avg_price"] = (pos["shares"] * pos["avg_price"] + amount) / (pos["shares"])
                record_trade(account, "T_BUY", code, rt["name"], now, buy_shares)
                print(f"  T_BUY {code} {rt['name']}: 跌{change*100:+.1f}% -> 买{buy_shares}股 @ {now}")

        # 高抛: 今日涨>2%
        elif change >= T_THRESHOLD:
            sell_shares = T_SHARES
            amount = now * sell_shares
            sell_cost = amount * 0.00125 + 5
            account["cash"] += amount - sell_cost
            pos["shares"] -= sell_shares
            record_trade(account, "T_SELL", code, rt["name"], now, sell_shares)
            print(f"  T_SELL {code} {rt['name']}: 涨{change*100:+.1f}% -> 卖{sell_shares}股 @ {now}")

        else:
            print(f"  {code} {rt['name']}: 涨跌{change*100:+.1f}%，未触发做T条件")

    save_account(account)

# ============================================================
#  主入口
# ============================================================

def check_sell_signals(code, df, last_date):
    """
    检查个股的卖出信号因子
    
    返回:
      - sell_score: 卖出信号强度 (0-1, 越大越应该卖出)
      - signals: 触发的信号列表
    """
    try:
        # 获取该股票最近的数据
        stock_data = df[(df['ts_code'].str.startswith(code)) & (df['trade_date'] == last_date)]
        if stock_data.empty:
            return 0, []
        
        stock_data = stock_data.iloc[0]
        signals = []
        sell_score = 0
        
        # 检查每个卖出因子
        for factor_name, threshold in SELL_FACTORS.items():
            if factor_name in stock_data.index:
                value = stock_data[factor_name]
                if pd.notna(value) and value > threshold:
                    signals.append(f"{factor_name}={value:.3f}>{threshold}")
                    sell_score += 1

        # 归一化到0-1
        sell_score = min(sell_score / len(SELL_FACTORS), 1.0)
        return sell_score, signals
    except Exception as e:
        return 0, []


def check_t_signals(code, df, last_date):
    """
    检查个股的做T信号因子
    
    返回:
      - t_score: 做T信号强度 (0-1, 越大越应该做T)
      - direction: 建议方向 ('buy' 或 'sell')
      - signals: 触发的信号列表
    """
    try:
        # 获取该股票最近的数据
        stock_data = df[(df['ts_code'].str.startswith(code)) & (df['trade_date'] == last_date)]
        if stock_data.empty:
            return 0, None, []
        
        stock_data = stock_data.iloc[0]
        signals = []
        t_score = 0
        
        # 检查每个做T因子
        for factor_name, threshold in T_FACTORS.items():
            if factor_name in stock_data.index:
                value = stock_data[factor_name]
                if pd.notna(value) and value > threshold:
                    signals.append(f"{factor_name}={value:.3f}>{threshold}")
                    t_score += 1

        # 判断方向 (基于close_position_extreme)
        direction = None
        if 'close_position_extreme' in stock_data.index:
            cpe = stock_data['close_position_extreme']
            if pd.notna(cpe):
                if cpe > 0.2:  # 收在高位，可能低开
                    direction = 'sell'
                elif cpe < -0.2:  # 收在低位，可能高开
                    direction = 'buy'

        # 归一化到0-1
        t_score = min(t_score / len(T_FACTORS), 1.0)
        return t_score, direction, signals
    except Exception as e:
        return 0, None, []


# ============================================================
#  更新 mode_check 以显示因子信号
# ============================================================

def mode_check_with_factors(account):
    """带因子信号的持仓检查"""
    print(f"\n{'='*60}")
    print(f"  持仓检查 (含因子信号)  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")

    # 加载因子数据
    cache = PARQUET_FILE
    df = None
    last_date = None
    if os.path.exists(cache):
        df = pd.read_parquet(cache)
        df = df.replace([np.inf, -np.inf], np.nan)
        last_date = df["trade_date"].max()

    total_value = 0
    alerts = []

    print(f"\n  {'Code':<10} {'Name':<10} {'Shares':<8} {'Cost':<10} {'Now':<10} {'P&L%':<10} {'SellSig':<10} {'TSig':<10} {'Status'}")
    print(f"  {'-'*90}")

    for code, pos in list(account["positions"].items()):
        rt = get_realtime(code)
        if not rt or rt["price"] <= 0:
            continue

        cost = pos["avg_price"]
        now = rt["price"]
        pnl = (now - cost) / cost * 100
        value = pos["shares"] * now
        total_value += value

        # 检查因子信号
        sell_score = 0
        sell_signals = []
        t_score = 0
        t_direction = None
        t_signals = []
        
        if df is not None and last_date is not None:
            sell_score, sell_signals = check_sell_signals(code, df, last_date)
            t_score, t_direction, t_signals = check_t_signals(code, df, last_date)

        # 判断状态
        status = "OK"
        if pnl <= STOP_LOSS * 100:
            status = "STOP_LOSS"
            alerts.append(f"止损: {code} {rt['name']} {pnl:+.1f}%")
        elif pnl >= TAKE_PROFIT * 100:
            status = "TAKE_PROFIT"
            alerts.append(f"止盈: {code} {rt['name']} {pnl:+.1f}%")
        elif sell_score > 0.5:
            status = "SELL_SIGNAL"
            alerts.append(f"卖出信号: {code} {rt['name']} score={sell_score:.2f}")
        elif t_score > 0.5:
            status = f"T_{t_direction.upper()}"
            alerts.append(f"做T信号: {code} {rt['name']} {t_direction} score={t_score:.2f}")

        print(f"  {code:<10} {rt['name']:<10} {pos['shares']:<8} {cost:<10.2f} {now:<10.2f} {pnl:<+10.1f} {sell_score:<10.2f} {t_score:<10.2f} {status}")

    total = account["cash"] + total_value
    print(f"\n  Cash: {account['cash']:,.0f}  |  Market: {total_value:,.0f}  |  Total: {total:,.0f}")

    if alerts:
        print(f"\n  ALERTS:")
        for a in alerts:
            print(f"    {a}")

    return alerts


# ============================================================
#  更新 mode_local 以使用因子信号
# ============================================================

def mode_local_with_factors(account):
    """带因子信号的自动调仓"""
    print(f"\n{'='*60}")
    print(f"  自动调仓 + 因子信号  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")

    # 加载因子数据
    cache = PARQUET_FILE
    df = None
    last_date = None
    if os.path.exists(cache):
        df = pd.read_parquet(cache)
        df = df.replace([np.inf, -np.inf], np.nan)
        last_date = df["trade_date"].max()

    # 检查止盈止损和因子信号
    print("\n[1/3] Checking stop-loss / take-profit / factor signals ...")
    for code, pos in list(account["positions"].items()):
        rt = get_realtime(code)
        if not rt or rt["price"] <= 0:
            continue

        cost = pos["avg_price"]
        now = rt["price"]
        pnl = (now - cost) / cost

        # 检查因子信号
        sell_score = 0
        sell_signals = []
        if df is not None and last_date is not None:
            sell_score, sell_signals = check_sell_signals(code, df, last_date)

        if pnl <= STOP_LOSS:
            # 止损: 全部卖出
            amount = now * pos["shares"]
            sell_cost = amount * 0.00125 + 5
            account["cash"] += amount - sell_cost
            record_trade(account, "STOP_LOSS", code, rt["name"], now, pos["shares"])
            print(f"  STOP_LOSS {code} {rt['name']}: {pnl*100:+.1f}% -> SELL {pos['shares']}股")
            del account["positions"][code]

        elif pnl >= TAKE_PROFIT:
            # 止盈: 卖出一半
            sell_shares = int(pos["shares"] * TAKE_PROFIT_SELL / 100) * 100
            if sell_shares >= 100:
                amount = now * sell_shares
                sell_cost = amount * 0.00125 + 5
                account["cash"] += amount - sell_cost
                pos["shares"] -= sell_shares
                pos["market_value"] = pos["shares"] * now
                record_trade(account, "TAKE_PROFIT", code, rt["name"], now, sell_shares)
                print(f"  TAKE_PROFIT {code} {rt['name']}: {pnl*100:+.1f}% -> SELL {sell_shares}股 (剩{pos['shares']}股)")

        elif sell_score > 0.5:
            # 因子信号卖出: 卖出一半
            sell_shares = int(pos["shares"] * 0.5 / 100) * 100
            if sell_shares >= 100:
                amount = now * sell_shares
                sell_cost = amount * 0.00125 + 5
                account["cash"] += amount - sell_cost
                pos["shares"] -= sell_shares
                pos["market_value"] = pos["shares"] * now
                record_trade(account, "FACTOR_SELL", code, rt["name"], now, sell_shares)
                print(f"  FACTOR_SELL {code} {rt['name']}: sell_score={sell_score:.2f} -> SELL {sell_shares}股 (剩{pos['shares']}股)")


    save_account(account)

    # [2/3] 生成新信号
    print("\n[2/3] Generating new signal ...")
    try:
        if df is None:
            from data.loader import load_data
            df = load_data(use_cache=True)
            df = df.replace([np.inf, -np.inf], np.nan)
            last_date = df["trade_date"].max()

        from regime.regime_detector import RegimeDetector
        df = RegimeDetector().classify(df)
        regime = df.groupby("trade_date")["regime"].last().mode()[0]
        rule = REGIME_RULES.get(regime, REGIME_RULES["sideways"])

        if rule["position"] == 0:
            regime_cn = rule['cn']
            print(f"  Regime: {regime_cn} -> CLEAR ALL")
            for code, pos in list(account["positions"].items()):
                rt = get_realtime(code)
                if rt and rt["price"] > 0:
                    amount = rt["price"] * pos["shares"]
                    account["cash"] += amount - amount * 0.00125 - 5
                    record_trade(account, "REGIME_CLEAR", code, rt["name"], rt["price"], pos["shares"])
            account["positions"] = {}
            save_account(account)
            return

        # Compute composite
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

        # 买入过滤: 只选排名前20% + 正综合分
        n_total = len(ranked)
        rank_cutoff = max(20, int(n_total * 0.2))
        ranked_filtered = ranked.iloc[:rank_cutoff]
        ranked_filtered = ranked_filtered[ranked_filtered["score"] > 0]
        if ranked_filtered.empty:
            ranked_filtered = ranked.iloc[:rank_cutoff]

        # Top N with realtime prices (不超过MAX_POSITIONS)
        target = []
        max_target = min(10, MAX_POSITIONS * 2)
        for _, row in ranked_filtered.head(50).iterrows():
            if len(target) >= max_target:
                break
            code = str(row["ts_code"]).split(".")[0]
            rt = get_realtime(code)
            if not rt or rt["price"] <= 0 or rt["price"] < 2:
                continue
            if "ST" in rt["name"].upper():
                continue
            target.append({"code": code, "name": rt["name"], "price": rt["price"], "score": round(float(row["score"]), 4)})

        regime_cn = rule['cn']
        print(f"  Regime: {regime_cn}, Position: {rule['position']*100:.0f}%")
        target_codes = [s['code'] for s in target]
        print(f"  Target: {target_codes}")

        # [3/3] Rebalancing
        print("\n[3/3] Rebalancing ...")
        current_codes = set(account["positions"].keys())
        target_codes = set(s["code"] for s in target)

        # Sell positions not in target
        for code in current_codes - target_codes:
            pos = account["positions"][code]
            rt = get_realtime(code)
            if rt and rt["price"] > 0:
                amount = rt["price"] * pos["shares"]
                account["cash"] += amount - amount * 0.00125 - 5
                record_trade(account, "SELL", code, rt["name"], rt["price"], pos["shares"])
                print(f"  SELL {code} {rt['name']}")
            del account["positions"][code]

        # Buy new positions
        balance = account["cash"] + sum(p["shares"] * p["avg_price"] for p in account["positions"].values())
        target_value = balance * rule["position"]
        current_value = sum(p["shares"] * get_realtime(c)["price"] for c, p in account["positions"].items() if get_realtime(c))
        to_invest = target_value - current_value

        if to_invest > 0 and target:
            per_stock = to_invest / max(len(target) - len(account["positions"]), 1)
            for s in target:
                if s["code"] in account["positions"]:
                    continue
                shares = int(per_stock / s["price"] / 100) * 100
                if shares <= 0:
                    continue
                amount = s["price"] * shares
                cost = amount * 0.00025 + 5
                if cost > account["cash"]:
                    continue
                account["cash"] -= amount + cost
                account["positions"][s["code"]] = {"shares": shares, "avg_price": s["price"], "market_value": amount, "name": s["name"]}
                record_trade(account, "BUY", s["code"], s["name"], s["price"], shares)
                print(f"  BUY {s['code']} {s['name']} {shares}股 @ {s['price']}")

        save_account(account)

    except Exception as e:
        print(f"  Error: {e}")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["local", "t", "check"], default="check")
    parser.add_argument("--auction", action="store_true", help="run auction signal check before mode")
    args = parser.parse_args()

    account = load_account()

    # Optionally run auction continuity check
    auction_results = []
    if args.auction:
        print(f"\n{'='*60}")
        print(f"  集合竞价延续性检查  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        print(f"{'='*60}")
        try:
            cache = PARQUET_FILE
            if os.path.exists(cache):
                df_auction = pd.read_parquet(cache).replace([np.inf, -np.inf], np.nan)
            else:
                from data.loader import load_data
                df_auction = load_data(use_cache=True).replace([np.inf, -np.inf], np.nan)
            auction_results = check_auction_signals(account, df_auction)
            for r in auction_results:
                act = r.get("action", "NONE")
                tag = r.get("tag", "?")
                score = r.get("score", 50)
                if act == "REDUCE_20pct":
                    print(f"  [SELL] {r['code']}: {tag} score={score} -> 开盘减仓20%")
                elif tag == "GOOD":
                    print(f"  [OK]   {r['code']}: {tag} score={score} -> 持有观察")
                else:
                    print(f"  [--]   {r['code']}: {tag} score={score}")
            save_account(account)
        except Exception as e:
            print(f"  [auction check error] {e}")

    if args.mode == "check":
        mode_check_with_factors(account)
    elif args.mode == "local":
        mode_local_with_factors(account)
    elif args.mode == "t":
        mode_t(account)


def check_auction_signals(account, df):
    """Use open_check.py ContinuityChecker to adjust positions at market open."""
    from open_check import ContinuityChecker
    checker = ContinuityChecker(df)
    results = []
    for code in list(account.get("positions", {}).keys()):
        r = checker.check(code)
        score = r.get("continuity_score", 50)
        tag = r.get("tag", "HOLD")
        results.append({"code": code, "score": score, "tag": tag})
        if tag == "SELL" and score < 30:
            # Reduce position by 20%
            pos = account["positions"].get(code)
            if pos:
                sell_shares = max(100, int(pos["shares"] * 0.2 / 100) * 100)
                if sell_shares > 0 and sell_shares <= pos["shares"]:
                    account["cash"] += sell_shares * pos["avg_price"]
                    pos["shares"] -= sell_shares
                    if pos["shares"] <= 0:
                        del account["positions"][code]
                    results[-1]["action"] = "REDUCE_20pct"
        elif tag == "GOOD":
            results[-1]["action"] = "HOLD_OR_ADD"
    return results


if __name__ == "__main__":
    main()


# ============================================================
#  卖出信号检测 (基于因子)
# ============================================================

