"""health_check.py — Trading hours health check (v2)
Runs every 5 minutes. Dedup: same alert only fires once per day.
"""
import sys
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

from datetime import datetime, date
from task_status import check_all, log_alert, send_feishu_alert

ALERTED_FILE = Path(__file__).parent / "data" / "alerted_today.json"


def load_alerted():
    try:
        d = json.loads(ALERTED_FILE.read_text(encoding="utf-8"))
        if d.get("date") == date.today().isoformat():
            return set(d.get("alerts", []))
    except Exception:
        pass
    return set()


def save_alerted(alerted):
    ALERTED_FILE.parent.mkdir(parents=True, exist_ok=True)
    ALERTED_FILE.write_text(json.dumps({
        "date": date.today().isoformat(),
        "alerts": list(alerted)
    }, ensure_ascii=False), encoding="utf-8")


def is_trading_hours():
    now = datetime.now()
    if now.weekday() >= 5:
        return False
    t = now.hour * 60 + now.minute
    return (9 * 60 + 20 <= t <= 11 * 60 + 35) or (13 * 60 <= t <= 15 * 60 + 45)


def main():
    if not is_trading_hours():
        return

    alerts = check_all()
    if not alerts:
        return

    already_alerted = load_alerted()
    new_alerts = [a for a in alerts if a not in already_alerted]

    if new_alerts:
        msg = f"Health check: {len(new_alerts)} new issues:\n" + "\n".join(new_alerts)
        print(msg)
        log_alert(msg)

        critical = [a for a in new_alerts if "[CRITICAL]" in a]
        if critical:
            send_feishu_alert("\n".join(critical))

        # Mark as alerted
        already_alerted.update(new_alerts)
        save_alerted(already_alerted)
    # else: already alerted today, skip silently


if __name__ == "__main__":
    main()
