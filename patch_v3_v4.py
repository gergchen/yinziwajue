
# Patch run_all.py to integrate Regime Detection and Factor Rotation
with open('run_all.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
inserted_imports = False
inserted_regime = False
inserted_rotation_logic = False

for idx, line in enumerate(lines):
    new_lines.append(line)
    
    # Add imports
    if 'from backtest.walk_forward import WalkForwardEngine' in line and not inserted_imports:
        new_lines.append('from regime.regime_detector import RegimeDetector\n')
        new_lines.append('from regime.factor_rotation import FactorRotation\n')
        inserted_imports = True

    # Add Regime Detection after data load
    if 'print(f"  -> {len(df):,}' in line and not inserted_regime:
        new_lines.append('\n')
        new_lines.append('    # ── 1.5 Regime Detection ────────────────────────────────\n')
        new_lines.append('    print("\\n[1.5/7] Regime Detection (Market State)...")\n')
        new_lines.append('    regime_detector = RegimeDetector()\n')
        new_lines.append('    df = regime_detector.classify(df)\n')
        new_lines.append('    print(f"  -> Regimes: {df[\'regime\'].value_counts().to_dict()}")\n')
        inserted_regime = True
    
    # Add Factor Rotation before final backtest
    if '# ── 4. 组合回测' in line and not inserted_rotation_logic:
        new_lines.append('\n')
        new_lines.append('    # ── 3.8 Factor Rotation (Dynamic Selection) ────────────────\n')
        new_lines.append('    print("\\n[3.8/7] Factor Rotation ...")\n')
        new_lines.append('    # Prepare data for rotation\n')
        new_lines.append('    def get_category(name):\n')
        new_lines.append('        if "momentum" in name or "trend" in name: return "momentum"\n')
        new_lines.append('        if "volatility" in name or "reversal" in name: return "volatility"\n')
        new_lines.append('        if "efficiency" in name or "mean_reversion" in name: return "efficiency"\n')
        new_lines.append('        if "liquidity" in name or "turnover" in name or "volume" in name: return "liquidity"\n')
        new_lines.append('        return "other"\n')
        new_lines.append('\n')
        new_lines.append('    health_df = pd.DataFrame([\n')
        new_lines.append('        {"factor": k, "healthscore": v, "category": get_category(k)} \n')
        new_lines.append('        for k, v in health_results.items()\n')
        new_lines.append('    ])\n')
        new_lines.append('\n')
        new_lines.append('    ic_df = pd.DataFrame([\n')
        new_lines.append('        {"factor": k, "ic": v.get("IC", 0)} \n')
        new_lines.append('        for k, v in factor_results.items()\n')
        new_lines.append('    ])\n')
        new_lines.append('\n')
        new_lines.append('    rotation_engine = FactorRotation(health_df, ic_df)\n')
        new_lines.append('\n')
        new_lines.append('    # Determine global market regime for this run (majority vote)\n')
        new_lines.append('    current_regime = df["regime"].mode()[0]\n')
        new_lines.append('    print(f"  -> Current Regime: {current_regime}")\n')
        new_lines.append('\n')
        new_lines.append('    rotated_selection = rotation_engine.select_factors(current_regime)\n')
        new_lines.append('    print(f"  -> Rotated Factors ({current_regime}): {rotated_selection[\'factor\'].tolist()}")\n')
        new_lines.append('\n')
        new_lines.append('    if not rotated_selection.empty:\n')
        new_lines.append('        final_rotated = [f for f in rotated_selection[\'factor\'].tolist() if f in df.columns]\n')
        new_lines.append('        if final_rotated:\n')
        new_lines.append('            selected = final_rotated\n')
        inserted_rotation_logic = True

with open('run_all.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Patched run_all.py with V3 & V4 features')
