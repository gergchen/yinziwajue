"""
AStock Quantitative System - Main Entry Point
============================================================
Single entry point for all operations.

Usage:
    python main.py scan              # Scan market
    python main.py strategy          # Generate daily strategy
    python main.py check             # Check positions
    python main.py buy CODE PRICE    # Buy stock
    python main.py sell CODE PRICE   # Sell stock
    python main.py monitor           # Start realtime monitor
    python main.py dashboard         # Start dashboard
"""
import sys
import argparse
from datetime import datetime

# Ensure project root in path
sys.path.insert(0, r'D:\claude\yinziwajue')

from config import get_name, INITIAL_CAPITAL
from data_pipeline import pipeline
from factor_calculator import FactorCalculator
from strategy_generator import strategy_gen
from trading_executor import executor


def cmd_scan(args):
    """扫描市场"""
    print(f"\n{'='*60}")
    print(f"  Market Scan - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")
    
    # Load data
    if not pipeline.factors.load():
        print("Failed to load factor data")
        return
    
    latest = pipeline.factors.get_latest()
    calc = FactorCalculator(pipeline.factors.df)
    
    # Rank stocks
    ranked = calc.rank_stocks(latest, max_sell_signals=1, top_n=50)
    
    # Get codes
    codes = [str(r['ts_code']).split('.')[0] for _, r in ranked.iterrows()]
    
    # Filter active
    print(f"\nChecking {len(codes)} stocks...")
    quotes = pipeline.get_realtime(codes)
    
    # Build results
    results = []
    price_map = {q['code']: q for q in quotes}
    
    for _, row in ranked.iterrows():
        code = str(row['ts_code']).split('.')[0]
        if code in price_map:
            q = price_map[code]
            if q['volume'] > 0:  # Active
                results.append({
                    'code': code,
                    'name': get_name(code),
                    'price': q['price'],
                    'change': q['change'],
                    'buy_score': row['buy_score'],
                    'sell_signals': row['sell_signals'],
                })
    
    # Display
    print(f"\n{'Rank':<5} {'Code':<10} {'Name':<10} {'Price':>8} {'Change':>8} {'Score':>8} {'Sell':>6}")
    print("-" * 60)
    
    for i, r in enumerate(results[:20], 1):
        sign = '+' if r['change'] >= 0 else ''
        print(f"{i:<5} {r['code']:<10} {r['name']:<10} {r['price']:>8.2f} {sign}{r['change']:>6.2f}% {r['buy_score']:>8.2f} {r['sell_signals']:>6.0f}")
    
    print(f"\nTotal active: {len(results)}")


def cmd_strategy(args):
    """生成每日策略 (选股 + 仓位调节器)"""
    import subprocess
    result = subprocess.run(
        [r'C:\Python314\python.exe', '-u', r'D:\claude\yinziwajue\run_daily_strategy.py'],
        capture_output=False, text=True
    )
    return result.returncode


def cmd_check(args):
    """检查持仓"""
    positions = executor.check_positions()
    
    print(f"\n{'='*60}")
    print(f"  Position Check - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")
    
    if not positions:
        print("\nNo positions")
        print(f"Cash: {executor.account.get('cash', INITIAL_CAPITAL):,.0f}")
        return
    
    print(f"\n{'Code':<10} {'Name':<10} {'Cost':>8} {'Price':>8} {'PnL':>10} {'PnL%':>8} {'Action':<12}")
    print("-" * 70)
    
    for p in positions:
        sign = '+' if p['pnl'] >= 0 else ''
        print(f"{p['code']:<10} {p['name']:<10} {p['cost']:>8.2f} {p['price']:>8.2f} {sign}{p['pnl']:>8.0f} {sign}{p['pnl_pct']:>6.1f}% {p['action']:<12}")
    
    total_pnl = sum(p['pnl'] for p in positions)
    cash = executor.account.get('cash', INITIAL_CAPITAL)
    total_value = cash + sum(p['price'] * p['shares'] for p in positions)
    
    print(f"\nCash: {cash:,.0f}")
    print(f"Total Value: {total_value:,.0f}")
    print(f"Total PnL: {total_pnl:+,.0f}")


def cmd_buy(args):
    """买入股票"""
    code = args.code
    price = args.price
    
    print(f"\nBuying {code} {get_name(code)} @ {price:.2f}")
    executor.buy(code, price, reason='Manual buy')


def cmd_sell(args):
    """卖出股票"""
    code = args.code
    price = args.price
    
    print(f"\nSelling {code} {get_name(code)} @ {price:.2f}")
    executor.sell(code, price, reason='Manual sell')


def cmd_monitor(args):
    """启动实时监控"""
    import subprocess
    subprocess.run([
        'powershell', '-ExecutionPolicy', 'Bypass',
        '-File', r'D:\claude\yinziwajue\monitor_wrapper.ps1'
    ])


def cmd_dashboard(args):
    """启动仪表板"""
    import subprocess
    subprocess.run([
        'streamlit', 'run', r'D:\claude\yinziwajue\monitor_dashboard.py',
        '--server.port', '8502', '--server.headless', 'true'
    ])



def cmd_sync(args):
    """同步同花顺持仓"""
    from ths_sync import manual_sync, show_status
    if args.subaction == 'manual':
        manual_sync()
    elif args.subaction == 'status':
        show_status()
    else:
        show_status()

def main():
    parser = argparse.ArgumentParser(description='AStock Quantitative System')
    subparsers = parser.add_subparsers(dest='command', help='Commands')
    
    # scan
    subparsers.add_parser('scan', help='Scan market for candidates')
    
    # strategy
    subparsers.add_parser('strategy', help='Generate daily strategy')
    
    # check
    subparsers.add_parser('check', help='Check positions')
    
    # buy
    buy_parser = subparsers.add_parser('buy', help='Buy stock')
    buy_parser.add_argument('code', help='Stock code')
    buy_parser.add_argument('price', type=float, help='Buy price')
    
    # sell
    sell_parser = subparsers.add_parser('sell', help='Sell stock')
    sell_parser.add_argument('code', help='Stock code')
    sell_parser.add_argument('price', type=float, help='Sell price')
    
    # monitor
    subparsers.add_parser('monitor', help='Start realtime monitor')
    
    # dashboard
    
    # sync
    sync_parser = subparsers.add_parser('sync', help='Sync THS account')
    sync_parser.add_argument('subaction', nargs='?', default='status', 
                            choices=['manual', 'status'], help='Sync action')

    subparsers.add_parser('dashboard', help='Start dashboard')
    
    args = parser.parse_args()
    
    if args.command == 'scan':
        cmd_scan(args)
    elif args.command == 'strategy':
        cmd_strategy(args)
    elif args.command == 'check':
        cmd_check(args)
    elif args.command == 'buy':
        cmd_buy(args)
    elif args.command == 'sell':
        cmd_sell(args)
    elif args.command == 'monitor':
        cmd_monitor(args)
    elif args.command == 'sync':
        cmd_sync(args)
    elif args.command == 'dashboard':
        cmd_dashboard(args)
    else:
        parser.print_help()


if __name__ == '__main__':
    main()


