"""
paper_execute.py — 信号驱动的模拟盘自动交易
====================================================
对接 generate_signal.py 的输出 + 本地 paper_account.json
不需要同花顺, 不需要easytrader, 纯本地模拟

用法:
  python paper_execute.py              # 查看信号 vs 持仓
  python paper_execute.py --execute    # 自动调仓
"""
import sys, json, argparse, urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from copy import deepcopy
sys.path.insert(0, r"d:\claude\yinziwajue")
from config import vol_adjusted_size
from dual_session import should_execute_session, get_session_position_ratio, load_trade_state, mark_executed, save_trade_state

sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")
SIGNAL_FILE = PROJECT_ROOT / "reports" / "latest_signal.json"
ACCOUNT_FILE = PROJECT_ROOT / "paper_account.json"
TRADE_LOG = PROJECT_ROOT / "reports" / "paper_trades.jsonl"

from config import STOP_LOSS, TAKE_PROFIT, TAKE_PROFIT_SELL as TAKE_PROFIT_SELL_RATIO
MAX_POSITIONS = 5


def load_signal():
    if not SIGNAL_FILE.exists():
        return None
    with open(SIGNAL_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_account():
    if ACCOUNT_FILE.exists():
        with open(ACCOUNT_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"cash": 170000, "positions": {}, "trades": [], "updated": ""}


def save_account(acct):
    import shutil
    acct["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(ACCOUNT_FILE, 'w', encoding='utf-8') as f:
        json.dump(acct, f, ensure_ascii=False, indent=2)
    # 自动备份
    backup_dir = ACCOUNT_FILE.parent / "backups"
    backup_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy(ACCOUNT_FILE, backup_dir / f"paper_account_{ts}.json")
    # 只保留最近 30 个备份
    backups = sorted(backup_dir.glob("paper_account_*.json"))
    for old in backups[:-30]:
        old.unlink()


def fetch_realtime_prices(codes):
    """从腾讯API获取实时价格 (复用 stop_loss_monitor 逻辑)"""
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
        print(f"  [WARN] 实时价格获取失败: {e}")
    return prices, names


def check_signal_ttl(signal, max_age_hours=4):
    """检查信号是否过期 (默认4小时TTL)"""
    generated_at = signal.get("generated_at", "")
    if not generated_at:
        return False, "信号缺少 generated_at 字段"
    try:
        sig_time = datetime.strptime(generated_at, "%Y-%m-%d %H:%M:%S")
        age = datetime.now() - sig_time
        if age > timedelta(hours=max_age_hours):
            return False, f"信号已过期: 生成于 {generated_at}，已过 {age}"
        return True, f"信号有效: 生成于 {generated_at}，年龄 {age}"
    except ValueError:
        return False, f"信号时间格式错误: {generated_at}"


def check_date_consistency(signal):
    """检查信号日期与执行日期是否一致"""
    sig_date = signal.get("date", "")
    today = datetime.now().strftime("%Y-%m-%d")
    if sig_date != today:
        return False, f"信号日期 {sig_date} != 执行日期 {today}，可能使用过期数据"
    return True, f"信号日期一致: {sig_date}"


def get_price(code, signal, realtime_prices=None):
    """获取价格: 优先实时价, 回退到信号close"""
    if realtime_prices and code in realtime_prices:
        return realtime_prices[code]
    for s in signal.get("top_stocks", []):
        if s.get("code") == code:
            return float(s.get("close", 0))
    return 0


def run_check(acct, signal, position_ratio=None, realtime_prices=None):
    """检查持仓 vs 信号"""
    positions = acct.get("positions", {})
    regime = signal.get("regime_cn", "?")
    pos_ratio = signal.get("position_ratio", 0)
    top_codes = {s["code"] for s in signal.get("top_stocks", [])[:MAX_POSITIONS]}

    print(f"\n{'='*60}")
    print(f"  持仓检查  |  信号日期: {signal.get('date')}  |  状态: {regime}")
    print(f"  建议仓位: {pos_ratio:.0%}  |  可用资金: {acct.get('cash', 0):,.0f}")
    print(f"{'='*60}")

    if not positions:
        print("  当前空仓")
    else:
        print(f"\n  {'代码':<10}{'名称':<10}{'股数':<8}{'成本':<10}{'现价':<10}{'盈亏':<12}{'操作'}")
        print(f"  {'-'*70}")
        for code, pos in positions.items():
            qty = pos.get("qty", 0)
            if qty <= 0:
                continue
            cost = pos.get("cost_price", 0)
            price = get_price(code, signal, realtime_prices)
            if price == 0:
                price = cost  # fallback
            pnl = (price - cost) * qty
            pnl_pct = (price - cost) / cost if cost > 0 else 0

            action = "HOLD"
            if code not in top_codes:
                action = "SELL (不在信号中)"
            elif pnl_pct <= STOP_LOSS:
                action = f"STOP LOSS ({pnl_pct:.1%})"
            elif pnl_pct >= TAKE_PROFIT:
                action = f"TAKE PROFIT ({pnl_pct:.1%})"

            name = pos.get("name", code)
            print(f"  {code:<10}{name:<10}{qty:<8}{cost:<10.2f}{price:<10.2f}{pnl:>+12.2f}  {action}")

    # 新信号中的股票
    print(f"\n  信号 Top{min(MAX_POSITIONS, len(signal.get('top_stocks', [])))}:")
    for s in signal.get("top_stocks", [])[:MAX_POSITIONS]:
        code = s["code"]
        held = positions.get(code, {})
        held_qty = held.get("qty", 0)
        status = f"已持 {held_qty}股" if held_qty > 0 else "NEW"
        print(f"    {code} {s.get('name', code):<10} {s.get('close',0):.2f}元  [{status}]")


def run_execute(acct, signal, position_ratio=None, realtime_prices=None):
    """执行自动调仓"""
    positions = deepcopy(acct.get("positions", {}))
    cash = acct.get("cash", 0)
    regime = signal.get("regime_cn", "?")
    pos_ratio = position_ratio if position_ratio is not None else signal.get("position_ratio", 0)

    print(f"\n{'='*60}")
    print(f"  自动调仓  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"  状态: {regime}  |  仓位: {pos_ratio:.0%}  |  可用: {cash:,.0f}")
    print(f"{'='*60}")

    trades = []

    # === 卖出检查 ===
    top_codes = {s["code"] for s in signal.get("top_stocks", [])[:MAX_POSITIONS]}
    to_sell = []

    for code, pos in list(positions.items()):
        qty = pos.get("qty", 0)
        if qty <= 0:
            continue
        cost = pos.get("cost_price", 0)
        price = get_price(code, signal, realtime_prices)
        if price == 0:
            price = cost
        pnl_pct = (price - cost) / cost if cost > 0 else 0

        reason = None
        sell_qty = qty

        if code not in top_codes:
            reason = "不在信号中"
        elif pnl_pct <= STOP_LOSS:
            reason = f"止损 {pnl_pct:.1%}"
        elif pnl_pct >= TAKE_PROFIT:
            reason = f"止盈 {pnl_pct:.1%}"
            sell_qty = int(qty * TAKE_PROFIT_SELL_RATIO / 100) * 100
            sell_qty = max(sell_qty, 100)

        if reason:
            to_sell.append((code, sell_qty, price, reason))

    for code, qty, price, reason in to_sell:
        pos = positions[code]
        name = pos.get("name", code)
        proceeds = qty * price
        cash += proceeds
        pos["qty"] -= qty
        if pos["qty"] <= 0:
            del positions[code]
        trade = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "action": "SELL", "code": code, "name": name,
            "qty": qty, "price": price, "proceeds": proceeds,
            "reason": reason,
        }
        trades.append(trade)
        print(f"  SELL {code} {name} {qty}股 @ {price:.2f} = {proceeds:,.0f}  ({reason})")

    # === 买入检查 ===
    held_count = len([p for p in positions.values() if p.get("qty", 0) > 0])
    to_buy_count = MAX_POSITIONS - held_count

    if pos_ratio == 0:
        print("  [SKIP] 建议空仓, 不买入")
    elif to_buy_count <= 0:
        print(f"  [SKIP] 已满仓 ({held_count}/{MAX_POSITIONS})")
    else:
        base_budget = cash * pos_ratio / to_buy_count
        bought = 0

        for s in signal.get("top_stocks", []):
            if bought >= to_buy_count:
                break
            code = s["code"]
            # 波动率调整仓位
            stock_vol = s.get("volatility_20", 0.03)
            vol_ratio = vol_adjusted_size(1.0, stock_vol)
            budget = base_budget * vol_ratio
            if code in positions and positions[code].get("qty", 0) > 0:
                continue

            price = s.get("close", 0)
            if price <= 0:
                continue
            shares = int(budget / price / 100) * 100
            if shares < 100:
                continue
            cost = shares * price
            if cost > cash:
                continue

            cash -= cost
            positions[code] = {
                "qty": shares, "cost_price": price,
                "name": s.get("name", code),
                "buy_date": datetime.now().strftime("%Y-%m-%d"),
            }
            bought += 1
            trade = {
                "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "action": "BUY", "code": code, "name": s.get("name", code),
                "qty": shares, "price": price, "cost": cost,
            }
            trades.append(trade)
            print(f"  BUY  {code} {s.get('name', code)} {shares}股 @ {price:.2f} = {cost:,.0f}")

    # 保存
    acct["cash"] = cash
    acct["positions"] = positions
    acct["trades"] = acct.get("trades", []) + trades
    save_account(acct)

    # 写交易日志
    TRADE_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(TRADE_LOG, 'a', encoding='utf-8') as f:
        for t in trades:
            f.write(json.dumps(t, ensure_ascii=False) + '\n')

    print(f"\n  卖出: {len([t for t in trades if t['action']=='SELL'])} 笔")
    print(f"  买入: {len([t for t in trades if t['action']=='BUY'])} 笔")
    print(f"  剩余现金: {cash:,.0f}")
    print(f"  持仓数: {len([p for p in positions.values() if p.get('qty',0) > 0])}")
    print(f"{'='*60}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true", help="执行调仓")
    parser.add_argument("--session", choices=["morning", "midday", "afternoon"], default="afternoon",
                        help="morning=早上执行(9:30), afternoon=收盘执行(14:50)")
    args = parser.parse_args()

    signal = load_signal()
    if not signal:
        print("[ERROR] 无信号文件")
        return

    # === 信号有效性检查 ===
    ttl_ok, ttl_msg = check_signal_ttl(signal, max_age_hours=4)
    print(f"  [TTL] {ttl_msg}")
    if not ttl_ok:
        print(f"  [ERROR] {ttl_msg}")
        if args.execute:
            print("  [ABORT] 拒绝使用过期信号执行交易")
            return

    date_ok, date_msg = check_date_consistency(signal)
    print(f"  [DATE] {date_msg}")
    if not date_ok and args.execute:
        print(f"  [WARN] {date_msg} — 建议先运行 generate_signal 更新信号")

    acct = load_account()

    # === 获取实时价格 ===
    all_codes = set()
    for code in acct.get("positions", {}).keys():
        all_codes.add(code)
    for s in signal.get("top_stocks", []):
        all_codes.add(s.get("code", ""))
    all_codes.discard("")
    realtime_prices, _ = fetch_realtime_prices(list(all_codes))
    if realtime_prices:
        print(f"  [PRICE] 获取到 {len(realtime_prices)} 只股票实时价格")
    else:
        print(f"  [WARN] 实时价格获取失败，回退到信号收盘价")

    # 双时段逻辑：检查是否应该执行
    state = load_trade_state(PROJECT_ROOT / 'reports' / 'trade_state.json')
    regime = signal.get("regime", "sideways")

    if args.execute:
        # 检查是否应该执行
        if not should_execute_session(args.session, regime, state.get("morning_executed", False)):
            print(f"[SKIP] session={args.session}, regime={regime}, 早上已执行={state.get('morning_executed', False)}")
            print(f"  今日不在此时段执行交易")
            return

        # 使用regime对应的仓位系数
        pos_ratio = get_session_position_ratio(regime)
        print(f"[EXEC] session={args.session}, regime={regime}, 仓位={pos_ratio:.0%}")

        run_execute(acct, signal, position_ratio=pos_ratio, realtime_prices=realtime_prices)

        # 标记已执行
        state = mark_executed(state, args.session)
        state["regime"] = regime
        save_trade_state(state, PROJECT_ROOT / "reports" / "trade_state.json")
    else:
        run_check(acct, signal, realtime_prices=realtime_prices)
        print(f"\n  session={args.session}, regime={regime}")
        print(f"  早上已执行: {state.get('morning_executed', False)}")
        print(f"  加 --execute 执行调仓")


if __name__ == '__main__':
    main()


