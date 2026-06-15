"""
stop_loss_monitor.py — 盘中止损监控
====================================================
每30分钟检查一次持仓，触发止损自动执行卖出
通过 Windows 计划任务调度

用法:
    python stop_loss_monitor.py              # 检查并报告
    python stop_loss_monitor.py --execute    # 检查并执行止损
    python stop_loss_monitor.py --loop       # 持续监控模式 (30分钟轮询)
"""
import sys, json, time, argparse, urllib.request
from pathlib import Path
from datetime import datetime

sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding="utf-8")

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")
ACCOUNT_FILE = PROJECT_ROOT / "paper_account.json"
LOG_FILE = PROJECT_ROOT / "logs" / "stop_loss.log"
STOP_LOSS_PCT = -5.0  # From config.py
TAKE_PROFIT_PCT = 15.0
COOLDOWN_DAYS = 5       # 止损后冷却天数
COOLDOWN_FILE = PROJECT_ROOT / "data" / "stop_loss_cooldown.json"
SIGNAL_FILE = PROJECT_ROOT / "reports" / "latest_signal.json"
STOP_LOSS_BY_REGIME = {"bull": -5.0, "sideways": -7.0, "high_vol": -8.0, "bear": -10.0}

def get_regime_stop_loss():
    """根据当前市场状态返回对应的止损线"""
    global STOP_LOSS_PCT
    try:
        if SIGNAL_FILE.exists():
            with open(SIGNAL_FILE, encoding="utf-8") as f:
                signal = json.load(f)
            regime = signal.get("regime", "sideways")
            sl = STOP_LOSS_BY_REGIME.get(regime, STOP_LOSS_PCT)
            STOP_LOSS_PCT = sl
            log(f"  Regime: {regime}, Stop-loss: {sl}%")
            return sl
    except Exception as e:
        log(f"  Regime read failed, using default: {e}")
    return STOP_LOSS_PCT




def log(msg):
    """写日志"""
    LOG_FILE.parent.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def is_trading_hours():
    """判断是否在交易时段"""
    now = datetime.now()
    if now.weekday() >= 5:
        return False
    t = now.hour * 60 + now.minute
    return (9*60+25 <= t <= 11*60+30) or (13*60 <= t <= 15*60)


def load_cooldown():
    """加载止损冷却列表"""
    if COOLDOWN_FILE.exists():
        try:
            with open(COOLDOWN_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_cooldown(cooldown):
    """保存止损冷却列表"""
    COOLDOWN_FILE.parent.mkdir(exist_ok=True)
    with open(COOLDOWN_FILE, "w", encoding="utf-8") as f:
        json.dump(cooldown, f, ensure_ascii=False, indent=2)


def is_in_cooldown(code):
    """检查股票是否在止损冷却期内"""
    cooldown = load_cooldown()
    if code not in cooldown:
        return False
    stop_date = datetime.strptime(cooldown[code]["date"], "%Y-%m-%d")
    days_since = (datetime.now() - stop_date).days
    if days_since >= COOLDOWN_DAYS:
        return False
    return True


def add_to_cooldown(code, name, pnl_pct):
    """将止损股票加入冷却期"""
    cooldown = load_cooldown()
    cooldown[code] = {
        "name": name,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "pnl_pct": pnl_pct,
        "reason": "stop_loss",
    }
    save_cooldown(cooldown)
    log(f"  COOLDOWN: {code} {name} added to {COOLDOWN_DAYS}-day cooldown")


def fetch_realtime_prices(codes):
    """从腾讯API获取实时价格"""
    prices = {}
    names = {}
    if not codes:
        return prices, names
    try:
        tc = []
        for c in codes:
            prefix = "sh" if c.startswith(('6','5')) else "sz"
            tc.append(f"{prefix}{c}")
        url = f"http://qt.gtimg.cn/q={','.join(tc)}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read().decode("gbk")
        for line in data.strip().split(";"):
            if "~" not in line:
                continue
            parts = line.split("~")
            if len(parts) >= 40:
                code = parts[2]
                name = parts[1]
                price = float(parts[3]) if parts[3] else 0
                if code and price > 0:
                    prices[code] = price
                    names[code] = name
    except Exception as e:
        log(f"  Price fetch error: {e}")
    return prices, names


def check_stop_loss(execute=False):
    """检查所有持仓的止损/止盈"""
    if not ACCOUNT_FILE.exists():
        log("No account file")
        return []

    with open(ACCOUNT_FILE, encoding="utf-8") as f:
        acct = json.load(f)

    positions = acct.get("positions", {})
    if not positions:
        log("No positions to monitor")
        return []

    codes = list(positions.keys())
    prices, names = fetch_realtime_prices(codes)

    if not prices:
        log("  Could not fetch prices")
        return []

    # 读取当前市场状态, 动态调整止损线
    regime_sl = get_regime_stop_loss()
    log(f"=== Stop Loss Check | {len(positions)} positions | SL={regime_sl}% ===")
    triggers = []

    today = datetime.now().strftime("%Y-%m-%d")

    for code, pos in positions.items():
        cost = pos.get("cost_price", 0)
        qty = pos.get("qty", 0)
        name = names.get(code, pos.get("name", code))
        current = prices.get(code, cost)
        buy_date = pos.get("buy_date", "")

        if cost <= 0:
            continue

        # T+1 检查: 今天买的不能卖
        if buy_date == today:
            log(f"  [T+1] {code} {name}: bought today ({buy_date}), SKIP sell")
            continue

        # 冷却期检查: 止损后N天内不重新触发
        if is_in_cooldown(code):
            cd = load_cooldown().get(code, {})
            cd_date = cd.get("date", "?")
            log(f"  [COOLDOWN] {code} {name}: in cooldown since {cd_date}, {COOLDOWN_DAYS}d SKIP")
            continue

        pnl_pct = (current - cost) / cost * 100
        distance_to_stop = pnl_pct - STOP_LOSS_PCT
        distance_to_tp = TAKE_PROFIT_PCT - pnl_pct

        status = "OK"
        if pnl_pct <= STOP_LOSS_PCT:
            status = "STOP_LOSS"
            triggers.append({"code": code, "name": name, "qty": qty,
                           "cost": cost, "current": current,
                           "pnl_pct": round(pnl_pct, 2), "reason": f"止损 {pnl_pct:.2f}%"})
        elif pnl_pct >= TAKE_PROFIT_PCT:
            status = "TAKE_PROFIT"
            triggers.append({"code": code, "name": name, "qty": qty,
                           "cost": cost, "current": current,
                           "pnl_pct": round(pnl_pct, 2), "reason": f"止盈 {pnl_pct:.2f}%"})

        log(f"  {code} {name}: cost={cost:.2f} price={current:.2f} pnl={pnl_pct:+.2f}% "
            f"stop_in={distance_to_stop:.1f}% tp_in={distance_to_tp:.1f}% [{status}]")

    if triggers:
        log(f"  >>> {len(triggers)} TRIGGER(S) DETECTED <<<")
        for t in triggers:
            log(f"    {t['code']} {t['name']}: {t['reason']} (qty={t['qty']})")

        if execute:
            _execute_stop_loss(acct, triggers)
    else:
        log("  All positions safe")

    return triggers


def _execute_stop_loss(acct, triggers):
    """执行止损卖出"""
    cash = acct.get("cash", 0)
    positions = acct.get("positions", {})
    trades = acct.get("trades", [])

    for t in triggers:
        code = t["code"]
        qty = t["qty"]
        price = t["current"]
        proceeds = qty * price
        pnl = proceeds - qty * t["cost"]

        # Update account
        if code in positions:
            del positions[code]
        cash += proceeds

        trade = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "action": "SELL",
            "code": code,
            "name": t["name"],
            "qty": qty,
            "price": price,
            "proceeds": round(proceeds, 2),
            "pnl": round(pnl, 2),
            "pnl_pct": round(t["pnl_pct"], 2),
            "reason": t["reason"],
        }
        trades.append(trade)
        log(f"  EXECUTED: SELL {code} {t['name']} qty={qty} price={price:.2f} pnl={pnl:+,.0f}")

    # Save account
    import shutil
    acct["cash"] = round(cash, 2)
    acct["positions"] = positions
    acct["trades"] = trades
    acct["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with open(ACCOUNT_FILE, "w", encoding="utf-8") as f:
        json.dump(acct, f, ensure_ascii=False, indent=2)
    # 自动备份
    backup_dir = ACCOUNT_FILE.parent / "backups"
    backup_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy(ACCOUNT_FILE, backup_dir / f"paper_account_{ts}.json")
    backups = sorted(backup_dir.glob("paper_account_*.json"))
    for old in backups[:-30]:
        old.unlink()
    log(f"  Account saved. Cash: {cash:,.0f}")


def run_loop(interval_minutes=30):
    """持续监控模式"""
    log(f"Starting stop-loss monitor (interval={interval_minutes}min)")
    while True:
        if is_trading_hours():
            check_stop_loss(execute=True)
        else:
            log("Not trading hours, sleeping...")
        time.sleep(interval_minutes * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="盘中止损监控")
    parser.add_argument("--execute", action="store_true", help="自动执行止损卖出")
    parser.add_argument("--loop", action="store_true", help="持续监控模式")
    parser.add_argument("--interval", type=int, default=30, help="轮询间隔(分钟)")
    args = parser.parse_args()

    if args.loop:
        run_loop(args.interval)
    else:
        triggers = check_stop_loss(execute=args.execute)
        if not triggers:
            print("All positions safe")
        sys.exit(0 if not triggers else 1)


