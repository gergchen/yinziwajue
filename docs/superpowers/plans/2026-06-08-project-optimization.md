# Project Optimization Plan 2026-06-08

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix stale data, remove duplicate scheduled tasks, and ensure daily automation runs reliably.

**Architecture:** PowerShell scheduled tasks + Python signal generation pipeline. No new code needed — fix configuration and trigger existing scripts.

**Tech Stack:** PowerShell, Python 3.14, Windows Task Scheduler

---

## Current State (from audit)

- 58 factors registered, 19/19 tests pass
- API server UP on port 8005
- Monitor running (PID 22488)
- Daily data updated (today 10:44)
- BUT: signal/strategy/evaluation files are 3-5 days stale
- Duplicate scheduled tasks (2x monitor, 2x data update at 15:05, 2x review at 15:20)
- strategy.json (6/3) out of sync with paper_account.json (6/7)

---

### Task 1: Remove duplicate scheduled tasks

**Files:**
- Windows Task Scheduler (schtasks)

- [ ] **Step 1: List all AStock/Stock tasks and identify duplicates**

Run: `schtasks /query /fo csv | Select-String "AStock|Stock"`

Expected duplicates:
- AStockMonitor (logon) vs AStock_RealtimeMonitor (9:25) — both do monitor
- StockDataUpdate (15:05) vs AStock_DailyPlan (15:05) — overlap
- StockPaperTrade (15:20) vs AStock_EveningReview (15:20) — overlap

- [ ] **Step 2: Delete AStockMonitor (the one I created today)**

Run: `schtasks /delete /tn "AStockMonitor" /f`

Reason: AStock_RealtimeMonitor already exists and is scheduled at 9:25 daily.

- [ ] **Step 3: Verify AStock_RealtimeMonitor points to correct script**

Run: `schtasks /query /tn "AStock_RealtimeMonitor" /v /fo list`

Confirm it runs monitor_wrapper.ps1.

- [ ] **Step 4: Verify remaining tasks are non-duplicative**

List all remaining tasks, confirm no overlaps at same time slot.

---

### Task 2: Generate today's signal (catch up stale data)

**Files:**
- Modify: `reports/latest_signal.json`
- Modify: `reports/latest_signal.csv`

- [ ] **Step 1: Run signal generator**

Run: `python d:\claude\yinziwajue\generate_signal.py --top-n 5`

Expected: Output showing regime, factors, top stocks. Takes 30-60 seconds.

- [ ] **Step 2: Verify output freshness**

Run: check `reports/latest_signal.json` modified time is today.

- [ ] **Step 3: Verify signal content**

Read latest_signal.json, confirm date is today, regime is valid, top_stocks is non-empty.

---

### Task 3: Run factor evaluation (IC + health report)

**Files:**
- Modify: `reports/factor_health_report.json`
- Modify: `reports/ic_history_report.json`

- [ ] **Step 1: Run factor health check**

Run: `python d:\claude\yinziwajue\run_factor_health_check.py`

Expected: Output showing IC scores, health verdicts.

- [ ] **Step 2: Verify output files updated**

Check modification times of factor_health_report.json and ic_history_report.json.

---

### Task 4: Update strategy.json to match current account

**Files:**
- Modify: `strategy.json`

- [ ] **Step 1: Run daily strategy generator**

Run: `python d:\claude\yinziwajue\run_daily_strategy.py`

Expected: Updates strategy.json with current positions and signals.

- [ ] **Step 2: Verify strategy.json date and content**

Check that strategy.json date is today, positions match paper_account.json.

---

### Task 5: Verify factor cache rebuild completed

**Files:**
- `data/cache/daily_full_factors.parquet`

- [ ] **Step 1: Check if rebuild process is still running**

Run: `Get-Process python | Where-Object { $_.CommandLine -match "rebuild" }`

- [ ] **Step 2: If still running, wait and check again**

- [ ] **Step 3: If completed, verify parquet file size and modified time**

---

### Task 6: Final verification

- [ ] **Step 1: Run all tests**

Run: `python -m pytest d:\claude\yinziwajue\tests\test_factors.py d:\claude\yinziwajue\tests\test_p0_integration.py d:\claude\yinziwajue\tests\test_new_features.py -v`

Expected: 19/19 pass.

- [ ] **Step 2: Verify all report files are fresh (today)**

Check modified times of all files in reports/.

- [ ] **Step 3: Verify scheduled tasks are clean (no duplicates)**

Run: `schtasks /query /fo csv | Select-String "AStock|Stock"`

- [ ] **Step 4: Verify monitor is still running**

Run: `Get-Process powershell | Where-Object { $_.CommandLine -match "monitor_wrapper" }`