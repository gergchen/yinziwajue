"""run_task.py — 统一任务包装器
用法: python run_task.py <task_name> <script> [args...]
"""
import sys
import subprocess
import time
from pathlib import Path
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))


def run():
    if len(sys.argv) < 3:
        print("Usage: python run_task.py <task_name> <script> [args...]")
        sys.exit(1)

    task_name = sys.argv[1]
    script = sys.argv[2]
    args = sys.argv[3:]

    script_path = PROJECT_ROOT / script
    if not script_path.exists():
        print(f"[ERROR] Script not found: {script_path}")
        try:
            from task_status import report
            report(task_name, False, f"Script not found: {script}")
        except Exception:
            pass
        sys.exit(1)

    print(f"[{datetime.now().strftime('%H:%M:%S')}] >> {task_name}: python {script} {' '.join(args)}")
    start = time.time()

    try:
        result = subprocess.run(
            [sys.executable, str(script_path)] + args,
            cwd=str(PROJECT_ROOT),
            capture_output=False,
            timeout=540
        )
        elapsed = time.time() - start
        success = result.returncode == 0
        detail = f"exit={result.returncode}, elapsed={elapsed:.1f}s"
        tag = "OK" if success else "FAIL"
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {tag} {task_name}: {detail}")

    except subprocess.TimeoutExpired:
        elapsed = time.time() - start
        success = False
        detail = f"TIMEOUT after {elapsed:.0f}s"
        print(f"[{datetime.now().strftime('%H:%M:%S')}] TIMEOUT {task_name}: {detail}")

    except Exception as e:
        elapsed = time.time() - start
        success = False
        detail = f"Exception: {e}"
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ERROR {task_name}: {detail}")

    try:
        from task_status import report
        report(task_name, success, detail)
    except Exception as e:
        print(f"[WARN] Cannot report status: {e}")

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    run()
