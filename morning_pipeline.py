#!/usr/bin/env python3
"""morning_pipeline.py — 早盘统一编排脚本
====================================================
替代 2 个独立定时任务，按正确顺序串行执行：
  1. generate_signal.py --session morning — 生成早盘信号（用昨日数据）
  2. feishu_push.py --strategy           — 推送早盘策略到飞书

任何步骤失败则中止。

用法:
  python morning_pipeline.py              # 完整流水线
  python morning_pipeline.py --dry-run    # 只打印计划，不执行
"""
import sys
import subprocess
import time
import json
import argparse
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
PYTHON = sys.executable
LOG_DIR = PROJECT_ROOT / "logs"
STATUS_FILE = PROJECT_ROOT / "data" / "task_status.json"


def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_DIR / "morning_pipeline.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def report_status(task_name: str, success: bool, detail: str = ""):
    """Report to task_status.json."""
    try:
        STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
        status = json.loads(STATUS_FILE.read_text(encoding="utf-8")) if STATUS_FILE.exists() else {}
    except (json.JSONDecodeError, OSError):
        status = {}
    status[task_name] = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "success": success,
        "detail": str(detail)[:500],
    }
    STATUS_FILE.write_text(json.dumps(status, indent=2, ensure_ascii=False), encoding="utf-8")


def run_step(name: str, script: str, args: list = None, timeout: int = 300) -> bool:
    """Run one pipeline step. Returns True on success."""
    cmd = [PYTHON, str(PROJECT_ROOT / script)] + (args or [])
    log(f"{'='*55}")
    log(f"STEP: {name}  ({' '.join(cmd[1:])})")
    log(f"{'='*55}")

    t0 = time.time()
    try:
        result = subprocess.run(cmd, cwd=str(PROJECT_ROOT), timeout=timeout)
        elapsed = time.time() - t0
        success = result.returncode == 0
        tag = "OK" if success else "FAIL"
        detail = f"exit={result.returncode}, elapsed={elapsed:.1f}s"
        log(f"{tag} {name}: {detail}")
        report_status(name, success, detail)
        return success
    except subprocess.TimeoutExpired:
        elapsed = time.time() - t0
        detail = f"TIMEOUT after {elapsed:.0f}s (limit={timeout}s)"
        log(f"TIMEOUT {name}: {detail}")
        report_status(name, False, detail)
        return False
    except Exception as e:
        elapsed = time.time() - t0
        detail = f"Exception after {elapsed:.0f}s: {e}"
        log(f"ERROR {name}: {detail}")
        report_status(name, False, detail)
        return False


def run_pipeline(dry_run: bool = False):
    """Execute the morning pipeline."""
    log("=" * 60)
    log(f"  Morning Pipeline  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    log("=" * 60)

    steps = [
        ("StockSignalMorning", "generate_signal.py", ["--session", "morning"], 300),
        ("StockStrategyPush", "feishu_push.py", ["--strategy"], 120),
    ]

    total = len(steps)
    log(f"Plan: {total} steps")
    for i, (name, script, args, timeout) in enumerate(steps, 1):
        log(f"  [{i}/{total}] {name} ({script} {' '.join(args)}) timeout={timeout}s")

    if dry_run:
        log("\n[DRY-RUN] Stopping here.")
        return True

    passed = 0
    for i, (name, script, args, timeout) in enumerate(steps, 1):
        log(f"\n--- [{i}/{total}] ---")
        ok = run_step(name, script, args, timeout)
        if ok:
            passed += 1
        else:
            log(f"\n[ABORT] {name} failed, stopping pipeline.")
            report_status("StockMorningPipeline", False, f"Failed at step {i}/{total}: {name}")
            return False

    log(f"\n{'='*60}")
    log(f"  Pipeline complete: {passed}/{total} passed")
    log(f"{'='*60}")
    report_status("StockMorningPipeline", True, f"{passed}/{total} steps OK")
    return True


def main():
    parser = argparse.ArgumentParser(description="早盘统一编排脚本")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不执行")
    args = parser.parse_args()

    ok = run_pipeline(dry_run=args.dry_run)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
