"""
after_close_pipeline.py - 收盘后处理流水线
"""
import subprocess
import sys
import json
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent
STATUS_FILE = PROJECT_ROOT / "data" / "task_status.json"

def run_step(name, script, timeout=60):
    """执行单个步骤"""
    try:
        script_path = PROJECT_ROOT / script
        if not script_path.exists():
            print(f"Script not found: {script_path}")
            return False
        
        result = subprocess.run(
            [sys.executable, str(script_path)],
            timeout=timeout,
            capture_output=True,
            text=True
        )
        
        if result.returncode == 0:
            print(f"[OK] {name}")
            return True
        else:
            print(f"[FAIL] {name}: {result.stderr}")
            return False
            
    except subprocess.TimeoutExpired:
        print(f"[TIMEOUT] {name} after {timeout}s")
        return False
    except Exception as e:
        print(f"[ERROR] {name}: {e}")
        return False

def report_status(task_name, success, detail=""):
    """报告任务状态"""
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    
    # 加载现有状态
    status = {}
    if STATUS_FILE.exists():
        try:
            with open(STATUS_FILE, "r", encoding="utf-8") as f:
                status = json.load(f)
        except:
            status = {}
    
    # 更新状态
    status[task_name] = {
        "success": success,
        "detail": detail,
        "timestamp": datetime.now().isoformat()
    }
    
    # 保存状态
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)

def run_pipeline(skip_data=False, dry_run=False):
    """执行收盘后流水线"""
    if dry_run:
        print("[DRY RUN] After-close pipeline")
        return True
    
    steps = [
        ("download_data", "data/download.py"),
        ("calculate_factors", "run_all.py"),
        ("generate_report", "report/generator.py")
    ]
    
    results = []
    for name, script in steps:
        if skip_data and name == "download_data":
            print(f"[SKIP] {name}")
            results.append(True)
            continue
        
        success = run_step(name, script)
        results.append(success)
        report_status(name, success)
    
    return all(results)
