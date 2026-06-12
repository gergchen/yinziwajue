#!/usr/bin/env python3
"""health_alert.py - check task_status.json and alert on critical task failures"""
import json, sys, os
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
STATUS_FILE = PROJECT_ROOT / "data" / "task_status.json"
FEISHU_WEBHOOK = os.environ.get("FEISHU_WEBHOOK_URL", "")

CRITICAL_TASKS = [
    "StockAfterClose",
    "StockDataUpdate", 
    "StockSignalMorning",
    "StockSignalLate",
    "StockRebuildCache",
    "StockFactorScan",
]

def check_and_alert():
    if not STATUS_FILE.exists():
        print("[WARN] No task_status.json found")
        return
    
    status = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    failures = []
    now = datetime.now()
    
    for task_name in CRITICAL_TASKS:
        task = status.get(task_name)
        if not task:
            continue
        if task.get("success"):
            continue
        try:
            task_time = datetime.strptime(task["time"], "%Y-%m-%d %H:%M:%S")
        except (ValueError, KeyError):
            continue
        if now - task_time > timedelta(hours=24):
            continue
        failures.append({
            "task": task_name,
            "time": task["time"],
            "detail": task.get("detail", "unknown"),
        })
    
    if not failures:
        print("[OK] All critical tasks healthy")
        return
    
    msg_lines = ["自动化任务告警", ""]
    for f in failures:
        msg_lines.append(f"- {f['task']} ({f['time']}): {f['detail']}")
    
    alert_msg = "\n".join(msg_lines)
    print(alert_msg)
    
    if FEISHU_WEBHOOK:
        import urllib.request
        payload = json.dumps({"msg_type": "text", "content": {"text": alert_msg}})
        req = urllib.request.Request(FEISHU_WEBHOOK, data=payload.encode(), 
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10)
            print("[OK] Alert sent to Feishu")
        except Exception as e:
            print(f"[ERROR] Failed to send alert: {e}")
    else:
        print("[INFO] No FEISHU_WEBHOOK_URL set, alert not sent")

if __name__ == "__main__":
    check_and_alert()
