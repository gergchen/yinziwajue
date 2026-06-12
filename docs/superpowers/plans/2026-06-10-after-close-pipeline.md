# After-Close Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace 6 independently-scheduled post-market tasks with a single sequenced pipeline that guarantees correct data flow order and proper error handling.

**Architecture:** A new `after_close_pipeline.py` orchestrator runs as a single Windows scheduled task (`StockAfterClose`) at 15:05 with a 30-minute timeout. It chains: DataUpdate → RebuildCache → GenerateSignal → DailyReview → ReviewPush. Each step only starts after the previous one succeeds. Old independent tasks are disabled.

**Tech Stack:** Python 3.14, subprocess, Windows Task Scheduler (schtasks/PowerShell)

---

### Task 1: Write the orchestrator script

**Files:**
- Create: `after_close_pipeline.py`
- Modify: none

- [ ] **Step 1: Create `after_close_pipeline.py` with full pipeline logic**

```python
#!/usr/bin/env python3
"""after_close_pipeline.py — 盘后统一编排脚本
====================================================
替代 6 个独立定时任务，按正确顺序串行执行：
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


def run_step(name: str, script: str, args: list = None, timeout: int = 1200) -> bool:
    """Run one pipeline step. Returns True on success."""
    cmd = [PYTHON, str(PROJECT_ROOT / script)] + (args or [])
    log(f"{'='*55}")
    log(f"STEP: {name}  ({' '.join(cmd[1:])})")
    log(f"{'='*55}")

    t0 = time.time()
    try:
        result = subprocess.run(
            cmd,
            cwd=str(PROJECT_ROOT),
            timeout=timeout,
            capture_output=False,
        )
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


def run_pipeline(skip_data: bool = False, dry_run: bool = False):
    """Execute the full after-close pipeline."""
    log("=" * 60)
    log(f"  After-Close Pipeline  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    log("=" * 60)

    steps = []
    if not skip_data:
        steps.append(("StockDataUpdate", "update_data.py", [], 1200))
    steps.extend([
        ("StockRebuildCache", "rebuild_factor_cache.py", [], 600),
        ("StockSignalLate", "generate_signal.py", ["--session", "afternoon"], 300),
        ("StockDailyReview", "daily_review.py", [], 300),
        ("StockReviewPush", "feishu_push.py", ["--review"], 120),
    ])

    total = len(steps)
    log(f"Plan: {total} steps")
    for i, (name, script, args, timeout) in enumerate(steps, 1):
        log(f"  [{i}/{total}] {name} ({script} {' '.join(args)}) timeout={timeout}s")

    if dry_run:
        log("\n[DRY-RUN] Stopping here.")
        return True

    passed = 0
    failed = 0
    for i, (name, script, args, timeout) in enumerate(steps, 1):
        log(f"\n--- [{i}/{total}] ---")
        ok = run_step(name, script, args, timeout)
        if ok:
            passed += 1
        else:
            failed += 1
            log(f"\n[ABORT] {name} failed, stopping pipeline.")
            report_status("StockAfterClose", False, f"Failed at step {i}/{total}: {name}")
            return False

    log(f"\n{'='*60}")
    log(f"  Pipeline complete: {passed}/{total} passed, {failed} failed")
    log(f"{'='*60}")
    report_status("StockAfterClose", True, f"{passed}/{total} steps OK")
    return True


def main():
    parser = argparse.ArgumentParser(description="盘后统一编排脚本")
    parser.add_argument("--skip-data", action="store_true", help="跳过数据更新步骤")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不执行")
    args = parser.parse_args()

    ok = run_pipeline(skip_data=args.skip_data, dry_run=args.dry_run)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify the script is syntactically valid**

Run: `C:\Python314\python.exe -c "import ast; ast.parse(open(r'D:\claude\yinziwajue\after_close_pipeline.py', encoding='utf-8').read()); print('OK')"`
Expected: `OK`

---

### Task 2: Write tests for the orchestrator

**Files:**
- Create: `tests/test_after_close_pipeline.py`

- [ ] **Step 1: Create the test file**

```python
#!/usr/bin/env python3
"""tests/test_after_close_pipeline.py — 测试盘后编排脚本"""
import sys
import json
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class TestRunStep:
    """Test the run_step function."""

    def test_run_step_success(self, tmp_path):
        """run_step returns True when subprocess exits 0."""
        # Create a trivial script
        script = tmp_path / "ok.py"
        script.write_text("import sys; sys.exit(0)", encoding="utf-8")

        # Patch PROJECT_ROOT so run_step finds our script
        with patch("after_close_pipeline.PROJECT_ROOT", tmp_path):
            from after_close_pipeline import run_step
            result = run_step("TestOK", "ok.py", timeout=10)
        assert result is True

    def test_run_step_failure(self, tmp_path):
        """run_step returns False when subprocess exits non-zero."""
        script = tmp_path / "fail.py"
        script.write_text("import sys; sys.exit(1)", encoding="utf-8")

        with patch("after_close_pipeline.PROJECT_ROOT", tmp_path):
            from after_close_pipeline import run_step
            result = run_step("TestFail", "fail.py", timeout=10)
        assert result is False

    def test_run_step_timeout(self, tmp_path):
        """run_step returns False on timeout."""
        script = tmp_path / "slow.py"
        script.write_text("import time; time.sleep(60)", encoding="utf-8")

        with patch("after_close_pipeline.PROJECT_ROOT", tmp_path):
            from after_close_pipeline import run_step
            result = run_step("TestTimeout", "slow.py", timeout=2)
        assert result is False


class TestRunPipeline:
    """Test the pipeline orchestration."""

    def test_pipeline_stops_on_failure(self, tmp_path):
        """Pipeline aborts when a step fails, skipping later steps."""
        # Create scripts: ok.py succeeds, fail.py fails, never.py should not run
        for name, code in [("step1.py", "import sys; sys.exit(0)"),
                           ("step2.py", "import sys; sys.exit(1)"),
                           ("step3.py", "import sys; sys.exit(0)")]:
            (tmp_path / name).write_text(code, encoding="utf-8")

        with patch("after_close_pipeline.PROJECT_ROOT", tmp_path):
            from after_close_pipeline import run_pipeline
            # Monkey-patch the steps list to use our test scripts
            import after_close_pipeline as acp
            original_run_step = acp.run_step
            calls = []

            def tracking_run_step(name, script, args=None, timeout=10):
                calls.append(name)
                return original_run_step(name, script, args, timeout)

            acp.run_step = tracking_run_step
            try:
                result = run_pipeline(skip_data=True, dry_run=False)
            finally:
                acp.run_step = original_run_step

        assert result is False
        # step3 (DailyReview, ReviewPush) should NOT have been called
        # because step2 (RebuildCache) failed
        assert "StockRebuildCache" in calls
        # After RebuildCache fails, SignalLate should not run
        rebuild_idx = calls.index("StockRebuildCache")
        assert "StockSignalLate" not in calls[rebuild_idx + 1:]

    def test_pipeline_dry_run(self):
        """Dry run prints plan but does not execute."""
        from after_close_pipeline import run_pipeline
        result = run_pipeline(skip_data=False, dry_run=True)
        assert result is True


class TestReportStatus:
    """Test status reporting."""

    def test_report_creates_file(self, tmp_path):
        """report_status creates JSON file with correct structure."""
        status_file = tmp_path / "data" / "task_status.json"

        with patch("after_close_pipeline.STATUS_FILE", status_file):
            from after_close_pipeline import report_status
            report_status("TestTask", True, "all good")

        assert status_file.exists()
        data = json.loads(status_file.read_text(encoding="utf-8"))
        assert "TestTask" in data
        assert data["TestTask"]["success"] is True
        assert "all good" in data["TestTask"]["detail"]
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `C:\Python314\python.exe -m pytest D:\claude\yinziwajue\tests\test_after_close_pipeline.py -v`
Expected: All tests PASS (the scripts under test already exist from Task 1)

---

### Task 3: Set up Windows scheduled task

**Files:**
- Modify: Windows Task Scheduler (via PowerShell)

- [ ] **Step 1: Create the `StockAfterClose` scheduled task**

Run via PowerShell:
```powershell
$action = New-ScheduledTaskAction -Execute "C:\Python314\python.exe" -Argument "d:\claude\yinziwajue\after_close_pipeline.py" -WorkingDirectory "d:\claude\yinziwajue"
$trigger = New-ScheduledTaskTrigger -Daily -At "15:05"
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "StockAfterClose" -Action $action -Trigger $trigger -Settings $settings -Description "盘后统一编排: DataUpdate→Signal→Review→Push" -Force
```

- [ ] **Step 2: Verify the task is registered**

Run: `schtasks /query /tn "StockAfterClose" /fo LIST /v`
Expected: Task exists, Start Time = 15:05:00, ExecutionTimeLimit = PT30M

---

### Task 4: Disable old independent tasks

**Files:**
- Modify: Windows Task Scheduler (via PowerShell)

Disable the 5 tasks that are now handled by the pipeline:
- `StockDataUpdate`
- `StockSignalLate`
- `StockRebuildCache`
- `StockDailyReview`
- `StockReviewPush`

Keep `StockFactorScan` and `StockFactorAttribution` independent (they run later and are not part of the critical path).

- [ ] **Step 1: Disable old tasks**

Run via PowerShell:
```powershell
foreach ($task in @("StockDataUpdate","StockSignalLate","StockRebuildCache","StockDailyReview","StockReviewPush")) {
    Disable-ScheduledTask -TaskName $task
    Write-Host "Disabled: $task"
}
```

- [ ] **Step 2: Verify old tasks are disabled**

Run: `schtasks /query /fo LIST /v | Select-String -Pattern "StockDataUpdate|StockSignalLate|StockRebuildCache|StockDailyReview|StockReviewPush" -Context 0,1 | Select-String "Status"`
Expected: All show `Disabled`

---

### Task 5: Update task_status.py EXPECTED dict

**Files:**
- Modify: `task_status.py:46-63`

Replace the individual task entries with `StockAfterClose` in the EXPECTED dict, and remove the entries for the 5 disabled tasks.

- [ ] **Step 1: Update EXPECTED in task_status.py**

Replace the EXPECTED dict (lines ~46-63) with:
```python
    EXPECTED = {
        "StockSignalMorning":     {"deadline": "09:30", "critical": True},
        "StockTradeMorning":      {"deadline": "09:35", "critical": True},
        "StockStrategyPush":      {"deadline": "09:33", "critical": False},
        "StockSignalMidday":      {"deadline": "11:40", "critical": True},
        "StockTradeMidday":       {"deadline": "11:50", "critical": True},
        "StockSignalLate":        {"deadline": "14:35", "critical": True},
        "StockTradeLate":         {"deadline": "14:55", "critical": True},
        "StockStopLoss_0930":     {"deadline": "09:35", "critical": True},
        "StockStopLoss_1500":     {"deadline": "15:05", "critical": True},
        "StockAfterClose":        {"deadline": "15:35", "critical": True},
        "StockNewsUpdate":        {"deadline": "15:10", "critical": False},
        "StockFactorScan":        {"deadline": "15:25", "critical": False},
        "StockFactorAttribution": {"deadline": "15:45", "critical": False},
    }
```

- [ ] **Step 2: Run a quick syntax check**

Run: `C:\Python314\python.exe -c "import ast; ast.parse(open(r'D:\claude\yinziwajue\task_status.py', encoding='utf-8').read()); print('OK')"`
Expected: `OK`

---

### Task 6: End-to-end verification

- [ ] **Step 1: Run pipeline with --dry-run to verify structure**

Run: `C:\Python314\python.exe D:\claude\yinziwajue\after_close_pipeline.py --dry-run`
Expected: Prints 5-step plan, exits 0

- [ ] **Step 2: Run all tests**

Run: `C:\Python314\python.exe -m pytest D:\claude\yinziwajue\tests\test_after_close_pipeline.py -v`
Expected: All PASS

- [ ] **Step 3: Verify scheduled task configuration**

Run: `schtasks /query /tn "StockAfterClose" /fo LIST /v`
Expected: Daily at 15:05, ExecutionTimeLimit = PT30M

- [ ] **Step 4: Verify old tasks are disabled**

Run: PowerShell check that all 5 old tasks show Status = Disabled
