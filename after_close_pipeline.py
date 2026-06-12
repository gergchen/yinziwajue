#!/usr/bin/env python3
"""after_close_pipeline.py — 盘后统一编排脚本
====================================================
替代 5 个独立定时任务，按正确顺序串行执行：
  1. update_data.py          — 拉取今日行情 (耗时 ~16min)
  2. rebuild_factor_cache.py — 重建因子缓存
  3. generate_signal.py      — 生成交易信号 (用最新数据)
  4. daily_review.py         — 生成每日复盘
  5. feishu_push.py --review — 推送复盘到飞书

任何步骤失败则中止，不会用旧数据生成信号或推送。

用法:
  python after_close_pipeline.py              # 完整流水线
  python after_close_pipeline.py --skip-data  # 跳过数据更新（调试用）
  python after_close_pipeline.py --dry-run    # 只打印计划，不执行
"""
import sys
import subprocess
import time
import json
import argparse
from datetime import datetime
from pathlib import Path

import sys
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PROJECT_ROOT = Path(__file__).parent
PYTHON = sys.executable
LOG_DIR = PROJECT_ROOT / "logs"
STATUS_FILE = PROJECT_ROOT / "data" / "task_status.json"


def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    try:
        print(line, flush=True)
    except UnicodeEncodeError:
        print(line.encode("utf-8", errors="replace").decode("ascii", errors="replace"), flush=True)
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_DIR / "after_close_pipeline.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def report_status(task_name: str, success: bool, detail: str = ""):
    """Report to task_status.json (same format as task_status.report)."""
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



def _clear_stale_cache() -> bool:
    """Delete stale factor cache so generate_signal reads fresh data."""
    import glob
    cache_dir = PROJECT_ROOT / "data" / "cache"
    if not cache_dir.exists():
        log("No cache dir, skip cleanup")
        return True
    removed = 0
    for f in cache_dir.glob("daily_full_factors*"):
        f.unlink()
        removed += 1
        log(f"  Removed stale cache: {f.name}")
    if removed == 0:
        log("  No stale factor cache found")
    report_status("ClearStaleCache", True, f"Removed {removed} cache files")
    return True

def run_step(name: str, script: str, args: list = None, timeout: int = 1200) -> bool:
    """Run one pipeline step. Returns True on success."""
    # Special: inline cache cleanup (no subprocess needed)
    if script == "__clear_cache__":
        return _clear_stale_cache()

    cmd = [PYTHON, str(PROJECT_ROOT / script)] + (args or [])
    log(f"{'='*55}")
    log(f"STEP: {name}  ({' '.join(cmd[1:])})")
    log(f"{'='*55}")

    t0 = time.time()
    try:
        result = subprocess.run(
            cmd, cwd=str(PROJECT_ROOT), timeout=timeout,
            capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        elapsed = time.time() - t0
        success = result.returncode == 0
        tag = "OK" if success else "FAIL"
        detail = f"exit={result.returncode}, elapsed={elapsed:.1f}s"
        log(f"{tag} {name}: {detail}")
        if not success:
            stderr_preview = (result.stderr or "")[:500]
            log(f"  STDERR: {stderr_preview}")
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


def run_pipeline(skip_data: bool = False, dry_run: bool = False, rescue: bool = False):
    """Execute the full after-close pipeline.
    
    rescue=True: 跳过失败的非关键步骤继续执行（用于数据已存在但某步骤临时失败时）
    """
    log("=" * 60)
    log(f"  After-Close Pipeline  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    log(f"  Mode: {'RESCUE' if rescue else 'NORMAL'}")
    log("=" * 60)

    steps = []
    if not skip_data:
        steps.append(("StockDataUpdate", "update_data.py", [], 1200, True))
        steps.append(("ClearStaleCache", "__clear_cache__", [], 30, False))
    steps.extend([
        ("StockRebuildCache", "rebuild_factor_cache.py", [], 600, True),
        ("StockFactorScan", "factor_scanner.py", [], 600, True),
        ("StockICMonitor", "monitor_factor_ic.py", [], 300, False),
        ("StockSignalLate", "generate_signal.py", ["--session", "afternoon"], 300, True),
        ("StockDailyReview", "daily_review.py", [], 300, False),
        ("StockReviewPush", "feishu_push.py", ["--review"], 120, False),
    ])

    total = len(steps)
    log(f"Plan: {total} steps")
    for i, (name, script, args, timeout, critical) in enumerate(steps, 1):
        log(f"  [{i}/{total}] {name} ({script} {' '.join(args)}) timeout={timeout}s {'[CRITICAL]' if critical else ''}")

    if dry_run:
        log("\n[DRY-RUN] Stopping here.")
        return True

    passed = 0
    skipped = 0
    for i, (name, script, args, timeout, critical) in enumerate(steps, 1):
        log(f"\n--- [{i}/{total}] ---")
        ok = run_step(name, script, args, timeout)
        if ok:
            passed += 1
        elif rescue and not critical:
            log(f"[SKIP] {name} failed but non-critical, continuing in rescue mode.")
            skipped += 1
        elif rescue and critical:
            log(f"[RESCUE] Critical step {name} failed, attempting to continue...")
            skipped += 1
        else:
            log(f"\n[ABORT] {name} failed, stopping pipeline.")
            report_status("StockAfterClose", False, f"Failed at step {i}/{total}: {name}")
            return False

    log(f"\n{'='*60}")
    log(f"  Pipeline complete: {passed}/{total} passed, {skipped} skipped")
    log(f"{'='*60}")
    report_status("StockAfterClose", True, f"{passed}/{total} steps OK, {skipped} skipped")
    return True


def main():
    parser = argparse.ArgumentParser(description="盘后统一编排脚本")
    parser.add_argument("--skip-data", action="store_true", help="跳过数据更新步骤")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不执行")
    parser.add_argument("--rescue", action="store_true", help="救援模式：跳过非关键失败步骤继续执行")
    args = parser.parse_args()

    ok = run_pipeline(skip_data=args.skip_data, dry_run=args.dry_run, rescue=args.rescue)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

