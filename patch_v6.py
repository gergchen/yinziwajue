
with open('run_all.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add import
old_import = 'from portfolio.optimizer import PortfolioEngine'
new_import = 'from portfolio.optimizer import PortfolioEngine\nfrom execution.executor import Executor'
content = content.replace(old_import, new_import)

# Add execution logic after portfolio weights
old_print = '    print("  -> Base Sharpe (Top Factor): {s.get(\'sharpe\', 0):.3f}")'

new_execution = '''    # 5. Execution Simulation
    print("\\n[5/7] Execution Simulation ...")
    executor = Executor()
    
    # Simulate last prices (use the last available value for each factor as a proxy)
    last_prices = {f: df[f].iloc[-1] for f in weights.index if f in df.columns}
    
    exec_result = executor.execute(weights, last_prices)
    
    print(f"  -> Total Execution Cost: {exec_result['total_cost']:.6f}")
    print(f"  -> Adjusted Weights (after limits):")
    print(exec_result['weights'].sort_values(ascending=False).to_string())
    
    # 6. Backtest (using primary factor for now)
    print("\\n[6/7] Backtest ...")'''

content = content.replace(old_print, new_execution)

# Renumber visualization section
content = content.replace('# 5. Visualization', '# 7. Visualization')

with open('run_all.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Patched run_all.py with V6 Execution Layer')
