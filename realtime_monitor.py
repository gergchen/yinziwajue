#!/usr/bin/env python3
"""
realtime_monitor.py - 实时持仓监控 v3
============================================================
功能:
  - 读取 paper_account.json 持仓数据
  - 实时获取行情价格
  - 计算持仓盈亏
  - 止损预警（跌破成本5%）
  - 涨停/跌停预警
  - 可选推送到飞书 Webhook
============================================================
"""
import sys, json, time, argparse, urllib.request, urllib.error
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import get_name, get_board

# --- Config ---
ASTOCK_API = "http://localhost:8005"
STOP_LOSS_PCT = -0.05      # 跌破成本5%触发止损预警
TAKE_PROFIT_PCT = 0.15     # 盈利15%触发止盈提醒
LARGE_MOVE_PCT = 5.0       # 单日涨跌>5%触发预警
FEISHU_WEBHOOK = ""        # 飞书 Webhook URL (留空则不推送)

CONFIG_FILE = PROJECT_ROOT / "monitor_config.json"
ALERT_STATE_FILE = PROJECT_ROOT / "data" / "alert_state.json"
ALERT_COOLDOWN_SEC = 1800  # 30 min cooldown for all alerts


def load_config():
    """Load monitor config (Feishu webhook etc.)"""
    global FEISHU_WEBHOOK, STOP_LOSS_PCT, TAKE_PROFIT_PCT
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg = json.load(f)
        FEISHU_WEBHOOK = cfg.get("feishu_webhook", "")
        STOP_LOSS_PCT = cfg.get("stop_loss_pct", STOP_LOSS_PCT)
        TAKE_PROFIT_PCT = cfg.get("take_profit_pct", TAKE_PROFIT_PCT)



def load_alert_state():
    """Load alert cooldown state from disk (persists across process restarts)."""
    if ALERT_STATE_FILE.exists():
        try:
            with open(ALERT_STATE_FILE, encoding="utf-8") as f:
                raw = json.load(f)
            # Convert ISO strings back to datetime
            return {k: datetime.fromisoformat(v) for k, v in raw.items()}
        except Exception:
            pass
    return {}

def save_alert_state(state):
    """Save alert cooldown state to disk."""
    try:
        ALERT_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        raw = {k: v.isoformat() for k, v in state.items()}
        with open(ALERT_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(raw, f)
    except Exception:
        pass

def load_holdings():
    """Load current holdings from paper_account.json"""
    path = PROJECT_ROOT / "paper_account.json"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    # Support both "holdings" (list) and "positions" (dict) formats
    if "holdings" in data and data["holdings"]:
        return data["holdings"]
    positions = data.get("positions", {})
    result = []
    for code, info in positions.items():
        result.append({
            "code": code,
            "name": info.get("name", code),
            "cost": info.get("cost_price", 0),
            "shares": info.get("qty", 0),
        })
    return result


def get_realtime_quotes(codes):
    """Get realtime quotes from local API"""
    results = {}
    for code in codes:
        try:
            url = f"{ASTOCK_API}/api/stock/realtime"
            req = urllib.request.Request(url,
                data=json.dumps({"symbol": code}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST")
            with urllib.request.urlopen(req, timeout=5) as resp:
                d = json.loads(resp.read())
                results[code] = {
                    "price": float(d.get("最新价", 0)),
                    "change": float(d.get("涨跌幅", 0)),
                    "volume": float(d.get("成交量", 0)),
                    "amount": float(d.get("成交额", 0)),
                }
        except Exception:
            results[code] = {"price": 0, "change": 0, "volume": 0, "amount": 0}
    return results


def send_feishu(title, content):
    """Push message to Feishu webhook"""
    if not FEISHU_WEBHOOK:
        return
    try:
        payload = json.dumps({
            "msg_type": "text",
            "content": {"text": f"{title}\n{content}"}
        }).encode()
        req = urllib.request.Request(FEISHU_WEBHOOK,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST")
        urllib.request.urlopen(req, timeout=5)
    except Exception as e:
        print(f"  Feishu push failed: {e}")


def run_monitor(mode="watch", interval=60):
    """Main monitoring loop"""
    load_config()
    holdings = load_holdings()
    
    if not holdings:
        print("No holdings in paper_account.json")
        return
    
    codes = [h["code"] for h in holdings]
    cost_map = {h["code"]: h["cost"] for h in holdings}
    name_map = {h["code"]: h.get("name", get_name(h["code"])) for h in holdings}
    shares_map = {h["code"]: h.get("shares", 0) for h in holdings}
    
    print(f"Monitoring {len(holdings)} holdings:")
    for h in holdings:
        print(f"  {h['code']} {h.get('name', '')}  cost={h['cost']}  shares={h.get('shares', 0)}")
    print()
    
    if FEISHU_WEBHOOK:
        print(f"Feishu webhook: configured")
    else:
        print(f"Feishu webhook: not configured (terminal only)")
    print()
    
    last_alert_time = load_alert_state()
    
    while True:
        try:
            quotes = get_realtime_quotes(codes)
            now = datetime.now()
            
            report_lines = []
            alert_lines = []
            
            total_cost = 0
            total_value = 0
            
            for code in codes:
                q = quotes.get(code, {})
                price = q.get("price", 0)
                change = q.get("change", 0)
                cost = cost_map.get(code, 0)
                name = name_map.get(code, "")
                shares = shares_map.get(code, 0)
                
                if price <= 0 or cost <= 0:
                    continue
                
                pnl_pct = (price / cost - 1) * 100
                pnl_amt = (price - cost) * shares
                day_sign = "+" if change >= 0 else ""
                pnl_sign = "+" if pnl_pct >= 0 else ""
                
                total_cost += cost * shares
                total_value += price * shares
                
                # Board info
                _, limit = get_board(code)
                limit_pct = limit * 100
                
                line = f"{code} {name:<8} {price:.2f} (day:{day_sign}{change:.1f}% | pnl:{pnl_sign}{pnl_pct:.1f}% / {pnl_sign}{pnl_amt:.0f})"
                report_lines.append(line)
                
                # --- Stop Loss Alert ---
                if pnl_pct <= STOP_LOSS_PCT * 100:
                    alert_key = f"stop_loss_{code}"
                    if alert_key not in last_alert_time or (now - last_alert_time[alert_key]).seconds > 1800:
                        alert_lines.append(f"STOP LOSS: {code} {name} pnl={pnl_sign}{pnl_pct:.1f}% (threshold {STOP_LOSS_PCT*100}%)")
                        last_alert_time[alert_key] = now
                
                # --- Take Profit Alert ---
                if pnl_pct >= TAKE_PROFIT_PCT * 100:
                    alert_key = f"take_profit_{code}"
                    if alert_key not in last_alert_time or (now - last_alert_time[alert_key]).seconds > 1800:
                        alert_lines.append(f"TAKE PROFIT: {code} {name} pnl={pnl_sign}{pnl_pct:.1f}% (threshold {TAKE_PROFIT_PCT*100}%)")
                        last_alert_time[alert_key] = now
                
                # --- Large Move Alert ---
                if abs(change) >= LARGE_MOVE_PCT:
                    alert_key = f"move_{code}"
                    if alert_key not in last_alert_time or (now - last_alert_time[alert_key]).seconds > ALERT_COOLDOWN_SEC:
                        alert_lines.append(f"LARGE MOVE: {code} {name} day={day_sign}{change:.1f}%")
                        last_alert_time[alert_key] = now
                
                # --- Limit Up/Down Alert ---
                if change >= limit_pct * 0.98:
                    alert_key = f"limit_up_{code}"
                    if alert_key not in last_alert_time or (now - last_alert_time[alert_key]).seconds > ALERT_COOLDOWN_SEC:
                        alert_lines.append(f"LIMIT UP: {code} {name} +{change:.1f}%")
                        last_alert_time[alert_key] = now
                elif change <= -limit_pct * 0.98:
                    alert_key = f"limit_down_{code}"
                    if alert_key not in last_alert_time or (now - last_alert_time[alert_key]).seconds > ALERT_COOLDOWN_SEC:
                        alert_lines.append(f"LIMIT DOWN: {code} {name} {change:.1f}%")
                        last_alert_time[alert_key] = now
            
            # Build report
            total_pnl = total_value - total_cost
            total_pnl_pct = (total_value / total_cost - 1) * 100 if total_cost > 0 else 0
            pnl_sign = "+" if total_pnl >= 0 else ""
            
            header = f"[{now.strftime('%H:%M:%S')}] Portfolio: {total_value:.0f} (pnl:{pnl_sign}{total_pnl:.0f} / {pnl_sign}{total_pnl_pct:.1f}%)"
            
            if mode == "alert":
                # Single-shot alert mode
                report = f"A股持仓监控 - {now.strftime('%Y-%m-%d %H:%M')}\n{'='*50}\n"
                report += header + "\n\n"
                for line in report_lines:
                    report += line + "\n"
                if alert_lines:
                    report += f"\n{'='*50}\n"
                    report += "ALERTS:\n"
                    for a in alert_lines:
                        report += f"  {a}\n"
                print(report)
                
                if alert_lines and FEISHU_WEBHOOK:
                    send_feishu(f"持仓预警 {now.strftime('%H:%M')}", "\n".join(alert_lines))
                
                save_alert_state(last_alert_time)
                break
            else:
                # Watch mode (continuous)
                print(header)
                for line in report_lines:
                    print(f"  {line}")
                if alert_lines:
                    print(f"  {'!'*40}")
                    for a in alert_lines:
                        print(f"  >>> {a}")
                    if FEISHU_WEBHOOK:
                        send_feishu(f"持仓预警 {now.strftime('%H:%M')}", "\n".join(alert_lines))
                print()
            
            save_alert_state(last_alert_time)
            time.sleep(interval)
            
        except KeyboardInterrupt:
            print("\nMonitor stopped.")
            break
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Realtime portfolio monitor")
    parser.add_argument("--mode", choices=["watch", "alert"], default="alert",
                        help="watch=continuous, alert=single check")
    parser.add_argument("--interval", type=int, default=60,
                        help="Seconds between checks (watch mode)")
    args = parser.parse_args()
    
    run_monitor(mode=args.mode, interval=args.interval)
