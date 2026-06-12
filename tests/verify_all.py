import sys, json
sys.stdout.reconfigure(encoding='utf-8')

# 信号
sig = json.load(open(r"d:\claude\yinziwajue\reports\latest_signal.json", encoding="utf-8"))
sig_codes = [s["code"] for s in sig["top_stocks"][:5]]

# 持仓
acct = json.load(open(r"d:\claude\yinziwajue\paper_account.json", encoding="utf-8"))
pos_codes = list(acct["positions"].keys())

print("=== [4/6] 信号-持仓一致性 ===")
print(f"信号Top5: {sig_codes}")
print(f"持仓代码: {pos_codes}")

matched = [c for c in pos_codes if c in sig_codes]
missing = [c for c in pos_codes if c not in sig_codes]
extra = [c for c in sig_codes if c not in pos_codes]

print(f"匹配: {len(matched)}/{len(pos_codes)}")
if missing:
    print(f"持仓中不在信号: {missing}")
if extra:
    print(f"信号中未持仓: {extra}")
if not missing and not extra:
    print("全部一致 ✅")

# 5. 计划任务验证
print("\n=== [5/6] 计划任务 ===")
import subprocess
for task in ["StockDataUpdate", "StockSignalGenerate", "StockPaperTrade"]:
    result = subprocess.run(["schtasks", "/query", "/tn", task, "/fo", "LIST"], 
                          capture_output=True, text=True)
    lines = result.stdout.strip().split('\n')
    status = next((l.split(":")[-1].strip() for l in lines if "Status" in l), "?")
    next_run = next((l.split(":",1)[-1].strip() for l in lines if "Next Run" in l), "?")
    print(f"  {task}: {status}, 下次: {next_run}")

# 6. 端到端测试 - paper_execute.py --execute 是否能正常运行
print("\n=== [6/6] 端到端测试 ===")
import subprocess
result = subprocess.run(["python", "paper_execute.py"], 
                       capture_output=True, text=True, encoding="utf-8",
                       cwd=r"d:\claude\yinziwajue")
print(result.stdout[:500])
if result.returncode == 0:
    print("paper_execute.py 运行正常 ✅")
else:
    print(f"paper_execute.py 异常, exit={result.returncode}")
    print(result.stderr[:300])
