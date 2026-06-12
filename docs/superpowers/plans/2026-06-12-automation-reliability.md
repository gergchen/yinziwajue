# 自动化任务可靠性加固 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 解决自动化任务失败无恢复、无告警的问题，确保盘后数据链不会因单点故障断裂

**Architecture:** 三层防御 — (1) 根因修复：TDX 重试 + stderr 捕获 + SYSTEM 编码兼容 (2) 流水线韧性：失败跳步 + 救援流水线 + 降级策略 (3) 监控告警：健康检查增强 + 飞书告警

**Tech Stack:** Python 3.14, Windows Task Scheduler, pytdx, subprocess, 飞书 webhook

---

## 根因分析摘要

| 任务 | 故障 | 根因 |
|------|------|------|
| `StockAfterClose` 6/11 | exit=1, 1秒退出 | TDX 服务器 3/5 不可用 + `update_data.py` 无重试机制 + stderr 丢失无法诊断 |
| `StockSignalLate` 6/11 | 超时 540s | 依赖 StockDataUpdate 的数据，上游失败后用旧数据计算导致异常 |
| `CodeXSecretaryBot` | 从未运行 | 任务配置为 "At system start up" + "Interactive only"，系统未重启则不触发 |
| `StockRebuildCache` 6/10 | 超时 541s | 399MB 缓存文件 + 5171 只股票全量计算超出超时限制 |
| `MarketEngine` 6/11 | 被强制终止 | 进程异常退出，无自动恢复机制 |

---

## Task 1: Pipeline 基础设施 — stderr 捕获 + 日志增强

**Files:**
- Modify: `d:\claude\yinziwajue\after_close_pipeline.py:38-65`

**目的:** 当前 `subprocess.run()` 不捕获 stderr，导致失败原因丢失。SYSTEM 账户下 Python 的 GBK 编码与中文输出冲突，进一步加剧问题。

- [ ] **Step 1: 修改 run_step 捕获 stderr**

```python
def run_step(name: str, script: str, args: list = None, timeout: int = 1200) -> bool:
    """Run one pipeline step. Returns True on success."""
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
```

- [ ] **Step 2: 验证修改**

Run: `python d:\claude\yinziwajue\after_close_pipeline.py --dry-run`
Expected: 输出 7 步计划，无报错

---

## Task 2: update_data.py — TDX 连接重试机制

**Files:**
- Modify: `d:\claude\yinziwajue\update_data.py:37-55`

**目的:** 当前 TDX 连接逻辑是遍历服务器列表，全部失败直接返回 error。5 个服务器中 3 个不可用是常态，需要重试 + 指数退避。

- [ ] **Step 1: 添加 TDX 连接重试函数**

在 `update_data.py` 中，在 `update_incremental` 函数之前添加：

```python
def connect_tdx(max_retries: int = 3, base_delay: float = 5) -> TdxHq_API:
    """连接 TDX 服务器，支持重试和指数退避。
    
    每轮重试遍历所有服务器，失败后等待 base_delay * 2^attempt 秒。
    返回已连接的 API 实例，全部失败则抛出异常。
    """
    for attempt in range(max_retries):
        api = TdxHq_API()
        for host, port in TDX_SERVERS:
            try:
                if api.connect(host, port):
                    log(f"[TDX] Connected to {host}:{port} (attempt {attempt+1})")
                    return api
            except Exception:
                continue
        
        if attempt < max_retries - 1:
            delay = base_delay * (2 ** attempt)
            log(f"[TDX] All servers failed, retrying in {delay:.0f}s (attempt {attempt+1}/{max_retries})")
            time.sleep(delay)
    
    raise ConnectionError(f"Cannot connect to any TDX server after {max_retries} attempts")
```

- [ ] **Step 2: 修改 update_incremental 使用 connect_tdx**

```python
def update_incremental(buffer: int = 5) -> dict:
    """增量更新主逻辑."""
    t0 = time.time()
    log("=" * 55)
    log("数据增量更新 开始")
    log("=" * 55)

    df = load_existing()
    latest = df["trade_date"].max()
    codes = df["ts_code"].unique()
    n_stocks = len(codes)
    log(f"现有数据: {n_stocks} 只股票, {len(df):,} 行, 最新日期: {latest.date()}")

    try:
        api = connect_tdx(max_retries=3, base_delay=5)
    except ConnectionError as e:
        log(f"[ERROR] {e}")
        return {"status": "error", "reason": "connection_failed"}
    
    new_rows = []
    errors = 0

    for i, ts_code in enumerate(codes):
        market = 0 if ts_code.endswith(".SZ") else 1
        bars = fetch_stock(api, ts_code, market, count=buffer)

        if bars is None:
            errors += 1
            continue

        new_bars = bars[bars["trade_date"] > latest]
        if len(new_bars) > 0:
            new_rows.append(new_bars)

        if (i + 1) % 1000 == 0:
            elapsed = time.time() - t0
            rate = (i + 1) / elapsed if elapsed > 0 else 0
            eta = (n_stocks - i - 1) / rate / 60 if rate > 0 else 0
            log(f"  进度: {i+1}/{n_stocks} ({elapsed:.0f}s, {rate:.1f}/s, ETA {eta:.1f}min, err={errors})")

    elapsed = time.time() - t0
    log(f"\n完成: {n_stocks} 只股票, 用时 {elapsed/60:.1f} 分钟")

    if not new_rows:
        log("[结果] 无新数据")
        return {"status": "no_new_data", "rows_before": len(df), "rows_after": len(df)}

    new_df = pd.concat(new_rows, ignore_index=True)
    combined = pd.concat([df, new_df], ignore_index=True)
    combined = combined.drop_duplicates(subset=["ts_code", "trade_date"])
    combined = combined.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)

    combined["returns"] = combined.groupby("ts_code")["close"].pct_change()
    combined["next_return"] = combined.groupby("ts_code")["returns"].shift(-1)

    combined.to_parquet(DATA_FILE, index=False)
    new_latest = combined["trade_date"].max()

    log(f"[结果] {len(df):,} 行 -> {len(combined):,} 行 (+{len(combined)-len(df):,})")
    log(f"[结果] 最新日期: {latest.date()} -> {new_latest.date()}")
    log(f"[结果] 错误数: {errors}")

    return {
        "status": "success",
        "rows_before": len(df),
        "rows_after": len(combined),
        "rows_added": len(new_df),
        "latest_before": str(latest.date()),
        "latest_after": str(new_latest.date()),
        "duration_min": round(elapsed/60, 1),
    }
```

- [ ] **Step 3: 验证 TDX 重试逻辑**

Run: `python d:\claude\yinziwajue\update_data.py --check`
Expected: 正常输出数据状态

---

## Task 3: Pipeline 韧性 — 失败跳步 + 救援模式

**Files:**
- Modify: `d:\claude\yinziwajue\after_close_pipeline.py:85-120`

**目的:** 当前 pipeline 中任何一步失败就全部中止。应该允许跳过非关键步骤继续执行，并在主 pipeline 失败后尝试救援模式。

- [ ] **Step 1: 添加 --rescue 模式和步骤分级**

```python
def run_pipeline(skip_data: bool = False, dry_run: bool = False, rescue: bool = False):
    """Execute the full after-close pipeline.
    
    rescue=True: 跳过失败的步骤继续执行（用于数据已存在但某步骤临时失败时）
    """
    log("=" * 60)
    log(f"  After-Close Pipeline  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    log(f"  Mode: {'RESCUE' if rescue else 'NORMAL'}")
    log("=" * 60)

    steps = []
    if not skip_data:
        steps.append(("StockDataUpdate", "update_data.py", [], 1200, True))  # critical=True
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
        elif critical:
            log(f"\n[ABORT] Critical step {name} failed.")
            if rescue:
                log(f"[RESCUE] Attempting to continue with remaining steps...")
                skipped += 1
                continue
            report_status("StockAfterClose", False, f"Failed at step {i}/{total}: {name}")
            return False
        else:
            log(f"\n[ABORT] {name} failed, stopping pipeline.")
            report_status("StockAfterClose", False, f"Failed at step {i}/{total}: {name}")
            return False

    log(f"\n{'='*60}")
    log(f"  Pipeline complete: {passed}/{total} passed, {skipped} skipped")
    log(f"{'='*60}")
    report_status("StockAfterClose", True, f"{passed}/{total} steps OK, {skipped} skipped")
    return True
```

- [ ] **Step 2: 更新 main() 添加 --rescue 参数**

```python
def main():
    parser = argparse.ArgumentParser(description="盘后统一编排脚本")
    parser.add_argument("--skip-data", action="store_true", help="跳过数据更新步骤")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不执行")
    parser.add_argument("--rescue", action="store_true", help="救援模式：跳过非关键失败步骤继续执行")
    args = parser.parse_args()

    ok = run_pipeline(skip_data=args.skip_data, dry_run=args.dry_run, rescue=args.rescue)
    sys.exit(0 if ok else 1)
```

- [ ] **Step 3: 验证 rescue 模式**

Run: `python d:\claude\yinziwajue\after_close_pipeline.py --rescue --dry-run`
Expected: 输出含 "Mode: RESCUE" 的计划

---

## Task 4: update_data.py — 退出码语义修正

**Files:**
- Modify: `d:\claude\yinziwajue\update_data.py:130-145` (if __name__ block)

**目的:** 当前 `update_incremental()` 返回 dict 但从不设置非零退出码，导致 pipeline 无法区分"无新数据"(正常) 和"连接失败"(异常)。

- [ ] **Step 1: 修正 main 入口的退出码处理**

```python
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="日线数据增量更新工具")
    parser.add_argument("--check", action="store_true", help="只检查数据状态")
    parser.add_argument("--buffer", type=int, default=5, help="每只股票拉取的K线根数")
    args = parser.parse_args()

    if args.check:
        check_status()
    else:
        result = update_incremental(buffer=args.buffer)
        if result.get("status") == "error":
            sys.exit(1)
        # success 和 no_new_data 都正常退出
        sys.exit(0)
```

- [ ] **Step 2: 验证退出码**

Run: `python d:\claude\yinziwajue\update_data.py --check && echo "EXIT: $LASTEXITCODE"`
Expected: 正常输出 + EXIT: 0

---

## Task 5: CodeXSecretaryBot — 修复任务调度

**Files:**
- Modify: Windows Task Scheduler 任务 `CodeXSecretaryBot`

**目的:** 当前任务配置为 "At system start up" + "Interactive only"，但系统长期不重启导致从未触发。改为 "At logon time" + SYSTEM 账户运行。

- [ ] **Step 1: 删除旧任务并重建**

```powershell
schtasks /delete /tn "CodeXSecretaryBot" /f
schtasks /create /tn "CodeXSecretaryBot" ^
  /tr "D:\claude\yinziwajue\start_codex_secretary.bat" ^
  /sc ONLOGON ^
  /ru Administrator ^
  /rl HIGHEST ^
  /f
```

- [ ] **Step 2: 验证任务已创建**

Run: `schtasks /query /tn "CodeXSecretaryBot" /fo LIST /v | Select-String "Status|Schedule Type|Run As"`
Expected: Status=Ready, Schedule Type=At logon time

- [ ] **Step 3: 手动触发一次验证**

Run: `schtasks /run /tn "CodeXSecretaryBot"`
Expected: 启动成功

---

## Task 6: 健康检查增强 — 飞书告警

**Files:**
- Modify: `d:\claude\yinziwajue\logs\health_check.log` (读取逻辑)
- Create: `d:\claude\yinziwajue\health_alert.py`

**目的:** 当前 health_check 只写日志，不主动告警。当 StockAfterClose 失败时，用户直到第二天才发现。

- [ ] **Step 1: 创建飞书告警脚本**

```python
#!/usr/bin/env python3
"""health_alert.py — 检查 task_status.json 并在关键任务失败时发送飞书告警"""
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
        # 只关注最近 24 小时的失败
        task_time = datetime.strptime(task["time"], "%Y-%m-%d %H:%M:%S")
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
    
    msg_lines = ["⚠️ **自动化任务告警**", ""]
    for f in failures:
        msg_lines.append(f"- **{f['task']}** ({f['time']}): {f['detail']}")
    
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
```

- [ ] **Step 2: 创建健康告警定时任务**

```powershell
schtasks /create /tn "StockHealthAlert" ^
  /tr "C:\Python314\python.exe d:\claude\yinziwajue\health_alert.py" ^
  /sc DAILY /st 15:30 ^
  /ru SYSTEM ^
  /f
```

- [ ] **Step 3: 验证告警脚本**

Run: `python d:\claude\yinziwajue\health_alert.py`
Expected: 输出当前任务健康状态

---

## Task 7: SYSTEM 账户编码兼容

**Files:**
- Modify: `d:\claude\yinziwajue\after_close_pipeline.py:25-35` (log 函数)
- Modify: `d:\claude\yinziwajue\update_data.py:25-35` (log 函数)

**目的:** SYSTEM 账户下 Python 的 stdout 编码可能是 cp1252 而非 GBK/UTF-8，导致中文输出抛异常退出。

- [ ] **Step 1: 在 pipeline 和 update_data 的 log 函数中添加编码保护**

在两个文件的 log 函数中，添加 try/except 保护：

```python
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
```

- [ ] **Step 2: 在脚本入口添加 encoding 强制设置**

在 `after_close_pipeline.py` 和 `update_data.py` 的文件开头（import 之后）添加：

```python
import sys
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
```

- [ ] **Step 3: 验证**

Run: `python d:\claude\yinziwajue\after_close_pipeline.py --dry-run`
Expected: 正常输出，无编码错误

---

## 执行顺序

```
Task 1 (stderr捕获) → Task 2 (TDX重试) → Task 4 (退出码) → Task 7 (编码兼容)
    ↓
Task 3 (rescue模式) — 依赖 Task 1 的 stderr 输出
    ↓
Task 5 (CodeXSecretaryBot) — 独立，可并行
Task 6 (健康告警) — 独立，可并行
```

## 验证清单

- [ ] `python after_close_pipeline.py --dry-run` 正常输出 7 步
- [ ] `python after_close_pipeline.py --rescue --dry-run` 输出含 "RESCUE"
- [ ] `python update_data.py --check` 正常返回数据状态
- [ ] `python health_alert.py` 输出任务健康状态
- [ ] `schtasks /query /tn "CodeXSecretaryBot"` 显示 Ready
- [ ] `schtasks /query /tn "StockHealthAlert"` 显示 Ready
- [ ] 模拟 TDX 断连：重试日志中应显示 "retrying in Xs"

## 预期效果

| 场景 | 修复前 | 修复后 |
|------|--------|--------|
| TDX 服务器部分不可用 | 直接失败，exit=1 | 重试 3 轮 × 5 服务器，约 15 秒后成功 |
| Pipeline 某步失败 | 全部中止 | rescue 模式跳过非关键步继续 |
| 任务失败无人知 | 次日才发现 | 15:30 飞书告警 |
| CodeXSecretaryBot | 从未运行 | 登录时自动启动 |
| SYSTEM 账户编码错误 | 脚本静默崩溃 | 编码保护 + stderr 捕获 |
