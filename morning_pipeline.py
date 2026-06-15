"""
morning_pipeline.py — 早盘流水线
============================================================
09:20 触发，处理集合竞价后的市场状态：
  1. 信号生成 (generate_signal.py --session morning)
  2. 模拟执行 (paper_execute.py --execute)
============================================================
"""
import subprocess, sys, json, time
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

ENV_PATHS = ";".join([
    str(PROJECT_ROOT),
    str(PROJECT_ROOT / "scripts"),
    str(PROJECT_ROOT / "scripts" / "monitoring"),
    str(PROJECT_ROOT / "scripts" / "data"),
    str(PROJECT_ROOT / "scripts" / "pipeline"),
    str(PROJECT_ROOT / "scripts" / "strategy"),
])

STATUS_FILE = PROJECT_ROOT / "data" / "task_status.json"

def run_step(name, script_rel, args=None, timeout=120):
    """运行单个步骤"""
    import os
    env = os.environ.copy()
    env["PYTHONPATH"] = ENV_PATHS + ";" + env.get("PYTHONPATH", "")
    env["PYTHONUNBUFFERED"] = "1"

    script_path = PROJECT_ROOT / script_rel
    if not script_path.exists():
        print(f"[SKIP] {name}: {script_rel} not found")
        return False

    cmd = [sys.executable, "-u", str(script_path)] + (args or [])
    print(f"[RUN] {name}: {' '.join(cmd[1:])}")
    t0 = time.time()

    try:
        result = subprocess.run(cmd, env=env, cwd=str(PROJECT_ROOT),
                                capture_output=True, text=True, timeout=timeout)
        elapsed = time.time() - t0
        if result.returncode == 0:
            print(f"[OK] {name} ({elapsed:.1f}s)")
            return True
        else:
            print(f"[FAIL] {name} exit={result.returncode} ({elapsed:.1f}s)")
            if result.stderr:
                print(f"  stderr: {result.stderr[-200:]}")
            return False
    except subprocess.TimeoutExpired:
        print(f"[TIMEOUT] {name} after {timeout}s")
        return False

def report_status(task_name, success, detail=""):
    """报告任务状态"""
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    status = {}
    if STATUS_FILE.exists():
        try:
            with open(STATUS_FILE, "r", encoding="utf-8") as f:
                status = json.load(f)
        except:
            status = {}
    status[task_name] = {
        "success": success,
        "detail": detail,
        "timestamp": datetime.now().isoformat()
    }
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)


def run_pipeline(dry_run=False):
    """执行早盘流水线"""
    if dry_run:
        print("[DRY RUN] Morning pipeline")
        return True
    main()
    return True


def main():
    print(f"{'='*60}")
    print(f"  Morning Pipeline — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")

    results = {}

    # Step 1: 信号生成 (用昨天数据，集合竞价后运行)
    results["signal"] = run_step(
        "Signal Generation",
        "scripts/data/generate_signal.py",
        ["--session", "morning"],
        timeout=120
    )

    # Step 2: 模拟执行
    results["execute"] = run_step(
        "Paper Execute",
        "scripts/strategy/paper_execute.py",
        ["--execute"],
        timeout=30
    )

    # Summary
    print(f"\n{'='*60}")
    ok = sum(1 for v in results.values() if v)
    print(f"  Results: {ok}/{len(results)} passed")
    for k, v in results.items():
        print(f"    {k}: {'OK' if v else 'FAIL'}")
    print(f"{'='*60}")

    # Save status
    report_status(
        "StockMorningPipeline",
        all(results.values()),
        json.dumps(results, ensure_ascii=False)
    )

if __name__ == "__main__":
    main()
