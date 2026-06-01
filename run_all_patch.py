import pandas as pd

# 1. Read current run_all.py
with open('run_all.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
inserted_wf_import = False
inserted_wf_logic = False

for idx, line in enumerate(lines):
    new_lines.append(line)
    
    # Add import for WalkForwardEngine
    if 'from visualization.factor_graph import FactorGraph' in line and not inserted_wf_import:
        new_lines.append('from backtest.walk_forward import WalkForwardEngine\n')
        inserted_wf_import = True

    # Add Walk-Forward logic after HealthScore print
    if 'selected = selected_health' in line and not inserted_wf_logic:
        new_lines.append('\n')
        new_lines.append('    # ── 3.6 Walk-Forward 验证 ────────────────────────────────\n')
        new_lines.append('    print("\\n[3.6/7] Walk-Forward 滚动验证 ...")\n')
        new_lines.append('    wf_engine = WalkForwardEngine(train_size=120, test_size=20)\n')
        new_lines.append('    wf_results_summary = {}\n')
        new_lines.append('    for name in selected:\n')
        new_lines.append('        if name not in df.columns:\n')
        new_lines.append('            continue\n')
        new_lines.append('        try:\n')
        new_lines.append('            wf_res = wf_engine.run(df, factor_name=name)\n')
        new_lines.append('            if not wf_res.empty:\n')
        new_lines.append('                ic_drift = abs(wf_res["ic_train"].mean() - wf_res["ic_test"].mean())\n')
        new_lines.append('                ic_stability = 1 - wf_res["ic_test"].std()\n')
        new_lines.append('                wf_results_summary[name] = {\n')
        new_lines.append('                    "ic_drift": ic_drift,\n')
        new_lines.append('                    "wf_stability": ic_stability\n')
        new_lines.append('                }\n')
        new_lines.append('                print(f"  [WF] {name:25s} Drift={ic_drift:.4f} Stability={ic_stability:.4f}")\n')
        new_lines.append('        except Exception as e:\n')
        new_lines.append('            print(f"  [WF] {name:25s} failed: {e}")\n')
        new_lines.append('\n')
        new_lines.append('    # 更新健康度评分，加入WF结果\n')
        new_lines.append('    for name in health_results:\n')
        new_lines.append('        if name in wf_results_summary:\n')
        new_lines.append('            wf = wf_results_summary[name]\n')
        new_lines.append('            # 简单加权: 原Health 70% + WF Stability 30%\n')
        new_lines.append('            health_results[name] = health_results[name] * 0.7 + wf["wf_stability"] * 100 * 0.3\n')
        new_lines.append('            # 惩罚大漂移\n')
        new_lines.append('            if wf["ic_drift"] > 0.05:\n')
        new_lines.append('                health_results[name] *= 0.8\n')
        new_lines.append('\n')
        new_lines.append('    # 重新筛选\n')
        new_lines.append('    selected = [k for k, v in health_results.items() if v > 60]\n')
        new_lines.append('    print(f"  -> 最终筛选 (HealthScore V2 > 60): {len(selected)}/{len(health_results)}")\n')
        inserted_wf_logic = True

with open('run_all.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print('Patched run_all.py with Walk-Forward Engine')
