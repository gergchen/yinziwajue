
with open('run_all.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add import
old_import = 'from regime.factor_rotation import FactorRotation'
new_import = 'from regime.factor_rotation import FactorRotation\nfrom portfolio.optimizer import PortfolioEngine'
content = content.replace(old_import, new_import)

# Replace backtest section
old_bt = '''    # 4. Backtest
    print("\\n[4/7] Backtest ...")
    if not selected:
        selected = list(factor_results.keys())[:3]
    
    from backtest.engine import run_backtest
    bt = run_backtest(df, selected[0], top_n=args.top_n)
    if bt:
        s = bt.get("summary", {})
        print(f"  -> Sharpe={s.get('sharpe', 0):.3f}")'''

new_bt = '''    # 4. Portfolio Optimization & Backtest
    print("\\n[4/7] Portfolio Optimization ...")
    if not selected:
        selected = list(factor_results.keys())[:3]
    
    active_factor_results = {k: v for k, v in factor_results.items() if k in selected}
    factor_ic_dict = {k: v.get("IC", 0) for k, v in active_factor_results.items()}
    
    factor_cols = [f for f in selected if f in df.columns]
    factor_returns_df = df[factor_cols].dropna()
    
    engine = PortfolioEngine()
    weights = engine.build_portfolio(factor_ic_dict, factor_returns_df, current_regime)
    
    print("  -> Portfolio Weights:")
    print(weights.sort_values(ascending=False).to_string())
    
    from backtest.engine import run_backtest
    bt = run_backtest(df, selected[0], top_n=args.top_n)
    if bt:
        s = bt.get("summary", {})
        print(f"  -> Base Sharpe (Top Factor): {s.get('sharpe', 0):.3f}")'''

content = content.replace(old_bt, new_bt)

with open('run_all.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Patched run_all.py with V5 Portfolio Engine')
