#!/usr/bin/env python3
"""
auto_trade_execute.py — 全自动信号+下单 (32-bit Python)
====================================================
用 C:\Python311-32\python.exe 运行

流程:
  1. 读取信号 (由64位Python generate_signal.py 生成)
  2. 连接同花顺
  3. 比对持仓 vs 信号
  4. 卖出不在信号中的持仓
  5. 买入信号中的新股票
  6. 记录交易日志
"""
import sys, json, time, os
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")
SIGNAL_FILE = PROJECT_ROOT / "reports" / "latest_signal.json"
TRADE_LOG = PROJECT_ROOT / "reports" / "ths_trade_log.jsonl"
ACCOUNT_FILE = PROJECT_ROOT / "paper_account.json"

THS_PATH = r"D:\同花顺软件\同花顺\同花顺\xiadan.exe"

# 风控参数
STOP_LOSS = -0.05      # 止损 -5%
TAKE_PROFIT = 0.15     # 止盈 +15%
MAX_POSITIONS = 5       # 最大持仓数
MIN_BUY_AMOUNT = 5000   # 最小买入金额


def connect_ths():
    """连接同花顺"""
    import easytrader
    print("连接同花顺 ...")
    user = easytrader.use("ths")
    user.connect(THS_PATH)
    print("[OK] 连接成功")
    return user


def get_account_info(user):
    """获取账户信息"""
    balance = user.balance
    positions = user.position
    cash = float(balance.get('可用金额', 0))
    total = float(balance.get('总资产', 0))
    return {
        'cash': cash,
        'total': total,
        'positions': positions,
    }


def load_signal():
    """加载最新信号"""
    if not SIGNAL_FILE.exists():
        return None
    with open(SIGNAL_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def calc_shares(price, budget):
    """计算买入股数 (整百)"""
    if price <= 0:
        return 0
    shares = int(budget / price / 100) * 100
    return max(shares, 0)


def execute_sell(user, positions):
    """卖出不在信号中的持仓"""
    signal = load_signal()
    if not signal:
        print("[WARN] 无信号文件, 跳过卖出")
        return []

    buy_codes = {s['code'] for s in signal.get('top_stocks', [])}
    sell_orders = []

    for pos in positions:
        code = str(pos.get('证券代码', '')).strip()
        qty = int(pos.get('股票余额', 0))
        price = float(pos.get('市价', 0))
        cost = float(pos.get('成本价', 0))

        if qty <= 0:
            continue

        # 不在信号中 → 卖出
        if code not in buy_codes:
            sell_orders.append((code, qty, price, 'not_in_signal'))

        # 止损
        elif cost > 0 and price > 0:
            pnl_pct = (price - cost) / cost
            if pnl_pct <= STOP_LOSS:
                sell_orders.append((code, qty, price, f'stop_loss({pnl_pct:.1%})'))
            elif pnl_pct >= TAKE_PROFIT:
                sell_half = int(qty / 2 / 100) * 100
                if sell_half >= 100:
                    sell_orders.append((code, sell_half, price, f'take_profit({pnl_pct:.1%})'))

    results = []
    for code, qty, price, reason in sell_orders:
        try:
            print(f"  卖出 {code} {qty}股 @ {price} ({reason})")
            user.sell(code, price=price, amount=qty)
            results.append({
                'action': 'sell', 'code': code, 'shares': qty,
                'price': price, 'reason': reason, 'status': 'OK',
                'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            })
            time.sleep(1.5)
        except Exception as e:
            print(f"  [FAIL] 卖出 {code}: {e}")
            results.append({
                'action': 'sell', 'code': code, 'shares': qty,
                'status': 'FAIL', 'error': str(e),
            })

    return results


def execute_buy(user, cash, current_positions):
    """买入信号中的股票"""
    signal = load_signal()
    if not signal:
        print("[WARN] 无信号文件, 跳过买入")
        return []

    top_stocks = signal.get('top_stocks', [])
    if not top_stocks:
        print("[INFO] 信号为空, 跳过买入")
        return []

    # 当前持仓代码
    held_codes = {str(p.get('证券代码', '')).strip() for p in current_positions if int(p.get('股票余额', 0)) > 0}
    held_count = len(held_codes)

    # 需要买入的数量
    to_buy_count = MAX_POSITIONS - held_count
    if to_buy_count <= 0:
        print(f"[INFO] 已满仓 ({held_count}/{MAX_POSITIONS}), 跳过买入")
        return []

    # 可用资金分配
    budget_per_stock = cash / to_buy_count
    if budget_per_stock < MIN_BUY_AMOUNT:
        print(f"[WARN] 资金不足: 每只 {budget_per_stock:.0f} < {MIN_BUY_AMOUNT}")
        return []

    results = []
    bought = 0

    for stock in top_stocks:
        if bought >= to_buy_count:
            break

        code = stock.get('code', '')
        price = stock.get('close', 0)
        name = stock.get('ts_code', code)

        if code in held_codes:
            continue

        shares = calc_shares(price, budget_per_stock)
        if shares < 100:
            print(f"  跳过 {code}: 股价 {price} 过高, 买不够100股")
            continue

        total_cost = shares * price
        if total_cost > cash:
            print(f"  跳过 {code}: 需要 {total_cost:.0f} > 可用 {cash:.0f}")
            continue

        try:
            print(f"  买入 {code} {shares}股 @ {price} = {total_cost:.0f}元")
            user.buy(code, price=price, amount=shares)
            cash -= total_cost
            bought += 1
            results.append({
                'action': 'buy', 'code': code, 'shares': shares,
                'price': price, 'total': total_cost, 'status': 'OK',
                'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            })
            time.sleep(1.5)
        except Exception as e:
            print(f"  [FAIL] 买入 {code}: {e}")
            results.append({
                'action': 'buy', 'code': code, 'shares': shares,
                'status': 'FAIL', 'error': str(e),
            })

    return results


def log_trades(trades):
    """记录交易日志"""
    TRADE_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(TRADE_LOG, 'a', encoding='utf-8') as f:
        for t in trades:
            f.write(json.dumps(t, ensure_ascii=False) + '\n')
    print(f"交易日志: {len(trades)} 条 -> {TRADE_LOG.name}")


def main():
    print("=" * 60)
    print(f"  自动交易执行  |  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # 检查信号
    signal = load_signal()
    if not signal:
        print("[ERROR] 无信号文件, 请先运行 generate_signal.py")
        return

    regime = signal.get('regime_cn', '未知')
    position_ratio = signal.get('position_ratio', 0)
    print(f"\n  信号: {signal.get('date')} | 状态: {regime} | 仓位: {position_ratio:.0%}")

    if position_ratio == 0:
        print("  [SKIP] 建议空仓, 不执行交易")
        return

    # 连接同花顺
    user = connect_ths()
    account = get_account_info(user)

    print(f"\n  账户: 可用 {account['cash']:,.2f} | 总资产 {account['total']:,.2f}")
    print(f"  持仓: {len([p for p in account['positions'] if int(p.get('股票余额',0)) > 0])} 只")

    # 执行卖出
    print(f"\n{'─'*40}")
    print("  卖出检查")
    print(f"{'─'*40}")
    sell_results = execute_sell(user, account['positions'])

    # 等待卖出成交
    if sell_results:
        print(f"\n  等待3秒确认卖出 ...")
        time.sleep(3)
        # 刷新账户
        account = get_account_info(user)

    # 执行买入
    print(f"\n{'─'*40}")
    print("  买入检查")
    print(f"{'─'*40}")
    buy_results = execute_buy(user, account['cash'], account['positions'])

    # 记录日志
    all_trades = sell_results + buy_results
    if all_trades:
        log_trades(all_trades)

    # 汇总
    print(f"\n{'='*60}")
    print(f"  执行完毕")
    print(f"{'='*60}")
    print(f"  卖出: {len(sell_results)} 笔")
    print(f"  买入: {len(buy_results)} 笔")
    ok = len([t for t in all_trades if t.get('status') == 'OK'])
    fail = len([t for t in all_trades if t.get('status') == 'FAIL'])
    print(f"  成功: {ok} | 失败: {fail}")
    print(f"{'='*60}")


if __name__ == '__main__':
    main()
