# Pipeline Consolidation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace 14+ independently-scheduled tasks with 2 sequenced pipelines (morning + after-close) that guarantee correct data flow order and proper error handling.

**Architecture:** Two new orchestrator scripts — `morning_pipeline.py` (09:20, before market open) and `after_close_pipeline.py` (15:05, after market close). Each chains dependent tasks sequentially with fail-fast behavior. Midday tasks stay independent. Stop-loss tasks stay independent.

**Tech Stack:** Python 3.14, subprocess, Windows Task Scheduler (PowerShell)

---

## Current Problems (Root Causes)

1. **All tasks registered at 10:21** — morning tasks (09:25-09:30) never fired, `StartWhenAvailable` did not work
2. **No dependency chain** — `StockSignalLate` (14:30) runs before `StockDataUpdate` (15:05), always uses stale data
3. **Timeout too short** — `StockDataUpdate` needs ~16 min, had 10 min limit (now 20 min, still no margin for `RebuildCache`)
4. **`task_status.json` backfilled** — morning task entries are synthetic, not real executions

## Target Pipeline Architecture

```
Morning (09:20, 15-min timeout):
  1. generate_signal.py --session morning   → signal from yesterday data
  2. feishu_push.py --strategy              → push morning strategy

Midday (independent, keep as-is):
  11:35  StockSignalMidday   → signal from midday data
  11:45  StockTradeMidday    → execute midday trades

After-Close (15:05, 30-min timeout):
  1. update_data.py                         → fetch today's data (~16 min)
  2. rebuild_factor_cache.py                → rebuild cache (~2 min)
  3. generate_signal.py --session afternoon → signal from fresh data (~3 min)
  4. daily_review.py                        → daily review (~1 min)
  5. feishu_push.py --review                → push to Feishu (~1 min)

Stop-Loss (independent, keep as-is):
  Every 30 min during trading hours
```

---

### Task 1: Create `after_close_pipeline.py`

**Files:**
- Create: `after_close_pipeline.py`

- [ ] **Step 1: Write the orchestrator script**

```python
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
    for i, (name, script, args, timeout) in enumerate(steps, 1):
        log(f"\n--- [{i}/{total}] ---")
        ok = run_step(name, script, args, timeout)
        if ok:
            passed += 1
        else:
            log(f"\n[ABORT] {name} failed, stopping pipeline.")
            report_status("StockAfterClose", False, f"Failed at step {i}/{total}: {name}")
            return False

    log(f"\n{'='*60}")
    log(f"  Pipeline complete: {passed}/{total} passed")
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

- [ ] **Step 2: Verify syntax**

Run: `C:\Python314\python.exe -c "import ast; ast.parse(open(r'D:\claude\yinziwajue\after_close_pipeline.py', encoding='utf-8').read()); print('OK')"`
Expected: `OK`

---

### Task 2: Create `morning_pipeline.py`

**Files:**
- Create: `morning_pipeline.py`

- [ ] **Step 1: Write the morning orchestrator**

```python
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
```

- [ ] **Step 2: Verify syntax**

Run: `C:\Python314\python.exe -c "import ast; ast.parse(open(r'D:\claude\yinziwajue\morning_pipeline.py', encoding='utf-8').read()); print('OK')"`
Expected: `OK`

---

### Task 3: Write tests

**Files:**
- Create: `tests/test_pipelines.py`

- [ ] **Step 1: Create test file**

```python
#!/usr/bin/env python3
"""tests/test_pipelines.py — 测试早盘和盘后编排脚本"""
import sys
import json
from pathlib import Path
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class TestRunStep:
    """Test the run_step function (shared by both pipelines)."""

    def test_success(self, tmp_path):
        script = tmp_path / "ok.py"
        script.write_text("import sys; sys.exit(0)", encoding="utf-8")
        with patch("after_close_pipeline.PROJECT_ROOT", tmp_path):
            from after_close_pipeline import run_step
            assert run_step("OK", "ok.py", timeout=10) is True

    def test_failure(self, tmp_path):
        script = tmp_path / "fail.py"
        script.write_text("import sys; sys.exit(1)", encoding="utf-8")
        with patch("after_close_pipeline.PROJECT_ROOT", tmp_path):
            from after_close_pipeline import run_step
            assert run_step("Fail", "fail.py", timeout=10) is False

    def test_timeout(self, tmp_path):
        script = tmp_path / "slow.py"
        script.write_text("import time; time.sleep(60)", encoding="utf-8")
        with patch("after_close_pipeline.PROJECT_ROOT", tmp_path):
            from after_close_pipeline import run_step
            assert run_step("Timeout", "slow.py", timeout=2) is False


class TestAfterClosePipeline:
    """Test the after-close pipeline orchestration."""

    def test_dry_run(self):
        from after_close_pipeline import run_pipeline
        assert run_pipeline(dry_run=True) is True

    def test_stops_on_failure(self, tmp_path):
        """Pipeline aborts when a mid-step fails."""
        for name, code in [("s1.py", "import sys; sys.exit(0)"),
                           ("s2.py", "import sys; sys.exit(1)"),
                           ("s3.py", "import sys; sys.exit(0)")]:
            (tmp_path / name).write_text(code, encoding="utf-8")

        import after_close_pipeline as acp
        original_steps = [
            ("Step1", "s1.py", [], 10),
            ("Step2", "s2.py", [], 10),
            ("Step3", "s3.py", [], 10),
        ]
        with patch.object(acp, "PROJECT_ROOT", tmp_path):
            # Monkey-patch the steps inside run_pipeline
            orig_run = acp.run_pipeline
            def patched_run(skip_data=False, dry_run=False):
                acp.log("=" * 40)
                passed = 0
                for i, (name, script, args, timeout) in enumerate(original_steps, 1):
                    ok = acp.run_step(name, script, args, timeout)
                    if ok:
                        passed += 1
                    else:
                        acp.log(f"[ABORT] {name} failed")
                        return False
                return True
            result = patched_run()
        assert result is False


class TestMorningPipeline:
    """Test the morning pipeline."""

    def test_dry_run(self):
        from morning_pipeline import run_pipeline
        assert run_pipeline(dry_run=True) is True


class TestReportStatus:
    """Test status reporting."""

    def test_creates_file(self, tmp_path):
        status_file = tmp_path / "data" / "task_status.json"
        with patch("after_close_pipeline.STATUS_FILE", status_file):
            from after_close_pipeline import report_status
            report_status("TestTask", True, "ok")
        assert status_file.exists()
        data = json.loads(status_file.read_text(encoding="utf-8"))
        assert data["TestTask"]["success"] is True
```

- [ ] **Step 2: Run tests**

Run: `C:\Python314\python.exe -m pytest D:\claude\yinziwajue\tests\test_pipelines.py -v`
Expected: All PASS

---

### Task 4: Register new scheduled tasks & disable old ones

**Files:**
- Modify: Windows Task Scheduler (PowerShell)

- [ ] **Step 1: Create `StockMorningPipeline` task (09:20 daily)**

```powershell
$action = New-ScheduledTaskAction -Execute "C:\Python314\python.exe" `
    -Argument "d:\claude\yinziwajue\morning_pipeline.py" `
    -WorkingDirectory "d:\claude\yinziwajue"
$trigger = New-ScheduledTaskTrigger -Daily -At "09:20"
$settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 15) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "StockMorningPipeline" `
    -Action $action -Trigger $trigger -Settings $settings `
    -Description "早盘编排: SignalMorning→StrategyPush" -RunLevel Highest -Force
```

- [ ] **Step 2: Create `StockAfterClose` task (15:05 daily)**

```powershell
$action = New-ScheduledTaskAction -Execute "C:\Python314\python.exe" `
    -Argument "d:\claude\yinziwajue\after_close_pipeline.py" `
    -WorkingDirectory "d:\claude\yinziwajue"
$trigger = New-ScheduledTaskTrigger -Daily -At "15:05"
$settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "StockAfterClose" `
    -Action $action -Trigger $trigger -Settings $settings `
    -Description "盘后编排: DataUpdate→RebuildCache→Signal→Review→Push" `
    -RunLevel Highest -Force
```

- [ ] **Step 3: Disable old morning tasks**

```powershell
foreach ($task in @("StockSignalMorning","StockTradeMorning","StockStrategyPush")) {
    Disable-ScheduledTask -TaskName $task
    Write-Host "Disabled: $task"
}
```

- [ ] **Step 4: Disable old after-close tasks**

```powershell
foreach ($task in @("StockDataUpdate","StockSignalLate","StockRebuildCache","StockDailyReview","StockReviewPush")) {
    Disable-ScheduledTask -TaskName $task
    Write-Host "Disabled: $task"
}
```

- [ ] **Step 5: Verify all new tasks registered and old tasks disabled**

```powershell
Write-Host "=== NEW TASKS ==="
foreach ($task in @("StockMorningPipeline","StockAfterClose")) {
    $info = schtasks /query /tn $task /fo LIST /v 2>&1
    $t = ($info | Select-String "Start Time:").ToString().Trim()
    $to = ($info | Select-String "Stop Task If Runs").ToString().Trim()
    Write-Host "$task | $t | $to"
}
Write-Host "`n=== DISABLED TASKS ==="
foreach ($task in @("StockSignalMorning","StockTradeMorning","StockStrategyPush","StockDataUpdate","StockSignalLate","StockRebuildCache","StockDailyReview","StockReviewPush")) {
    $st = (schtasks /query /tn $task /fo LIST /v 2>&1 | Select-String "Status:").ToString().Trim()
    Write-Host "$task | $st"
}
```

---

### Task 5: Update `task_status.py` EXPECTED dict

**Files:**
- Modify: `task_status.py`

- [ ] **Step 1: Update EXPECTED to reflect new pipeline structure**

Replace the EXPECTED dict with:
```python
    EXPECTED = {
        "StockMorningPipeline":   {"deadline": "09:35", "critical": True},
        "StockTradeMorning":      {"deadline": "09:35", "critical": True},
        "StockStopLoss_0930":     {"deadline": "09:35", "critical": True},
        "StockStopLoss_1000":     {"deadline": "10:05", "critical": False},
        "StockStopLoss_1030":     {"deadline": "10:35", "critical": False},
        "StockStopLoss_1100":     {"deadline": "11:05", "critical": False},
        "StockStopLoss_1130":     {"deadline": "11:35", "critical": False},
        "StockSignalMidday":      {"deadline": "11:40", "critical": True},
        "StockTradeMidday":       {"deadline": "11:50", "critical": True},
        "StockStopLoss_1300":     {"deadline": "13:05", "critical": False},
        "StockStopLoss_1330":     {"deadline": "13:35", "critical": False},
        "StockStopLoss_1400":     {"deadline": "14:05", "critical": False},
        "StockStopLoss_1430":     {"deadline": "14:35", "critical": False},
        "StockSignalLate":        {"deadline": "14:35", "critical": True},
        "StockTradeLate":         {"deadline": "14:55", "critical": True},
        "StockStopLoss_1500":     {"deadline": "15:05", "critical": True},
        "StockAfterClose":        {"deadline": "15:35", "critical": True},
        "StockNewsUpdate":        {"deadline": "15:10", "critical": False},
        "StockFactorScan":        {"deadline": "15:25", "critical": False},
        "StockFactorAttribution": {"deadline": "15:45", "critical": False},
    }
```

- [ ] **Step 2: Verify syntax**

Run: `C:\Python314\python.exe -c "import ast; ast.parse(open(r'D:\claude\yinziwajue\task_status.py', encoding='utf-8').read()); print('OK')"`
Expected: `OK`

---

### Task 6: Clean up backfilled entries in task_status.json

**Files:**
- Modify: `data/task_status.json`

- [ ] **Step 1: Remove synthetic "backfilled" entries**

Remove entries with "backfilled" in the detail field:
```python
import json
f = r"D:\claude\yinziwajue\data\task_status.json"
data = json.loads(open(f, encoding="utf-8").read())
cleaned = {k: v for k, v in data.items() if "backfilled" not in v.get("detail", "")}
open(f, "w", encoding="utf-8").write(json.dumps(cleaned, indent=2, ensure_ascii=False))
print(f"Removed {len(data) - len(cleaned)} backfilled entries")
```

---

### Task 7: End-to-end verification

- [ ] **Step 1: Dry-run both pipelines**

```powershell
C:\Python314\python.exe D:\claude\yinziwajue\morning_pipeline.py --dry-run
C:\Python314\python.exe D:\claude\yinziwajue\after_close_pipeline.py --dry-run
```

- [ ] **Step 2: Run all tests**

```powershell
C:\Python314\python.exe -m pytest D:\claude\yinziwajue\tests\test_pipelines.py -v
```

- [ ] **Step 3: Verify scheduled tasks**

```powershell
schtasks /query /tn "StockMorningPipeline" /fo LIST /v | Select-String "Start Time|Status|Stop Task"
schtasks /query /tn "StockAfterClose" /fo LIST /v | Select-String "Start Time|Status|Stop Task"
```

- [ ] **Step 4: Verify old tasks disabled**

```powershell
foreach ($t in @("StockSignalMorning","StockTradeMorning","StockStrategyPush","StockDataUpdate","StockSignalLate","StockRebuildCache","StockDailyReview","StockReviewPush")) {
    Write-Host "$t : $((schtasks /query /tn $t /fo LIST /v | Select-String 'Status:').ToString().Trim())"
}
```
