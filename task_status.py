"""task_status.py — Unified task status reporting and health check
All scheduled tasks call report() to report execution results.
health_check.py calls check_all() to check task health status.
"""
import json
import time
from datetime import datetime, date
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
STATUS_FILE = PROJECT_ROOT / "data" / "task_status.json"
ALERT_LOG = PROJECT_ROOT / "logs" / "health_check.log"


def _ensure_dir():
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ALERT_LOG.parent.mkdir(parents=True, exist_ok=True)


def report(task_name, success, detail=""):
    """Report task execution status."""
    _ensure_dir()
    try:
        status = json.loads(STATUS_FILE.read_text(encoding="utf-8")) if STATUS_FILE.exists() else {}
    except (json.JSONDecodeError, OSError):
        status = {}

    status[task_name] = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "success": success,
        "detail": str(detail)[:500]
    }
    STATUS_FILE.write_text(json.dumps(status, indent=2, ensure_ascii=False), encoding="utf-8")


def check_all():
    """Check all expected tasks, return alert list."""
    _ensure_dir()

    EXPECTED = {
        "StockMorningPipeline":   {"deadline": "09:35", "critical": True},
        "StockSignalMidday":      {"deadline": "11:40", "critical": True},
        "StockTradeMidday":       {"deadline": "11:50", "critical": True},
        "StockSignalLate":        {"deadline": "14:35", "critical": True},
        "StockTradeLate":         {"deadline": "14:55", "critical": True},
        "StockStopLoss_0930":     {"deadline": "09:35", "critical": True},
        "StockStopLoss_1000":     {"deadline": "10:05", "critical": False},
        "StockStopLoss_1030":     {"deadline": "10:35", "critical": False},
        "StockStopLoss_1100":     {"deadline": "11:05", "critical": False},
        "StockStopLoss_1130":     {"deadline": "11:35", "critical": False},
        "StockStopLoss_1300":     {"deadline": "13:05", "critical": False},
        "StockStopLoss_1330":     {"deadline": "13:35", "critical": False},
        "StockStopLoss_1400":     {"deadline": "14:05", "critical": False},
        "StockStopLoss_1430":     {"deadline": "14:35", "critical": False},
        "StockStopLoss_1500":     {"deadline": "15:05", "critical": True},
        "StockAfterClose":        {"deadline": "15:35", "critical": True},
        "StockNewsUpdate":        {"deadline": "15:10", "critical": False},
        "StockFactorAttribution": {"deadline": "15:45", "critical": False},
    }

    try:
        status = json.loads(STATUS_FILE.read_text(encoding="utf-8")) if STATUS_FILE.exists() else {}
    except (json.JSONDecodeError, OSError):
        status = {}

    now = datetime.now()
    today = date.today().isoformat()
    alerts = []

    for task_name, cfg in EXPECTED.items():
        s = status.get(task_name)
        dl_h, dl_m = map(int, cfg["deadline"].split(":"))
        past_deadline = now.hour > dl_h or (now.hour == dl_h and now.minute >= dl_m)

        if not s:
            if past_deadline:
                level = "[CRITICAL]" if cfg["critical"] else "[WARN]"
                alerts.append(f"{level} {task_name} not executed (deadline {cfg['deadline']})")
            continue

        last_time = s.get("time", "")
        last_success = s.get("success", False)

        if not last_time.startswith(today):
            if past_deadline:
                level = "[CRITICAL]" if cfg["critical"] else "[WARN]"
                alerts.append(f"{level} {task_name} not executed today (last: {last_time[:10]})")

        if last_time.startswith(today) and not last_success:
            alerts.append(f"[WARN] {task_name} failed: {s.get('detail', 'unknown')[:100]}")

    return alerts


def log_alert(msg):
    """Write to health check log."""
    _ensure_dir()
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(str(ALERT_LOG), "a", encoding="utf-8") as f:
        f.write(f"[{ts}] {msg}\n")


def send_feishu_alert(msg):
    """Send alert via Feishu Webhook."""
    cfg_file = PROJECT_ROOT / "monitor_config.json"
    if not cfg_file.exists():
        return False
    try:
        cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
        webhook = cfg.get("feishu_alert_webhook", cfg.get("feishu_webhook", ""))
        if not webhook:
            return False
        import urllib.request
        data = json.dumps({"msg_type": "text", "content": {"text": f"[Health Alert]\n{msg}"}}).encode()
        req = urllib.request.Request(webhook, data=data, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)
        return True
    except Exception as e:
        log_alert(f"Feishu alert failed: {e}")
        return False


if __name__ == "__main__":
    alerts = check_all()
    if alerts:
        msg = "\n".join(alerts)
        print(f"Found {len(alerts)} issues:\n{msg}")
        log_alert(msg)
        send_feishu_alert(msg)
    else:
        print("All tasks healthy")
