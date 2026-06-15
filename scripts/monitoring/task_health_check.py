#!/usr/bin/env python3
"""
task_health_check.py — 定时任务健康检查 & 飞书告警
============================================================
每 30 分钟由 Windows 定时任务调用，检查所有交易相关任务的状态。
失败时通过飞书 Webhook 推送告警。

用法:
  python task_health_check.py          # 检查并告警
  python task_health_check.py --dry    # 只打印不推送
============================================================
"""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
MONITOR_CONFIG = PROJECT_ROOT.parent.parent / "monitor_config.json"

TASKS = [
    "YinZiWaJue_SignalGeneration",
    "YinZiWaJue_PaperExecute",
    "YinZiWaJue_AfternoonSignal",
    "YinZiWaJue_PaperExecutePM",
    "YinZiWaJue_DailyEvolution",
    "YinZiWaJue_MonthlyWalkForward",
]

# Common error codes
ERROR_CODES = {
    0: "成功",
    1: "不正确的函数",
    2: "系统找不到指定的文件",
    10: "环境不正确",
    267009: "任务已终止",
    267011: "任务尚未运行",
    267014: "任务已禁用",
    2147942401: "函数不正确",
    2147942402: "系统找不到指定的文件",
    2147942667: "任务已终止",
}


def load_webhook():
    """从 monitor_config.json 读取飞书 Webhook"""
    if MONITOR_CONFIG.exists():
        with open(MONITOR_CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg.get("feishu_webhook", "")
    return ""


def check_tasks():
    """查询所有定时任务状态，返回失败列表"""
    failed = []
    for name in TASKS:
        try:
            result = subprocess.run(
                ["powershell", "-Command",
                 f"(Get-ScheduledTaskInfo -TaskName '{name}').LastTaskResult"],
                capture_output=True, text=True, timeout=10
            )
            output = result.stdout.strip()
            if not output:
                # Task might not exist
                failed.append((name, -1, "任务不存在或无法查询"))
                continue
            code = int(output)
            if code != 0:
                desc = ERROR_CODES.get(code, f"未知错误码")
                failed.append((name, code, desc))
        except Exception as e:
            failed.append((name, -1, str(e)))
    return failed


def send_alert(webhook, failed_tasks):
    """通过飞书 Webhook 发送告警"""
    if not webhook:
        print("[WARN] 无飞书 Webhook 配置，跳过推送")
        return False

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"🚨 定时任务告警 | {now}", "─" * 30]
    for name, code, desc in failed_tasks:
        lines.append(f"  ❌ {name}")
        lines.append(f"     错误码: {code} ({desc})")
    lines.append("")
    lines.append("请检查任务调度器或日志。")

    import urllib.request
    try:
        payload = json.dumps({
            "msg_type": "text",
            "content": {"text": "\n".join(lines)}
        }).encode()
        req = urllib.request.Request(
            webhook, data=payload,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read())
            ok = body.get("StatusCode") == 0 or body.get("code") == 0
            print(f"[feishu] 告警推送: {'成功' if ok else '失败'}")
            return ok
    except Exception as e:
        print(f"[feishu] 推送异常: {e}")
        return False


def main():
    import os
    if sys.stdout.encoding != 'utf-8':
        try:
            sys.stdout.reconfigure(encoding='utf-8')
        except Exception:
            os.environ['PYTHONIOENCODING'] = 'utf-8'
    dry_run = "--dry" in sys.argv

    print(f"[{datetime.now():%H:%M:%S}] 检查 {len(TASKS)} 个定时任务...")
    failed = check_tasks()

    if not failed:
        print("✅ 所有任务正常")
        return

    print(f"⚠️ {len(failed)} 个任务异常:")
    for name, code, desc in failed:
        print(f"  ❌ {name}: {code} ({desc})")

    if dry_run:
        print("[DRY] 跳过推送")
        return

    webhook = load_webhook()
    send_alert(webhook, failed)


if __name__ == "__main__":
    main()

