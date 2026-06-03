#!/usr/bin/env python3
"""每天15:05自动运行，结果保存到日志"""
import subprocess, sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(r"D:\claude\yinziwajue")
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

today = datetime.now().strftime("%Y-%m-%d")
log_file = LOG_DIR / f"daily_plan_{today}.txt"

# 运行daily_plan.py
result = subprocess.run(
    [sys.executable, str(PROJECT_ROOT / "daily_plan.py")],
    capture_output=True, text=True, encoding="utf-8",
    cwd=str(PROJECT_ROOT)
)

# 保存日志
with open(log_file, "w", encoding="utf-8") as f:
    f.write(f"A股每日操作计划 - {today}\n")
    f.write("=" * 70 + "\n")
    f.write(result.stdout)
    if result.stderr:
        f.write("\n错误:\n")
        f.write(result.stderr)

print(f"计划已保存: {log_file}")
print(result.stdout)
