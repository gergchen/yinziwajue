#!/usr/bin/env python3
"""
realtime_monitor.py - 实时监控 (v2 - 通达信数据源)
"""
import sys, json, time, argparse
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tdx_data import get_realtime_quotes, get_name, STOCK_NAMES

WATCHLIST_FILE = PROJECT_ROOT / "watchlist.json"
POSITION_FILE = PROJECT_ROOT / "paper_account.json"

ALERT_THRESHOLDS = {
    "price_change": 5.0,
    "stop_loss": -0.05,
    "take_profit": 0.15,
}

def load_json(path):
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}

def watch_mode(interval=60):
    print("启动实时监控 (通达信数据源)...")
    watchlist = load_json(WATCHLIST_FILE)
    positions = load_json(POSITION_FILE)
    
    all_codes = list(set(watchlist.get("stocks", []) + list(positions.get("positions", {}).keys())))
    print(f"监控股票: {len(all_codes)}只")
    
    while True:
        try:
            quotes = get_realtime_quotes(all_codes)
            print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 实时行情")
            print("-" * 50)
            
            alerts = []
            for q in quotes:
                name = get_name(q["code"])
                sign = "+" if q["change"] >= 0 else ""
                print(f"{q['code']} {name:<8} {q['price']:.2f} {sign}{q['change']:.2f}%")
                
                if abs(q["change"]) >= ALERT_THRESHOLDS["price_change"]:
                    alerts.append(f"{q['code']} {name} 涨跌幅 {sign}{q['change']:.2f}%")
            
            if alerts:
                print("\n⚠️ 预警:")
                for a in alerts:
                    print(f"  {a}")
            
            time.sleep(interval)
        except KeyboardInterrupt:
            print("\n监控已停止")
            break
        except Exception as e:
            print(f"错误: {e}")
            time.sleep(10)

def alert_mode():
    print("执行预警检查 (通达信数据源)...")
    watchlist = load_json(WATCHLIST_FILE)
    positions = load_json(POSITION_FILE)
    
    all_codes = list(set(watchlist.get("stocks", []) + list(positions.get("positions", {}).keys())))
    quotes = get_realtime_quotes(all_codes)
    
    report = f"A股监控报告 - {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
    report += "=" * 50 + "\n\n"
    
    for q in quotes:
        name = get_name(q["code"])
        sign = "+" if q["change"] >= 0 else ""
        report += f"{q['code']} {name:<8} {q['price']:.2f} {sign}{q['change']:.2f}%\n"
    
    print(report)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["watch", "alert"], default="watch")
    parser.add_argument("--interval", type=int, default=60)
    args = parser.parse_args()
    
    if args.mode == "watch":
        watch_mode(args.interval)
    elif args.mode == "alert":
        alert_mode()
